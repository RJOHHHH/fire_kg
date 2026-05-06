"""SQLite-backed store for RAG evaluation cases."""

from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timezone

from app.models.evaluation import EvalCaseItem


SCHEMA = """
CREATE TABLE IF NOT EXISTS eval_cases (
    case_id                    TEXT PRIMARY KEY,
    question                   TEXT NOT NULL,
    category                   TEXT DEFAULT 'general',
    expected_terms_json        TEXT DEFAULT '[]',
    expected_doc_ids_json      TEXT DEFAULT '[]',
    expected_answer_terms_json TEXT DEFAULT '[]',
    enabled                    INTEGER DEFAULT 1,
    created_at                 TEXT NOT NULL,
    updated_at                 TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_eval_cases_enabled ON eval_cases(enabled);
CREATE INDEX IF NOT EXISTS idx_eval_cases_category ON eval_cases(category);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class EvaluationStore:
    """Evaluation case CRUD storage."""

    def __init__(self, db_path: str):
        self._db_path = db_path
        self._lock = asyncio.Lock()

    async def _ensure_db(self) -> None:
        os.makedirs(os.path.dirname(self._db_path), exist_ok=True)

    async def _get_conn(self):
        import aiosqlite

        await self._ensure_db()
        return await aiosqlite.connect(self._db_path)

    async def init(self, defaults: list[EvalCaseItem] | None = None) -> None:
        async with self._lock:
            conn = await self._get_conn()
            try:
                await conn.executescript(SCHEMA)
                if defaults:
                    count_cursor = await conn.execute("SELECT COUNT(*) FROM eval_cases")
                    count_row = await count_cursor.fetchone()
                    if count_row and count_row[0] == 0:
                        for case in defaults:
                            await self._upsert(conn, case)
                await conn.commit()
            finally:
                await conn.close()

    async def list_cases(self, include_disabled: bool = False) -> list[EvalCaseItem]:
        conn = await self._get_conn()
        try:
            where = "" if include_disabled else "WHERE enabled=1"
            cursor = await conn.execute(
                f"SELECT * FROM eval_cases {where} ORDER BY category ASC, case_id ASC"
            )
            rows = await cursor.fetchall()
            return [self._row_to_case(row) for row in rows]
        finally:
            await conn.close()

    async def get_case(self, case_id: str) -> EvalCaseItem | None:
        conn = await self._get_conn()
        try:
            cursor = await conn.execute("SELECT * FROM eval_cases WHERE case_id=?", (case_id,))
            row = await cursor.fetchone()
            return self._row_to_case(row) if row else None
        finally:
            await conn.close()

    async def upsert_case(self, case: EvalCaseItem) -> EvalCaseItem:
        async with self._lock:
            conn = await self._get_conn()
            try:
                await self._upsert(conn, case)
                await conn.commit()
                return case
            finally:
                await conn.close()

    async def delete_case(self, case_id: str) -> bool:
        async with self._lock:
            conn = await self._get_conn()
            try:
                cursor = await conn.execute("DELETE FROM eval_cases WHERE case_id=?", (case_id,))
                await conn.commit()
                return cursor.rowcount > 0
            finally:
                await conn.close()

    async def import_cases(self, cases: list[EvalCaseItem], overwrite: bool = True) -> dict:
        async with self._lock:
            conn = await self._get_conn()
            try:
                inserted = 0
                skipped = 0
                for case in cases:
                    existing = await conn.execute(
                        "SELECT case_id FROM eval_cases WHERE case_id=?",
                        (case.id,),
                    )
                    if await existing.fetchone() and not overwrite:
                        skipped += 1
                        continue
                    await self._upsert(conn, case)
                    inserted += 1
                await conn.commit()
                return {"imported": inserted, "skipped": skipped}
            finally:
                await conn.close()

    async def _upsert(self, conn, case: EvalCaseItem) -> None:
        now = _now()
        await conn.execute(
            """
            INSERT INTO eval_cases (
                case_id, question, category, expected_terms_json,
                expected_doc_ids_json, expected_answer_terms_json,
                enabled, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(case_id) DO UPDATE SET
                question=excluded.question,
                category=excluded.category,
                expected_terms_json=excluded.expected_terms_json,
                expected_doc_ids_json=excluded.expected_doc_ids_json,
                expected_answer_terms_json=excluded.expected_answer_terms_json,
                enabled=excluded.enabled,
                updated_at=excluded.updated_at
            """,
            (
                case.id,
                case.question,
                case.category,
                json.dumps(case.expected_terms, ensure_ascii=False),
                json.dumps(case.expected_doc_ids, ensure_ascii=False),
                json.dumps(case.expected_answer_terms, ensure_ascii=False),
                1 if case.enabled else 0,
                now,
                now,
            ),
        )

    def _row_to_case(self, row) -> EvalCaseItem:
        cols = [
            "id",
            "question",
            "category",
            "expected_terms_json",
            "expected_doc_ids_json",
            "expected_answer_terms_json",
            "enabled",
            "created_at",
            "updated_at",
        ]
        data = dict(zip(cols, row))
        return EvalCaseItem(
            id=data["id"],
            question=data["question"],
            category=data["category"] or "general",
            expected_terms=self._loads(data["expected_terms_json"]),
            expected_doc_ids=self._loads(data["expected_doc_ids_json"]),
            expected_answer_terms=self._loads(data["expected_answer_terms_json"]),
            enabled=bool(data["enabled"]),
        )

    def _loads(self, value: str) -> list[str]:
        try:
            parsed = json.loads(value or "[]")
        except json.JSONDecodeError:
            return []
        return [str(item) for item in parsed] if isinstance(parsed, list) else []
