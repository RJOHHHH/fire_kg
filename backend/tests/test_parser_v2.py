"""Unit tests for T4: TXT encoding detection + PDF scan detection."""

import os
import tempfile
import pytest
import pytest_asyncio

from app.services.parser_service import ParserService, SCAN_THRESHOLD_CHARS


@pytest_asyncio.fixture
async def svc():
    return ParserService()


# ── TXT encoding tests ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_txt_utf8(svc):
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write("这是一段测试文本。包含涉火涉爆案件信息。")
        path = f.name
    try:
        result = await svc.parse(path, "txt")
        assert "测试文本" in result.text
        assert "涉火涉爆" in result.text
        assert result.metadata["encoding_used"] == "utf-8"
        assert result.metadata["has_encoding_errors"] is False
    finally:
        os.unlink(path)


@pytest.mark.asyncio
async def test_txt_gbk(svc):
    content = "这是一段GBK编码的中文文本。"
    with tempfile.NamedTemporaryFile(mode="wb", suffix=".txt", delete=False) as f:
        f.write(content.encode("gbk"))
        path = f.name
    try:
        result = await svc.parse(path, "txt")
        assert "GBK编码" in result.text
        assert result.metadata["encoding_used"] in ("gbk", "gb18030")
        assert result.metadata["has_encoding_errors"] is False
    finally:
        os.unlink(path)


@pytest.mark.asyncio
async def test_txt_gb18030(svc):
    content = "GB18030编码文本测试。"
    with tempfile.NamedTemporaryFile(mode="wb", suffix=".txt", delete=False) as f:
        f.write(content.encode("gb18030"))
        path = f.name
    try:
        result = await svc.parse(path, "txt")
        assert "GB18030" in result.text
        assert result.metadata["encoding_used"] == "gb18030"
    finally:
        os.unlink(path)


@pytest.mark.asyncio
async def test_txt_utf8_bom(svc):
    content = "BOM开头的UTF-8文件。"
    with tempfile.NamedTemporaryFile(mode="wb", suffix=".txt", delete=False) as f:
        f.write(b"\xef\xbb\xbf" + content.encode("utf-8"))
        path = f.name
    try:
        result = await svc.parse(path, "txt")
        assert "BOM" in result.text
        # Python utf-8 handles BOM natively; utf-8-sig also works
        assert result.metadata["encoding_used"] in ("utf-8", "utf-8-sig")
    finally:
        os.unlink(path)


@pytest.mark.asyncio
async def test_txt_fallback_replace(svc):
    # Binary data that cannot be cleanly decoded
    binary = b"\xff\xfe\x00\x01\x02\x03\x04\x05" + "hello".encode("utf-8")
    with tempfile.NamedTemporaryFile(mode="wb", suffix=".txt", delete=False) as f:
        f.write(binary)
        path = f.name
    try:
        result = await svc.parse(path, "txt")
        assert "hello" in result.text
        assert result.metadata["encoding_used"] == "utf-8"
        assert result.metadata["has_encoding_errors"] is True
    finally:
        os.unlink(path)


# ── PDF scan detection ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_pdf_normal(svc):
    import fitz
    path = os.path.join(tempfile.gettempdir(), f"test_{os.urandom(4).hex()}.pdf")
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text(fitz.Point(50, 50), "这是一份正常PDF文档，包含涉火涉爆事故调查报告。详细记录了事故发生的时间、地点、原因及处理结果。" * 3)
    pdf.save(path)
    pdf.close()
    try:
        result = await svc.parse(path, "pdf")
        assert len(result.text) > 100
        assert "suspected_scanned_pdf" not in result.warnings
        assert result.metadata["suspected_scanned_pages"] == []
    finally:
        os.unlink(path)


@pytest.mark.asyncio
async def test_pdf_scan_empty_pages(svc):
    import fitz
    path = os.path.join(tempfile.gettempdir(), f"test_{os.urandom(4).hex()}.pdf")
    pdf = fitz.open()
    page1 = pdf.new_page()
    page1.insert_text(fitz.Point(50, 50), "short")  # < 30 chars
    pdf.new_page()  # empty
    pdf.new_page()  # empty
    pdf.save(path)
    pdf.close()
    try:
        result = await svc.parse(path, "pdf")
        assert "suspected_scanned_pdf" in result.warnings
    finally:
        os.unlink(path)


@pytest.mark.asyncio
async def test_unsupported_type(svc):
    with pytest.raises(ValueError, match="不支持的文件类型"):
        await svc.parse("test.xyz", "xyz")
