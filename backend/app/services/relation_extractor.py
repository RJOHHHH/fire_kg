import logging
from app.models.entity import Entity, Relation
from app.models.document import Chunk
from app.services.llm_service import LLMService
from app.services.kg_schema import (
    normalize_confidence,
    normalize_relation_type,
    relation_validation_status,
)

logger = logging.getLogger(__name__)


class RelationExtractor:
    """关系抽取 — 基于 LLM few-shot"""

    def __init__(self, llm_service: LLMService):
        self._llm = llm_service

    async def extract(
        self,
        text: str,
        entities: list[Entity],
        chunks: list[Chunk] | None = None,
    ) -> list[Relation]:
        if len(entities) < 2:
            return []

        entity_by_name = {e.name: e for e in entities}
        entity_dicts = [
            {"name": e.name, "type": e.type}
            for e in entities
        ]

        # 优先按 chunk 抽取，便于给关系绑定 chunk/page 证据来源。
        segments = self._build_segments(text, chunks)
        all_relations: list[Relation] = []
        seen: set[tuple] = set()
        skipped = 0
        auto_reversed = 0

        for segment in segments:
            raw_relations = await self._llm.extract_relations(segment["text"], entity_dicts)
            for raw in raw_relations:
                from_name = raw.get("from_entity", "").strip()
                to_name = raw.get("to_entity", "").strip()
                rel_type = normalize_relation_type(raw.get("relation"))
                if not from_name or not to_name:
                    continue
                from_entity = entity_by_name.get(from_name)
                to_entity = entity_by_name.get(to_name)
                if from_entity is None or to_entity is None:
                    skipped += 1
                    continue

                validation_status = relation_validation_status(
                    rel_type, from_entity.type, to_entity.type
                )
                original_from, original_to = from_name, to_name
                properties = dict(raw.get("properties") or {})
                if validation_status == "reverse_valid":
                    from_name, to_name = to_name, from_name
                    from_entity, to_entity = to_entity, from_entity
                    properties.update({
                        "auto_reversed": True,
                        "original_from_entity": original_from,
                        "original_to_entity": original_to,
                    })
                    validation_status = "auto_reversed"
                    auto_reversed += 1
                elif validation_status == "invalid":
                    skipped += 1
                    logger.info(
                        "跳过不符合 Schema 的关系: %s(%s)-[%s]->%s(%s)",
                        from_name, from_entity.type, rel_type, to_name, to_entity.type,
                    )
                    continue

                key = (from_name, to_name, rel_type)
                if key in seen:
                    continue
                seen.add(key)
                evidence_text = self._pick_evidence_text(raw, segment["text"], from_name, to_name)
                all_relations.append(Relation(
                    from_entity=from_name,
                    to_entity=to_name,
                    relation=rel_type,
                    description=raw.get("description", ""),
                    properties=properties,
                    source_chunk_id=segment.get("chunk_id", ""),
                    page_num=segment.get("page_num"),
                    evidence_text=evidence_text,
                    confidence=normalize_confidence(raw.get("confidence"), default=0.7),
                    validation_status=validation_status,
                ))

        logger.info(
            "关系抽取完成: %s 条关系, auto_reversed=%s, skipped=%s",
            len(all_relations), auto_reversed, skipped,
        )
        return all_relations

    def _build_segments(self, text: str, chunks: list[Chunk] | None) -> list[dict]:
        if chunks:
            return [
                {
                    "text": chunk.text,
                    "chunk_id": chunk.id,
                    "page_num": chunk.page_num,
                }
                for chunk in chunks
                if chunk.text.strip()
            ]
        return [
            {"text": segment, "chunk_id": "", "page_num": None}
            for segment in self._split_text(text, max_len=3000)
        ]

    def _pick_evidence_text(self, raw: dict, segment_text: str, from_name: str, to_name: str) -> str:
        evidence = str(raw.get("evidence_text") or raw.get("source_text") or "").strip()
        if evidence:
            return evidence[:500]
        positions = [idx for idx in (segment_text.find(from_name), segment_text.find(to_name)) if idx >= 0]
        if not positions:
            return segment_text[:240]
        start = max(0, min(positions) - 80)
        end = min(len(segment_text), max(positions) + max(len(from_name), len(to_name)) + 140)
        return segment_text[start:end].strip()

    def _split_text(self, text: str, max_len: int = 3000) -> list[str]:
        if len(text) <= max_len:
            return [text]
        segments = []
        for i in range(0, len(text), max_len):
            segments.append(text[i:i + max_len])
        return segments
