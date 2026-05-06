"""SQLite-backed storage for Document and ProcessingTask metadata."""

import json
import os
import asyncio
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    doc_id              TEXT PRIMARY KEY,
    filename            TEXT NOT NULL,
    original_filename   TEXT NOT NULL,
    file_type           TEXT NOT NULL,
    file_size           INTEGER DEFAULT 0,
    file_hash           TEXT DEFAULT '',
    storage_path        TEXT DEFAULT '',
    status              TEXT DEFAULT 'uploaded',
    progress            REAL DEFAULT 0.0,
    current_step        TEXT DEFAULT '',
    error_message       TEXT,
    warning             TEXT,
    uploaded_at         TEXT NOT NULL,
    processed_at        TEXT,
    deleted_at          TEXT,
    chunk_count         INTEGER DEFAULT 0,
    entity_count        INTEGER DEFAULT 0,
    relation_count      INTEGER DEFAULT 0,
    parser_version      TEXT DEFAULT '1.0',
    chunker_version     TEXT DEFAULT '2.0',
    embedding_model     TEXT DEFAULT '',
    extractor_prompt_version TEXT DEFAULT '1.0',
    metadata_json       TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS processing_tasks (
    task_id             TEXT PRIMARY KEY,
    doc_id              TEXT NOT NULL,
    task_type           TEXT NOT NULL,
    status              TEXT DEFAULT 'pending',
    progress            REAL DEFAULT 0.0,
    current_step        TEXT DEFAULT '',
    error_message       TEXT,
    started_at          TEXT,
    finished_at         TEXT,
    logs_json           TEXT DEFAULT '[]',
    FOREIGN KEY (doc_id) REFERENCES documents(doc_id)
);

