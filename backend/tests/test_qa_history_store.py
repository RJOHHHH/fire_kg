import os

import pytest
import pytest_asyncio

from app.core.qa_history_store import QAHistoryStore


@pytest_asyncio.fixture
async def store(tmp_path):
    db = QAHistoryStore(os.path.join(tmp_path, "test.db"))
    await db.init()
    yield db


@pytest.mark.asyncio
async def test_save_and_list_qa_history(store):
    record = await store.save_record(
        question="液化石油气爆炸的引火源有哪些？",
        answer="常见引火源包括明火、电火花。",
        sources=[{
            "citation_id": 1,
            "doc_id": "doc-1",
            "filename": "调查报告.pdf",
            "chunk_text": "现场发现电火花痕迹。",
            "chunk_index": 3,
            "score": 0.91,
        }],
        entities=["液化石油气"],
        rewritten_queries=["LPG 爆炸 引火源"],
        model="test-model",
        trace_id="trace-1",
        use_graph=True,
        top_k=5,
    )

    items = await store.list_records()

    assert len(items) == 1
    assert items[0]["id"] == record["id"]
    assert items[0]["sources"][0]["filename"] == "调查报告.pdf"
    assert items[0]["rewritten_queries"] == ["LPG 爆炸 引火源"]


@pytest.mark.asyncio
async def test_export_markdown_report_contains_answer_and_sources(store):
    record = await store.save_record(
        question="起火原因是什么？",
        answer="### 结论\n- 可能为电气故障[1]。",
        sources=[{
            "citation_id": 1,
            "doc_id": "doc-1",
            "filename": "火灾调查报告.pdf",
            "chunk_text": "配电箱附近有短路熔痕。",
            "chunk_index": 2,
            "page_num": 4,
            "source_type": "vector",
            "score": 0.88,
        }],
        entities=[],
        rewritten_queries=[],
    )
    loaded = await store.get_record(record["id"])

    markdown = store.build_markdown_report(loaded)

    assert "# 问答证据报告" in markdown
    assert "起火原因是什么？" in markdown
    assert "可能为电气故障" in markdown
    assert "火灾调查报告.pdf" in markdown
    assert "配电箱附近有短路熔痕" in markdown


@pytest.mark.asyncio
async def test_delete_qa_history(store):
    record = await store.save_record(
        question="问题",
        answer="答案",
        sources=[],
        entities=[],
        rewritten_queries=[],
    )

    assert await store.delete_record(record["id"]) is True
    assert await store.get_record(record["id"]) is None
    assert await store.delete_record(record["id"]) is False
