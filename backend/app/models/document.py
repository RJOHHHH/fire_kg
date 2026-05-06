"""Document & ProcessingTask data models for SQLite-backed metadata storage."""

from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, Field


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ── Document Status ────────────────────────────────────────────

DOC_STATUSES = [
    "uploaded",
    "parsing",
    "parsed",
    "chunking",
    "embedding",
    "extracting_entities",
    "extracting_relations",
    "indexing_graph",
    "completed",
    "failed",
    "deleted",
]

ACTIVE_STATUSES = [s for s in DOC_STATUSES if s not in ("completed", "failed", "deleted")]

# ── Document Record ────────────────────────────────────────────

class DocumentRecord(BaseModel):
    doc_id: str
    filename: str
    original_filename: str
    file_type: str           # pdf | docx | txt
    file_size: int = 0
    file_hash: str = ""
    storage_path: str = ""
    status: str = "uploaded"
    progress: float = 0.0
    current_step: str = ""
    error_message: str | None = None
    warning: str | None = None
    uploaded_at: datetime = Field(default_factory=_utcnow)
    processed_at: datetime | None = None
    deleted_at: datetime | None = None
    chunk_count: int = 0
    entity_count: int = 0
    relation_count: int = 0
    parser_version: str = "1.0"
    chunker_version: str = "2.0"
    embedding_model: str = "BAAI/bge-small-zh-v1.5"
    extractor_prompt_version: str = "1.0"
    metadata: dict = Field(default_factory=dict)

    model_config = {"from_attributes": True}


# ── Document List / Response ───────────────────────────────────

class DocumentListResponse(BaseModel):
    items: list[DocumentRecord]
    total: int
    page: int
    size: int


class IngestResult(BaseModel):
    doc_id: str
    filename: str
    chunk_count: int
    entity_count: int
    relation_count: int
    status: str


class DocumentStatusResponse(BaseModel):
    doc_id: str
    filename: str
    original_filename: str
    file_type: str
    file_size: int
    status: str
    progress: float
    current_step: str
    error_message: str | None
    warning: str | None
    chunk_count: int
    entity_count: int
    relation_count: int
    uploaded_at: str
    processed_at: str | None


# ── Processing Task ────────────────────────────────────────────

class ProcessingTaskRecord(BaseModel):
    task_id: str
    doc_id: str
    task_type: str          # ingest | reprocess | delete
    status: str             # pending | running | completed | failed
    progress: float = 0.0
    current_step: str = ""
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    logs: list[dict] = Field(default_factory=list)

    model_config = {"from_attributes": True}


# ── Chunk (kept compatible, extended for v2) ───────────────────

class Chunk(BaseModel):
    id: str
    text: str
    doc_id: str = ""
    chunk_index: int = 0
    start_char: int = 0
    end_char: int = 0
    page_num: int | None = None
    section_title: str = ""
    token_count: int = 0
    metadata: dict = Field(default_factory=dict)


# ── Unified API Response ───────────────────────────────────────

class APIResponse(BaseModel):
    success: bool
    data: Any | None = None
    error: dict | None = None
