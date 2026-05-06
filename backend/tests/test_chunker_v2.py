"""Unit tests for T5: two-level structural chunking."""

import pytest
import pytest_asyncio
from app.services.chunker_service import ChunkerService, _estimate_tokens, _extract_section_title


@pytest_asyncio.fixture
async def svc():
    return ChunkerService()


# ── Token estimation ────────────────────────────────────────────

def test_token_estimate_chinese():
    assert _estimate_tokens("这是一段中文测试文本") >= 8


def test_token_estimate_mixed():
    # Chinese chars + Latin words
    count = _estimate_tokens("根据GB/T 12345-2024标准，爆炸极限为5%")
    assert count > 10


# ── Section title detection ─────────────────────────────────────

def test_section_title_detect():
    title = _extract_section_title("第一章 总则\n第一条 为了...")
    assert "第一章" in title

def test_section_title_not_detect():
    title = _extract_section_title("根据《消防法》第十五条规定，任何单位和个人...")
    assert title == ""


# ── Structural chunking ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_structural_short_text(svc):
    """Short text → single chunk, no windowing needed."""
    text = "2024年7月，李某在仓库违规存储汽油，造成重大火灾事故。"
    chunks = await svc.chunk(text, chunk_size=1000, overlap=150, strategy="structural")
    assert len(chunks) == 1
    assert "李某" in chunks[0].text
    assert chunks[0].chunk_index == 0
    assert chunks[0].token_count > 0


@pytest.mark.asyncio
async def test_structural_heading_split(svc):
    text = """第一章 总则

第一条 为了加强消防安全管理，预防火灾和减少火灾危害，制定本法。

第二条 本法适用于中华人民共和国境内的单位和个人。

第二章 火灾预防

第三条 各级人民政府应当将消防工作纳入国民经济和社会发展计划。"""
    chunks = await svc.chunk(text, chunk_size=500, overlap=100, strategy="structural")
    # Should split at 第一章 and 第二章 boundaries
    assert len(chunks) >= 2
    assert any("总则" in c.section_title for c in chunks)
    assert any("火灾预防" in c.section_title for c in chunks)


@pytest.mark.asyncio
async def test_structural_page_marker_split(svc):
    text = """[页码:1]
第一章 基本规定

第一条 为规范涉火涉爆案件办理，制定本规范。

[页码:2]
第二条 执法人员应当具备相应资质。

第三条 案件调查应当遵循法定程序。"""
    chunks = await svc.chunk(text, chunk_size=500, overlap=100, strategy="structural")
    # Should split by page markers
    page1_chunks = [c for c in chunks if c.page_num == 1]
    page2_chunks = [c for c in chunks if c.page_num == 2]
    assert len(page1_chunks) >= 1
    assert len(page2_chunks) >= 1


@pytest.mark.asyncio
async def test_structural_overlong_sliding(svc):
    """A very long paragraph → sliding window sub-chunks."""
    text = "爆炸事故调查报告。" + "经调查核实，事故直接原因为违规操作。" * 100
    chunks = await svc.chunk(text, chunk_size=200, overlap=50, strategy="structural")
    assert len(chunks) > 1
    # All chunks should have the same doc_id (empty in test)
    for c in chunks:
        assert c.token_count > 0


@pytest.mark.asyncio
async def test_sliding_window_strategy_still_works(svc):
    text = "ABCDEFGHIJKLMNOPQRSTUVWXYZ" * 20
    chunks = await svc.chunk(text, chunk_size=100, overlap=20, strategy="sliding_window")
    assert len(chunks) > 1
    for c in chunks:
        assert len(c.text) <= 100
        assert c.metadata["strategy"] == "sliding_window"


@pytest.mark.asyncio
async def test_empty_text(svc):
    chunks = await svc.chunk("", chunk_size=1000, overlap=150, strategy="structural")
    assert len(chunks) == 0


@pytest.mark.asyncio
async def test_chunk_fields(svc):
    text = "测试文档内容。包含section_title的检测。"
    chunks = await svc.chunk(text, chunk_size=1000, overlap=150, strategy="structural", doc_id="doc_x")
    assert len(chunks) == 1
    c = chunks[0]
    assert c.doc_id == "doc_x"
    assert c.chunk_index == 0
    assert c.start_char == 0
    assert c.end_char > 0
    assert c.token_count > 0
    assert "structural" in c.metadata.get("strategy", "")
    assert isinstance(c.id, str) and len(c.id) > 0
