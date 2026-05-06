"""Multi-format document parser with encoding detection and scan detection."""

import logging
import re
from dataclasses import dataclass, field

from app.utils.text_utils import clean_text

logger = logging.getLogger(__name__)

SCAN_THRESHOLD_CHARS = 30  # pages with fewer than this many chars are suspected scans


@dataclass
class ParseResult:
    text: str
    metadata: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


class ParserService:
    """多格式文档解析: PDF / Word / TXT"""

    async def parse(self, file_path: str, file_type: str) -> ParseResult:
        parsers = {
            "pdf": self._parse_pdf,
            "docx": self._parse_docx,
            "txt": self._parse_txt,
        }
        parser = parsers.get(file_type)
        if not parser:
            raise ValueError(f"不支持的文件类型: {file_type}")
        result = await parser(file_path)
        result.text = clean_text(result.text)
        return result

    # ── PDF ─────────────────────────────────────────────────────

    async def _parse_pdf(self, file_path: str) -> ParseResult:
        import fitz
        doc = fitz.open(file_path)
        parts: list[str] = []
        suspected_pages: list[int] = []
        total_chars = 0
        page_num = 0

        for page_num, page in enumerate(doc, 1):
            text = page.get_text()
            char_count = len(text.strip())
            total_chars += char_count
            if text.strip():
                parts.append(f"[页码:{page_num}]\n{text}")
            if char_count < SCAN_THRESHOLD_CHARS:
                suspected_pages.append(page_num)

        doc.close()

        warnings: list[str] = []
        if len(suspected_pages) > 0:
            ratio = len(suspected_pages) / max(len(parts) if parts else page_num, 1)
            if ratio > 0.5 or total_chars < 200:
                warnings.append("suspected_scanned_pdf")

        logger.info(
            f"PDF parsed: {len(parts)} pages, {total_chars} chars, "
            f"{len(suspected_pages)} suspected scanned pages"
        )

        return ParseResult(
            text="\n\n".join(parts),
            metadata={
                "total_pages": page_num,
                "total_chars": total_chars,
                "suspected_scanned_pages": suspected_pages,
            },
            warnings=warnings,
        )

    # ── DOCX ────────────────────────────────────────────────────

    @staticmethod
    def _get_docx_heading_level(para) -> int | None:
        """Extract heading level from a python-docx paragraph: style first, then text pattern."""
        try:
            style = para.style
            if style is not None:
                m = re.match(r"(?:Heading|标题)\s*(\d)", style.name or "", re.IGNORECASE)
                if m:
                    return int(m.group(1))
        except Exception:
            pass
        from app.utils.text_utils import detect_heading_level
        return detect_heading_level(para.text)

    async def _parse_docx(self, file_path: str) -> ParseResult:
        from docx import Document
        doc = Document(file_path)
        parts: list[str] = []
        table_count = 0
        paragraphs_meta: list[dict] = []

        for para in doc.paragraphs:
            text = para.text
            if not text.strip():
                continue
            parts.append(text)
            level = self._get_docx_heading_level(para)
            paragraphs_meta.append({"text": text, "level": level})

        for table in doc.tables:
            table_count += 1
            for row in table.rows:
                row_text = " | ".join(
                    cell.text for cell in row.cells if cell.text.strip()
                )
                if row_text.strip():
                    parts.append(row_text)
                    paragraphs_meta.append({"text": row_text, "level": None})

        logger.info(
            f"DOCX parsed: {len(doc.paragraphs)} paragraphs, "
            f"{table_count} tables, "
            f"{sum(1 for p in paragraphs_meta if p['level'])} headings"
        )

        return ParseResult(
            text="\n".join(parts),
            metadata={
                "paragraph_count": len(doc.paragraphs),
                "table_count": table_count,
                "paragraphs": paragraphs_meta,
            },
        )

    # ── TXT ─────────────────────────────────────────────────────

    # Priority-ordered encodings to try (gb18030 before gbk: superset)
    _TXT_ENCODINGS = ["utf-8", "utf-8-sig", "gb18030", "gbk"]

    async def _parse_txt(self, file_path: str) -> ParseResult:
        encoding_used = "unknown"
        has_encoding_errors = False
        text = ""

        for enc in self._TXT_ENCODINGS:
            try:
                with open(file_path, "r", encoding=enc, errors="strict") as f:
                    text = f.read()
                encoding_used = enc
                has_encoding_errors = False
                break
            except (UnicodeDecodeError, UnicodeError):
                continue

        # Fallback: use first encoding with replace
        if not text and encoding_used == "unknown":
            try:
                with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read()
                encoding_used = "utf-8"
                has_encoding_errors = "�" in text
                logger.warning(f"TXT: 使用 utf-8+replace 兜底, has_replacements={has_encoding_errors}")
            except Exception as e:
                logger.error(f"TXT 解析完全失败: {e}")
                raise ValueError(f"无法读取文件: {e}")

        logger.info(f"TXT parsed: encoding={encoding_used}, errors={has_encoding_errors}, len={len(text)}")

        return ParseResult(
            text=text,
            metadata={
                "encoding_used": encoding_used,
                "has_encoding_errors": has_encoding_errors,
            },
        )
