"""SQLite storage for transcript comparison records and extracted statements."""

import asyncio
import json
import os
import uuid
from datetime import datetime, timezone


SCHEMA = """
CREATE TABLE IF NOT EXISTS transcripts (
    id              TEXT PRIMARY KEY,
    title           TEXT NOT NULL,
    person_name     TEXT DEFAULT '',
    role            TEXT DEFAULT '',
    transcript_time TEXT DEFAULT '',
    case_id         TEXT DEFAULT '',
    text            TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    metadata_json   TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS transcript_statements (
    id              TEXT PRIMARY KEY,
    transcript_id   TEXT NOT NULL,
    sequence        INTEGER DEFAULT 0,
    speaker         TEXT DEFAULT '',
    statement_type  TEXT DEFAULT 'fact',
    time_text       TEXT DEFAULT '',
    normalized_time INTEGER,
    location        TEXT DEFAULT '',
    subject         TEXT DEFAULT '',
    action          TEXT DEFAULT '',
    object          TEXT DEFAULT '',
    polarity        TEXT DEFAULT 'affirmed',
    certainty       TEXT DEFAULT 'high',
    evidence_text   TEXT DEFAULT '',
    FOREIGN KEY (transcript_id) REFERENCES transcripts(id)
);

CREATE INDEX IF NOT EXISTS idx_transcripts_created_at ON transcripts(created_at);
CREATE INDEX IF NOT EXISTS idx_transcript_statements_transcript_id ON transcript_statements(transcript_id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TranscriptStore:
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
        async with self._lock:
            conn = await self._get_conn()
            try:
                await conn.executescript(SCHEMA)
                await conn.commit()
            finally:
                await conn.close()

    async def create_transcript(self, data: dict, statements: list[dict]) -> dict:
        transcript = {
            "id": uuid.uuid4().hex[:16],
            "title": data["title"],
            "person_name": data.get("person_name", ""),
            "role": data.get("role", ""),
            "transcript_time": data.get("transcript_time", ""),
            "case_id": data.get("case_id", ""),
            "text": data["text"],
            "created_at": _now(),
            "metadata": data.get("metadata", {}),
        }
        async with self._lock:
            conn = await self._get_conn()
            try:
                await conn.execute(
                    """INSERT INTO transcripts (
                        id, title, person_name, role, transcript_time, case_id,
                        text, created_at, metadata_json
                    ) VALUES (?,?,?,?,?,?,?,?,?)""",
                    (
                        transcript["id"],
                        transcript["title"],
                        transcript["person_name"],
                        transcript["role"],
                        transcript["transcript_time"],
                        transcript["case_id"],
                        transcript["text"],
                        transcript["created_at"],
                        json.dumps(transcript["metadata"], ensure_ascii=False),
                    ),
                )
                await self._replace_statements(conn, transcript["id"], statements)
                await conn.commit()
            finally:
                await conn.close()
        transcript["statement_count"] = len(statements)
        return transcript

    async def list_transcripts(self, limit: int = 100) -> list[dict]:
        conn = await self._get_conn()
        try:
            cursor = await conn.execute(
                """SELECT t.*, COUNT(s.id) AS statement_count
                   FROM transcripts t
                   LEFT JOIN transcript_statements s ON s.transcript_id = t.id
                   GROUP BY t.id
                   ORDER BY t.created_at DESC
                   LIMIT ?""",
                (max(1, min(limit, 300)),),
            )
            rows = await cursor.fetchall()
            return [self._row_to_transcript(row) for row in rows]
        finally:
            await conn.close()

    async def get_transcript(self, transcript_id: str) -> dict | None:
        conn = await self._get_conn()
        try:
            cursor = await conn.execute(
                """SELECT t.*, COUNT(s.id) AS statement_count
                   FROM transcripts t
                   LEFT JOIN transcript_statements s ON s.transcript_id = t.id
                   WHERE t.id=?
                   GROUP BY t.id""",
                (transcript_id,),
            )
            row = await cursor.fetchone()
            return self._row_to_transcript(row) if row else None
        finally:
            await conn.close()

    async def get_statements(self, transcript_ids: list[str]) -> list[dict]:
        if not transcript_ids:
            return []
        placeholders = ",".join("?" for _ in transcript_ids)
        conn = await self._get_conn()
        try:
            cursor = await conn.execute(
                f"""SELECT * FROM transcript_statements
                    WHERE transcript_id IN ({placeholders})
                    ORDER BY transcript_id, sequence""",
                tuple(transcript_ids),
            )
            rows = await cursor.fetchall()
            return [self._row_to_statement(row) for row in rows]
        finally:
            await conn.close()

    async def delete_transcript(self, transcript_id: str) -> bool:
        async with self._lock:
            conn = await self._get_conn()
            try:
                await conn.execute("DELETE FROM transcript_statements WHERE transcript_id=?", (transcript_id,))
                cursor = await conn.execute("DELETE FROM transcripts WHERE id=?", (transcript_id,))
                await conn.commit()
                return cursor.rowcount > 0
            finally:
                await conn.close()

    async def _replace_statements(self, conn, transcript_id: str, statements: list[dict]) -> None:
        await conn.execute("DELETE FROM transcript_statements WHERE transcript_id=?", (transcript_id,))
        for index, statement in enumerate(statements):
            await conn.execute(
                """INSERT INTO transcript_statements (
                    id, transcript_id, sequence, speaker, statement_type, time_text,
                    normalized_time, location, subject, action, object, polarity,
                    certainty, evidence_text
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    uuid.uuid4().hex[:16],
                    transcript_id,
                    index,
                    statement.get("speaker", ""),
                    statement.get("statement_type", "fact"),
                    statement.get("time_text", ""),
                    statement.get("normalized_time"),
                    statement.get("location", ""),
                    statement.get("subject", ""),
                    statement.get("action", ""),
                    statement.get("object", ""),
                    statement.get("polarity", "affirmed"),
                    statement.get("certainty", "high"),
                    statement.get("evidence_text", ""),
                ),
            )

    def _row_to_transcript(self, row) -> dict:
        cols = [
            "id",
            "title",
            "person_name",
            "role",
            "transcript_time",
            "case_id",
            "text",
            "created_at",
            "metadata_json",
            "statement_count",
        ]
        data = dict(zip(cols, row))
        try:
            data["metadata"] = json.loads(data.pop("metadata_json") or "{}")
        except (json.JSONDecodeError, TypeError):
            data["metadata"] = {}
        return data

    def _row_to_statement(self, row) -> dict:
        cols = [
            "id",
            "transcript_id",
            "sequence",
            "speaker",
            "statement_type",
            "time_text",
            "normalized_time",
            "location",
            "subject",
            "action",
            "object",
            "polarity",
            "certainty",
            "evidence_text",
        ]
        return dict(zip(cols, row))
