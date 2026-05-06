import uuid
import logging
from app.core.graph_store import IGraphStore
from app.models.entity import Entity, Relation, SubGraphData
from app.services.kg_schema import ENTITY_TYPE_SET, RELATION_TYPE_SET, normalize_confidence
from app.services.graph_quality import evaluate_entity_quality, evaluate_relation_quality

logger = logging.getLogger(__name__)


class GraphService:
    """图谱服务 — 封装 Neo4j 实体/关系操作"""

    def __init__(self, store: IGraphStore):
        self._store = store

    async def upsert_entities(self, entities: list[Entity], doc_id: str = "") -> dict[str, str]:
        """MERGE entities: if name exists, add doc_id to source_doc_ids; else create."""
        name_to_uuid: dict[str, str] = {}
        for entity in entities:
            entity_uuid = entity.id or uuid.uuid4().hex[:12]
            quality = evaluate_entity_quality(entity)
            match_props = {"name": entity.name, "type": entity.type}
            set_props = {
                "uuid": entity_uuid,
                "description": entity.description,
                "source_doc_id": doc_id,
                "source_chunk_id": entity.source_chunk_id,
                "page_num": entity.page_num,
                "evidence_text": entity.evidence_text,
                "confidence": entity.confidence,
                "source_text": entity.source_text,
                "review_status": entity.properties.get("review_status", "pending"),
                **entity.properties,
                **quality.as_properties(),
            }
            try:
                node_uuid = await self._store.merge_entity(
                    label=entity.type,
                    match_props=match_props,
                    set_props=set_props,
                    doc_id=doc_id,
                )
                name_to_uuid[entity.name] = node_uuid or entity_uuid
            except Exception as e:
                logger.warning(f"合并实体节点失败 [{entity.name}]: {e}")
        return name_to_uuid

    async def upsert_relations(self, relations: list[Relation], doc_id: str = "") -> None:
        """批量创建关系 — 按实体 name 属性匹配节点，记录 source_doc_id 用于安全删除"""
        for rel in relations:
            quality = evaluate_relation_quality(rel)
            props = {
                "description": rel.description,
                "source_doc_id": doc_id,
                "source_chunk_id": rel.source_chunk_id,
                "page_num": rel.page_num,
                "evidence_text": rel.evidence_text,
                "confidence": rel.confidence,
                "validation_status": rel.validation_status,
                "review_status": rel.properties.get("review_status", "pending"),
                **rel.properties,
                **quality.as_properties(),
            }
            try:
                await self._store.create_relationship_by_name(
                    from_name=rel.from_entity,
                    to_name=rel.to_entity,
                    rel_type=rel.relation,
                    properties=props,
                )
            except Exception as e:
                logger.warning(
                    f"创建关系失败 [{rel.from_entity}]-[{rel.relation}]->[{rel.to_entity}]: {e}"
                )

    async def safe_delete_by_doc_id(self, doc_id: str) -> dict:
        """安全删除: 移除 doc_id 引用，仅删除孤儿节点和关系。返回统计信息。"""
        stats = await self._store.safe_delete_by_doc_id(doc_id)
        logger.info(
            f"安全删除 doc_id={doc_id}: "
            f"relations={stats['deleted_relations']}, entities={stats['deleted_entities']}"
        )
        return stats

    async def delete_by_doc_id(self, doc_id: str) -> None:
        """向后兼容: 委托给安全删除"""
        await self.safe_delete_by_doc_id(doc_id)

    async def search_subgraph(self, query: str, hops: int = 2) -> SubGraphData:
        """按实体名检索子图"""
        subgraph = await self._store.search_subgraph(query, hops=hops)
        nodes = [
            {
                "id": n.id,
                "label": n.label,
                "name": n.properties.get("name", n.id),
                "type": n.properties.get("type", ""),
                "properties": n.properties,
            }
            for n in subgraph.nodes
        ]
        edges = [
            {
                "from": e.from_id,
                "to": e.to_id,
                "label": e.type,
                "properties": e.properties,
            }
            for e in subgraph.edges
        ]
        return SubGraphData(nodes=nodes, edges=edges)

    async def search_entities(
        self, keyword: str, entity_types: list[str] | None = None
    ) -> list[dict]:
        keywords = [kw.strip() for kw in keyword.split() if kw.strip()]
        if not keywords:
            return []
        results = await self._store.search_entities(keywords, labels=entity_types)
        return results

    async def stats(self) -> dict:
        return await self._store.stats()

    async def list_review_items(
        self,
        item_type: str = "entity",
        status: str | None = None,
        limit: int = 100,
        quality_level: str | None = None,
    ) -> list[dict]:
        clean_type = item_type if item_type in {"entity", "relation"} else "entity"
        return await self._store.list_review_items(
            clean_type,
            status=status,
            limit=limit,
            quality_level=quality_level,
        )

    async def update_review_status(
        self,
        item_type: str,
        item_id: str,
        status: str,
        note: str = "",
    ) -> bool:
        clean_type = item_type if item_type in {"entity", "relation"} else "entity"
        return await self._store.update_review_status(clean_type, item_id, status, note=note)

    async def quality_overview(self) -> dict:
        return await self._store.quality_overview()

    async def update_entity(
        self,
        item_id: str,
        name: str,
        entity_type: str,
        description: str = "",
        evidence_text: str = "",
        source_chunk_id: str = "",
        page_num: int | None = None,
        confidence: float = 0.0,
    ) -> bool:
        clean_name = name.strip()
        clean_type = entity_type.strip().upper()
        if not clean_name:
            raise ValueError("节点名称不能为空")
        if clean_type not in ENTITY_TYPE_SET:
            raise ValueError(f"不支持的节点类型: {entity_type}")
        entity = Entity(
            name=clean_name,
            type=clean_type,
            description=description.strip(),
            evidence_text=evidence_text.strip(),
            source_chunk_id=source_chunk_id.strip(),
            page_num=page_num,
            confidence=normalize_confidence(confidence, default=0.75),
        )
        quality = evaluate_entity_quality(entity)
        props = {
            "name": entity.name,
            "type": entity.type,
            "description": entity.description,
            "evidence_text": entity.evidence_text,
            "source_chunk_id": entity.source_chunk_id,
            "page_num": entity.page_num,
            "confidence": entity.confidence,
            "review_status": "pending",
            **quality.as_properties(),
        }
        return await self._store.update_entity(item_id, clean_type, props)

    async def update_relation(
        self,
        item_id: str,
        from_entity: str,
        to_entity: str,
        relation: str,
        description: str = "",
        evidence_text: str = "",
        source_chunk_id: str = "",
        page_num: int | None = None,
        confidence: float = 0.0,
    ) -> bool:
        clean_from = from_entity.strip()
        clean_to = to_entity.strip()
        clean_relation = relation.strip().upper()
        if not clean_from or not clean_to:
            raise ValueError("关系起点和终点不能为空")
        if clean_relation not in RELATION_TYPE_SET:
            raise ValueError(f"不支持的关系类型: {relation}")
        rel = Relation(
            from_entity=clean_from,
            to_entity=clean_to,
            relation=clean_relation,
            description=description.strip(),
            evidence_text=evidence_text.strip(),
            source_chunk_id=source_chunk_id.strip(),
            page_num=page_num,
            confidence=normalize_confidence(confidence, default=0.7),
            validation_status="valid",
        )
        quality = evaluate_relation_quality(rel)
        props = {
            "description": rel.description,
            "evidence_text": rel.evidence_text,
            "source_chunk_id": rel.source_chunk_id,
            "page_num": rel.page_num,
            "confidence": rel.confidence,
            "validation_status": "manual_edited",
            "review_status": "pending",
            **quality.as_properties(),
        }
        return await self._store.update_relationship(
            item_id=item_id,
            from_identifier=clean_from,
            to_identifier=clean_to,
            rel_type=clean_relation,
            properties=props,
        )

    async def merge_entities(
        self,
        source_id: str,
        target_id: str,
        name: str = "",
        entity_type: str = "",
        description: str = "",
        evidence_text: str = "",
    ) -> bool:
        props: dict = {}
        if name.strip():
            props["name"] = name.strip()
        if entity_type.strip():
            clean_type = entity_type.strip().upper()
            if clean_type not in ENTITY_TYPE_SET:
                raise ValueError(f"不支持的节点类型: {entity_type}")
            props["type"] = clean_type
        if description.strip():
            props["description"] = description.strip()
        if evidence_text.strip():
            props["evidence_text"] = evidence_text.strip()
        props["review_status"] = "pending"
        return await self._store.merge_entities(source_id.strip(), target_id.strip(), props)
