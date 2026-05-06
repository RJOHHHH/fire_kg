import os

import pytest
import pytest_asyncio

from app.core.transcript_store import TranscriptStore
from app.services.transcript_service import TranscriptService


@pytest_asyncio.fixture
async def service(tmp_path):
    store = TranscriptStore(os.path.join(tmp_path, "test.db"))
    await store.init()
    return TranscriptService(store)


@pytest.mark.asyncio
async def test_create_transcript_extracts_statements(service):
    record = await service.create_transcript(
        title="张某第一次询问笔录",
        person_name="张某",
        role="仓库管理员",
        transcript_time="2026-05-01",
        case_id="case-1",
        text="我大概19点30分从仓库东门离开。爆炸前我没有动过液化气瓶阀门。",
    )

    statements = await service.get_statements(record["id"])

    assert record["statement_count"] >= 2
    assert any(item["action"] == "离开" for item in statements)
    assert any(item["polarity"] == "negated" for item in statements)


@pytest.mark.asyncio
async def test_compare_detects_time_conflict(service):
    first = await service.create_transcript(
        title="张某询问笔录",
        person_name="张某",
        role="仓库管理员",
        transcript_time="2026-05-01",
        case_id="case-1",
        text="我19点30分从仓库东门离开。",
    )
    second = await service.create_transcript(
        title="李某询问笔录",
        person_name="李某",
        role="目击人",
        transcript_time="2026-05-01",
        case_id="case-1",
        text="我19点45分看到张某从仓库东门离开。",
    )

    result = await service.compare([first["id"], second["id"]])

    assert result["conflict_count"] >= 1
    assert any(item["conflict_type"] == "时间线冲突" for item in result["conflicts"])


@pytest.mark.asyncio
async def test_compare_detects_denial_conflict(service):
    first = await service.create_transcript(
        title="张某第一次询问笔录",
        person_name="张某",
        role="仓库管理员",
        transcript_time="2026-05-01",
        case_id="case-1",
        text="我没有动过液化气瓶。",
    )
    second = await service.create_transcript(
        title="李某询问笔录",
        person_name="李某",
        role="目击人",
        transcript_time="2026-05-01",
        case_id="case-1",
        text="我看到张某动过液化气瓶。",
    )

    result = await service.compare([first["id"], second["id"]])

    assert result["conflict_count"] >= 1
    assert any(item["conflict_type"] == "行为/状态否认冲突" for item in result["conflicts"])
    assert result["report_markdown"].startswith("# 笔录对比报告")