CREATE INDEX IF NOT EXISTS idx_documents_hash ON documents(file_hash);
CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);
CREATE INDEX IF NOT EXISTS idx_tasks_doc_id ON processing_tasks(doc_id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class DocumentStore:
    """SQLite metadata store — async-safe with a connection lock."""

    def __init__(self, db_path: str):
        self._db_path = db_path
        self._lock = asyncio.Lock()

    async def _ensure_db(self) -> None:
        os.makedirs(os.path.dirname(self._db_path), exist_ok=True)

    async def _get_conn(self):
        import aiosqlite
        await self._ensure_db()
        return await aiosqlite.connect(self._db_path)

    async def init(self) -> None:
        """Create tables on first startup."""
        async with self._lock:
            conn = await self._get_conn()
            try:
                await conn.executescript(SCHEMA)
                await conn.commit()
                logger.info("SQLite tables initialized")
            finally:
                await conn.close()

    # ── Document CRUD ──────────────────────────────────────────

    async def insert_document(self, doc: dict) -> dict:
        async with self._lock:
            conn = await self._get_conn()
            try:
                meta_json = json.dumps(doc.get("metadata", {}), ensure_ascii=False)
                await conn.execute(
                    """INSERT INTO documents (
                        doc_id, filename, original_filename, file_type,
                        file_size, file_hash, storage_path, status,
                        progress, current_step, error_message, warning,
                        uploaded_at, processed_at, deleted_at,
                        chunk_count, entity_count, relation_count,
                        parser_version, chunker_version, embedding_model,
                        extractor_prompt_version, metadata_json
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        doc["doc_id"], doc["filename"], doc["original_filename"],
                        doc["file_type"], doc.get("file_size", 0),
                        doc.get("file_hash", ""), doc.get("storage_path", ""),
                        doc.get("status", "uploaded"), doc.get("progress", 0.0),
                        doc.get("current_step", ""), doc.get("error_message"),
                        doc.get("warning"), doc.get("uploaded_at", _now()),
                        doc.get("processed_at"), doc.get("deleted_at"),
                        doc.get("chunk_count", 0), doc.get("entity_count", 0),
                        doc.get("relation_count", 0), doc.get("parser_version", "1.0"),
                        doc.get("chunker_version", "2.0"), doc.get("embedding_model", ""),
                        doc.get("extractor_prompt_version", "1.0"), meta_json,
                    ),
                )
                await conn.commit()
                return doc
            finally:
                await conn.close()

    async def get_document(self, doc_id: str) -> dict | None:
        conn = await self._get_conn()
        try:
            cursor = await conn.execute("SELECT * FROM documents WHERE doc_id=?", (doc_id,))
            row = await cursor.fetchone()
            if row is None:
                return None
            return self._row_to_doc(row)
        finally:
            await conn.close()

    async def get_document_by_hash(self, file_hash: str) -> dict | None:
        conn = await self._get_conn()
        try:
            cursor = await conn.execute(
                "SELECT * FROM documents WHERE file_hash=? AND status!='deleted'",
                (file_hash,),
            )
            row = await cursor.fetchone()
            return self._row_to_doc(row) if row else None
        finally:
            await conn.close()

    async def update_status(
        self, doc_id: str, status: str, **extra
    ) -> None:
        async with self._lock:
            conn = await self._get_conn()
            try:
                sets = ["status=?", "current_step=?"]
                params: list = [status, extra.get("current_step", "")]
                for key in ("progress", "error_message", "warning", "chunk_count",
                            "entity_count", "relation_count"):
                    if key in extra:
                        sets.append(f"{key}=?")
                        params.append(extra[key])
                if status in ("completed", "failed"):
                    sets.append("processed_at=?")
                    params.append(_now())
                params.append(doc_id)
                sql = f"UPDATE documents SET {', '.join(sets)} WHERE doc_id=?"
                await conn.execute(sql, params)
                await conn.commit()
            finally:
                await conn.close()

    async def update_metadata(self, doc_id: str, metadata: dict) -> None:
        async with self._lock:
            conn = await self._get_conn()
            try:
                await conn.execute(
                    "UPDATE documents SET metadata_json=? WHERE doc_id=?",
                    (json.dumps(metadata, ensure_ascii=False), doc_id),
                )
                await conn.commit()
            finally:
                await conn.close()

    async def soft_delete_document(self, doc_id: str) -> None:
        async with self._lock:
            conn = await self._get_conn()
            try:
                await conn.execute(
                    "UPDATE documents SET status='deleted', deleted_at=? WHERE doc_id=?",
                    (_now(), doc_id),
                )
                await conn.commit()
            finally:
                await conn.close()

    async def list_documents(
        self, page: int = 1, size: int = 20, status_filter: str | None = None
    ) -> tuple[list[dict], int]:
        conn = await self._get_conn()
        try:
            where = "WHERE status!='deleted'"
            params: tuple = ()
            if status_filter:
                where += " AND status=?"
                params = (status_filter,)
            count_cursor = await conn.execute(
                f"SELECT COUNT(*) FROM documents {where}", params
            )
            count_row = await count_cursor.fetchone()
            total = count_row[0]
            offset = (page - 1) * size
            cursor = await conn.execute(
                f"SELECT * FROM documents {where} ORDER BY uploaded_at DESC LIMIT ? OFFSET ?",
                (*params, size, offset),
            )
            rows = await cursor.fetchall()
            return [self._row_to_doc(r) for r in rows], total
        finally:
            await conn.close()

    # ── ProcessingTask CRUD ─────────────────────────────────────

    async def create_task(self, task: dict) -> dict:
        async with self._lock:
            conn = await self._get_conn()
            try:
                logs_json = json.dumps(task.get("logs", []), ensure_ascii=False)
                await conn.execute(
                    """INSERT INTO processing_tasks (
                        task_id, doc_id, task_type, status, progress,
                        current_step, error_message, started_at, finished_at, logs_json
                    ) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (
                        task["task_id"], task["doc_id"], task["task_type"],
                        task.get("status", "pending"), task.get("progress", 0.0),
                        task.get("current_step", ""), task.get("error_message"),
                        task.get("started_at"), task.get("finished_at"), logs_json,
                    ),
                )
                await conn.commit()
                return task
            finally:
                await conn.close()

    async def update_task(
        self, task_id: str, status: str, **extra
    ) -> None:
        async with self._lock:
            conn = await self._get_conn()
            try:
                sets = ["status=?"]
                params: list = [status]
                for key in ("progress", "current_step", "error_message"):
                    if key in extra:
                        sets.append(f"{key}=?")
                        params.append(extra[key])
                if status == "running" and extra.get("started_at"):
                    sets.append("started_at=?")
                    params.append(extra["started_at"])
                if status in ("completed", "failed"):
                    sets.append("finished_at=?")
                    params.append(_now())
                params.append(task_id)
                sql = f"UPDATE processing_tasks SET {', '.join(sets)} WHERE task_id=?"
                await conn.execute(sql, params)
                await conn.commit()
            finally:
                await conn.close()

    async def get_latest_task(self, doc_id: str, task_type: str = "ingest") -> dict | None:
        conn = await self._get_conn()
        try:
            cursor = await conn.execute(
                """SELECT * FROM processing_tasks
                   WHERE doc_id=? AND task_type=?
                   ORDER BY started_at DESC LIMIT 1""",
                (doc_id, task_type),
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            return self._row_to_task(row)
        finally:
            await conn.close()

    async def get_active_task(self, doc_id: str, task_type: str = "ingest") -> dict | None:
        """Return the newest pending/running task for a document, if any."""
        conn = await self._get_conn()
        try:
            cursor = await conn.execute(
                """SELECT * FROM processing_tasks
                   WHERE doc_id=? AND task_type=? AND status IN ('pending', 'running')
                   ORDER BY rowid DESC LIMIT 1""",
                (doc_id, task_type),
            )
            row = await cursor.fetchone()
            return self._row_to_task(row) if row else None
        finally:
            await conn.close()

    async def list_recoverable_tasks(self, task_type: str = "ingest") -> list[dict]:
        """List unfinished tasks that should be re-enqueued after process restart."""
        conn = await self._get_conn()
        try:
            cursor = await conn.execute(
                """SELECT t.* FROM processing_tasks t
                   JOIN documents d ON d.doc_id = t.doc_id
                   WHERE t.task_type=?
                     AND t.status IN ('pending', 'running')
                     AND d.status NOT IN ('completed', 'failed', 'deleted')
                   ORDER BY t.rowid ASC""",
                (task_type,),
            )
            rows = await cursor.fetchall()
            return [self._row_to_task(row) for row in rows]
        finally:
            await conn.close()

    async def append_task_log(self, task_id: str, level: str, message: str) -> None:
        async with self._lock:
            conn = await self._get_conn()
            try:
                cursor = await conn.execute(
                    "SELECT logs_json FROM processing_tasks WHERE task_id=?", (task_id,)
                )
                row = await cursor.fetchone()
                if row is None:
                    return
                logs = json.loads(row[0])
                logs.append({
                    "timestamp": _now(),
                    "level": level,
                    "message": message,
                })
                await conn.execute(
                    "UPDATE processing_tasks SET logs_json=? WHERE task_id=?",
                    (json.dumps(logs, ensure_ascii=False), task_id),
                )
                await conn.commit()
            finally:
                await conn.close()

    # ── Serialization helpers ───────────────────────────────────

    def _row_to_doc(self, row) -> dict:
        cols = [
            "doc_id", "filename", "original_filename", "file_type",
            "file_size", "file_hash", "storage_path", "status",
            "progress", "current_step", "error_message", "warning",
            "uploaded_at", "processed_at", "deleted_at",
            "chunk_count", "entity_count", "relation_count",
            "parser_version", "chunker_version", "embedding_model",
            "extractor_prompt_version", "metadata_json",
        ]
        d = dict(zip(cols, row))
        try:
            d["metadata"] = json.loads(d.pop("metadata_json", "{}"))
        except (json.JSONDecodeError, TypeError):
            d["metadata"] = {}
        return d

    def _row_to_task(self, row) -> dict:
        cols = [
            "task_id", "doc_id", "task_type", "status", "progress",
            "current_step", "error_message", "started_at", "finished_at",
            "logs_json",
        ]
        d = dict(zip(cols, row))
        try:
            d["logs"] = json.loads(d.pop("logs_json", "[]"))
        except (json.JSONDecodeError, TypeError):
            d["logs"] = []
        return d
