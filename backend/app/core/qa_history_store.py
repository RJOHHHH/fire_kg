"""SQLite-backed storage for QA history and exportable evidence reports."""

import asyncio
import json
import os
import uuid
from datetime import datetime, timezone


SCHEMA = """
CREATE TABLE IF NOT EXISTS qa_history (
    id                     TEXT PRIMARY KEY,
    question               TEXT NOT NULL,
    answer                 TEXT NOT NULL,
    sources_json           TEXT DEFAULT '[]',
    entities_json          TEXT DEFAULT '[]',
    rewritten_queries_json TEXT DEFAULT '[]',
    model                  TEXT DEFAULT '',
    trace_id               TEXT DEFAULT '',
    use_graph              INTEGER DEFAULT 1,
    top_k                  INTEGER DEFAULT 5,
    created_at             TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_qa_history_created_at ON qa_history(created_at);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class QAHistoryStore:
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

    async def save_record(
        self,
        question: str,
        answer: str,
        sources: list[dict],
        entities: list[str],
        rewritten_queries: list[str],
        model: str = "",
        trace_id: str = "",
        use_graph: bool = True,
        top_k: int = 5,
    ) -> dict:
        record = {
            "id": uuid.uuid4().hex[:16],
            "question": question,
            "answer": answer,
            "sources": sources,
            "entities": entities,
            "rewritten_queries": rewritten_queries,
            "model": model,
            "trace_id": trace_id,
            "use_graph": use_graph,
            "top_k": top_k,
            "created_at": _now(),
        }
        async with self._lock:
            conn = await self._get_conn()
            try:
                await conn.execute(
                    """INSERT INTO qa_history (
                        id, question, answer, sources_json, entities_json,
                        rewritten_queries_json, model, trace_id, use_graph, top_k, created_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        record["id"],
                        question,
                        answer,
                        json.dumps(sources, ensure_ascii=False),
                        json.dumps(entities, ensure_ascii=False),
                        json.dumps(rewritten_queries, ensure_ascii=False),
                        model,
                        trace_id,
                        1 if use_graph else 0,
                        top_k,
                        record["created_at"],
                    ),
                )
                await conn.commit()
            finally:
                await conn.close()
        return record

    async def list_records(self, limit: int = 50) -> list[dict]:
        conn = await self._get_conn()
        try:
            cursor = await conn.execute(
                "SELECT * FROM qa_history ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            )
            rows = await cursor.fetchall()
            return [self._row_to_record(row) for row in rows]
        finally:
            await conn.close()

    async def get_record(self, record_id: str) -> dict | None:
        conn = await self._get_conn()
        try:
            cursor = await conn.execute("SELECT * FROM qa_history WHERE id=?", (record_id,))
            row = await cursor.fetchone()
            return self._row_to_record(row) if row else None
        finally:
            await conn.close()

    async def delete_record(self, record_id: str) -> bool:
        async with self._lock:
            conn = await self._get_conn()
            try:
                cursor = await conn.execute("DELETE FROM qa_history WHERE id=?", (record_id,))
                await conn.commit()
                return cursor.rowcount > 0
            finally:
                await conn.close()

    def build_markdown_report(self, record: dict) -> str:
        lines = [
            "# 问答证据报告",
            "",
            f"- 生成时间：{record.get('created_at', '')}",
            f"- Trace：{record.get('trace_id') or '无'}",
            f"- 模型：{record.get('model') or '无'}",
            f"- 图谱增强：{'开启' if record.get('use_graph') else '关闭'}",
            f"- TopK：{record.get('top_k', 0)}",
            "",
            "## 问题",
            "",
            record.get("question", ""),
            "",
            "## 回答",
            "",
            record.get("answer", ""),
            "",
            "## 改写问题",
            "",
        ]
        rewritten = record.get("rewritten_queries") or []
        lines.extend([f"- {item}" for item in rewritten] or ["- 无"])
        lines.extend(["", "## 引用证据", ""])
        sources = record.get("sources") or []
        if not sources:
            lines.append("- 无")
        for source in sources:
            citation_id = source.get("citation_id") or "-"
            title = source.get("filename") or source.get("doc_id") or "未知来源"
            lines.extend([
                f"### [{citation_id}] {title}",
                "",
                f"- 文档 ID：{source.get('doc_id') or '无'}",
                f"- Chunk：{source.get('chunk_index', 0)}",
                f"- 页码：{source.get('page_num') or '无'}",
                f"- 来源类型：{source.get('source_type') or 'vector'}",
                f"- 分数：{source.get('score', 0)}",
                "",
                source.get("chunk_text") or "",
                "",
            ])
        return "\n".join(lines).strip() + "\n"

    def _row_to_record(self, row) -> dict:
        cols = [
            "id",
            "question",
            "answer",
            "sources_json",
            "entities_json",
            "rewritten_queries_json",
            "model",
            "trace_id",
            "use_graph",
            "top_k",
            "created_at",
        ]
        data = dict(zip(cols, row))
        return {
            "id": data["id"],
            "question": data["question"],
            "answer": data["answer"],
            "sources": self._loads(data.get("sources_json"), []),
            "entities": self._loads(data.get("entities_json"), []),
            "rewritten_queries": self._loads(data.get("rewritten_queries_json"), []),
            "model": data.get("model") or "",
            "trace_id": data.get("trace_id") or "",
            "use_graph": bool(data.get("use_graph")),
            "top_k": data.get("top_k") or 0,
            "created_at": data.get("created_at") or "",
        }

    def _loads(self, value: str | None, default):
        try:
            return json.loads(value or "")
        except (json.JSONDecodeError, TypeError):
            return default
