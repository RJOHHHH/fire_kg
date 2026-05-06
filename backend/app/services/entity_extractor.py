import uuid
import logging
from app.models.entity import Entity
from app.models.document import Chunk
from app.services.llm_service import LLMService
from app.services.kg_schema import ENTITY_TYPE_SET, normalize_confidence, normalize_entity_type

logger = logging.getLogger(__name__)


class EntityExtractor:
    """实体抽取 — 基于 LLM few-shot，支持大批量文本分段处理"""

    def __init__(self, llm_service: LLMService):
        self._llm = llm_service

    async def extract(
        self,
        text: str,
        entity_types: list[str] | None = None,
        chunks: list[Chunk] | None = None,
    ) -> list[Entity]:
        all_entities: list[Entity] = []
        seen: set[str] = set()

        # 优先按 chunk 抽取，便于将实体绑定到具体证据片段；无 chunk 时回退到全文分段。
        segments = self._build_segments(text, chunks)

        for segment in segments:
            raw_entities = await self._llm.extract_entities(segment["text"])
            for raw in raw_entities:
                name = raw.get("name", "").strip()
                etype = normalize_entity_type(raw.get("type"))
                if not name or name in seen:
                    continue
                if entity_types and etype not in entity_types:
                    continue
                seen.add(name)
                evidence_text = self._pick_evidence_text(raw, segment["text"], name)
                all_entities.append(Entity(
                    id=uuid.uuid4().hex[:12],
                    name=name,
                    type=etype,
                    description=raw.get("description", ""),
                    source_text=segment["text"][:200],
                    source_chunk_id=segment.get("chunk_id", ""),
                    page_num=segment.get("page_num"),
                    evidence_text=evidence_text,
                    confidence=normalize_confidence(raw.get("confidence"), default=0.75),
                ))

        logger.info(f"实体抽取完成: {len(all_entities)} 个实体")
        return all_entities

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

    def _pick_evidence_text(self, raw: dict, segment_text: str, name: str) -> str:
        evidence = str(raw.get("evidence_text") or raw.get("source_text") or "").strip()
        if evidence:
            return evidence[:500]
        index = segment_text.find(name)
        if index == -1:
            return segment_text[:200]
        start = max(0, index - 80)
        end = min(len(segment_text), index + len(name) + 120)
        return segment_text[start:end].strip()

    def _split_text(self, text: str, max_len: int = 3000) -> list[str]:
        if len(text) <= max_len:
            return [text]
        segments = []
        for i in range(0, len(text), max_len):
            segments.append(text[i:i + max_len])
        return segments
