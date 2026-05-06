from unittest.mock import AsyncMock

import pytest

from app.models.document import Chunk
from app.models.entity import Entity, Relation
from app.services.entity_extractor import EntityExtractor
from app.services.graph_quality import evaluate_entity_quality, evaluate_relation_quality
from app.services.graph_service import GraphService
from app.services.kg_schema import relation_validation_status
from app.services.relation_extractor import RelationExtractor


@pytest.mark.asyncio
async def test_entity_extractor_keeps_evidence_confidence_and_chunk_source():
    llm = AsyncMock()
    llm.extract_entities.return_value = [
        {
            "name": "明火",
            "type": "IGNITION_SOURCE",
            "description": "引燃花生油的引火源",
            "evidence_text": "明火引燃锅内花生油",
            "confidence": 0.93,
        }
    ]
    chunk = Chunk(id="chunk-1", text="明火引燃锅内花生油", doc_id="doc-1", page_num=2)
    extractor = EntityExtractor(llm)

    entities = await extractor.extract(chunk.text, chunks=[chunk])

    assert len(entities) == 1
    assert entities[0].name == "明火"
    assert entities[0].type == "IGNITION_SOURCE"
    assert entities[0].source_chunk_id == "chunk-1"
    assert entities[0].page_num == 2
    assert entities[0].evidence_text == "明火引燃锅内花生油"
    assert entities[0].confidence == 0.93


@pytest.mark.asyncio
async def test_relation_extractor_reverses_direction_when_schema_allows():
    llm = AsyncMock()
    llm.extract_relations.return_value = [
        {
            "from_entity": "花生油",
            "to_entity": "明火",
            "relation": "IGNITES",
            "description": "方向被模型抽反",
            "evidence_text": "明火引燃锅内花生油",
            "confidence": 0.8,
        }
    ]
    entities = [
        Entity(name="明火", type="IGNITION_SOURCE"),
        Entity(name="花生油", type="COMBUSTIBLE"),
    ]
    chunk = Chunk(id="chunk-2", text="明火引燃锅内花生油", doc_id="doc-1", page_num=3)
    extractor = RelationExtractor(llm)

    relations = await extractor.extract(chunk.text, entities, chunks=[chunk])

    assert len(relations) == 1
    assert relations[0].from_entity == "明火"
    assert relations[0].to_entity == "花生油"
    assert relations[0].relation == "IGNITES"
    assert relations[0].validation_status == "auto_reversed"
    assert relations[0].properties["auto_reversed"] is True
    assert relations[0].source_chunk_id == "chunk-2"


@pytest.mark.asyncio
async def test_relation_extractor_skips_invalid_schema_relation():
    llm = AsyncMock()
    llm.extract_relations.return_value = [
        {
            "from_entity": "V形烟熏痕迹",
            "to_entity": "花生油",
            "relation": "IGNITES",
            "description": "痕迹物证不能引燃燃烧物",
        }
    ]
    entities = [
        Entity(name="V形烟熏痕迹", type="PHYSICAL_EVIDENCE"),
        Entity(name="花生油", type="COMBUSTIBLE"),
    ]
    extractor = RelationExtractor(llm)

    relations = await extractor.extract("V形烟熏痕迹与花生油", entities)

    assert relations == []
    assert relation_validation_status("IGNITES", "PHYSICAL_EVIDENCE", "COMBUSTIBLE") == "invalid"


def test_graph_quality_marks_low_evidence_entity_for_priority_review():
    entity = Entity(
        name="明火",
        type="IGNITION_SOURCE",
        evidence_text="",
        confidence=0.42,
    )

    quality = evaluate_entity_quality(entity)

    assert quality.level == "low"
    assert quality.review_priority == "high"
    assert "low_confidence" in quality.issues
    assert "missing_evidence" in quality.issues


def test_graph_quality_flags_generic_relation_without_endpoint_evidence():
    relation = Relation(
        from_entity="明火",
        to_entity="花生油",
        relation="RELATED_TO",
        evidence_text="现场存在燃烧残留物",
        confidence=0.68,
        validation_status="valid",
    )

    quality = evaluate_relation_quality(relation)

    assert quality.level in {"low", "medium"}
    assert "generic_relation_type" in quality.issues
    assert "evidence_missing_relation_endpoint" in quality.issues


@pytest.mark.asyncio
async def test_graph_service_persists_computed_quality_properties():
    store = AsyncMock()
    store.merge_entity.return_value = "entity-uuid"
    service = GraphService(store)

    await service.upsert_entities(
        [Entity(name="明火", type="IGNITION_SOURCE", evidence_text="", confidence=0.4)],
        doc_id="doc-1",
    )

    set_props = store.merge_entity.await_args.kwargs["set_props"]
    assert set_props["quality_level"] == "low"
    assert set_props["review_priority"] == "high"
    assert "missing_evidence" in set_props["quality_issues"]


@pytest.mark.asyncio
async def test_graph_service_updates_entity_with_quality_properties():
    store = AsyncMock()
    store.update_entity.return_value = True
    service = GraphService(store)

    ok = await service.update_entity(
        item_id="entity-1",
        name="明火",
        entity_type="IGNITION_SOURCE",
        description="引火源",
        evidence_text="明火引燃液化石油气",
        source_chunk_id="chunk-1",
        confidence=0.9,
    )

    assert ok is True
    args = store.update_entity.await_args.args
    assert args[0] == "entity-1"
    assert args[1] == "IGNITION_SOURCE"
    assert args[2]["name"] == "明火"
    assert args[2]["quality_level"] == "high"


@pytest.mark.asyncio
async def test_graph_service_rejects_invalid_relation_type_on_edit():
    service = GraphService(AsyncMock())

    with pytest.raises(ValueError, match="不支持的关系类型"):
        await service.update_relation(
            item_id="rel-1",
            from_entity="明火",
            to_entity="液化石油气",
            relation="BAD_REL",
        )


@pytest.mark.asyncio
async def test_graph_service_soft_merges_entities():
    store = AsyncMock()
    store.merge_entities.return_value = True
    service = GraphService(store)

    ok = await service.merge_entities(
        source_id="source",
        target_id="target",
        name="液化石油气",
        entity_type="EXPLOSIVE",
    )

    assert ok is True
    store.merge_entities.assert_awaited_once()
    props = store.merge_entities.await_args.args[2]
    assert props["name"] == "液化石油气"
    assert props["type"] == "EXPLOSIVE"
    assert props["review_status"] == "pending"
