"""Two-level text chunking: structural split → sliding window for overlong segments."""

import re
import uuid
from app.models.document import Chunk

# Patterns for structural splitting
HEADING_PATTERNS = [
    re.compile(r"^\s*第[零一二三四五六七八九十百千]+[章节条款]\s+", re.MULTILINE),
    re.compile(r"^[#]{1,4}\s+", re.MULTILINE),
    re.compile(r"^\s*[（(][一二三四五六七八九十]+[）)]\s+", re.MULTILINE),
    re.compile(r"^\s*[一二三四五六七八九十]+[\.、．]\s*", re.MULTILINE),
]

PAGE_MARKER_RE = re.compile(r"\[页码[:\s]*\d+\]")
HEADING_DETECT_RE = re.compile(
    r"^\s*(?:第[零一二三四五六七八九十百千]+[章节条款]|[一二三四五六七八九十]+[\.、．])\s"
)


def _estimate_tokens(text: str) -> int:
    """Rough token count: Chinese chars = 1 token, Latin words = ~1.3 tokens/word."""
    chinese = len(re.findall(r"[一-鿿]", text))
    latin_words = len(re.findall(r"[a-zA-Z0-9]+", text))
    return chinese + max(1, int(latin_words * 1.3))


def _extract_section_title(text: str) -> str:
    """Try to extract a section title from the first line of a block."""
    first_line = text.split("\n", 1)[0].strip()
    if len(first_line) <= 80 and HEADING_DETECT_RE.search(first_line):
        return first_line
    return ""


class ChunkerService:
    """Two-level chunker: structure-aware split → sliding window."""

    async def chunk(
        self,
        text: str,
        chunk_size: int = 1000,
        overlap: int = 150,
        strategy: str = "structural",
        doc_id: str = "",
        paragraphs: list[dict] | None = None,
    ) -> list[Chunk]:
        if strategy == "sliding_window":
            return self._sliding_window(text, chunk_size, overlap, doc_id, "")
        elif strategy == "sentence":
            return self._sentence_chunk(text, chunk_size, overlap, doc_id)
        elif paragraphs:
            return self._structural_chunk_from_paragraphs(
                paragraphs, chunk_size, overlap, doc_id
            )
        else:
            return self._structural_chunk(text, chunk_size, overlap, doc_id)

    # ── Level 1: Structural splitting ────────────────────────────

    def _structural_chunk(
        self, text: str, chunk_size: int, overlap: int, doc_id: str
    ) -> list[Chunk]:
        # Split by page markers first
        page_blocks = self._split_by_page(text)

        all_segments: list[dict] = []
        for page_num, page_text in page_blocks:
            # Split each page by structural boundaries
            segments = self._split_structural(page_text, page_num)
            all_segments.extend(segments)

        # Level 2: sliding window for overlong segments
        chunks: list[Chunk] = []
        idx = 0
        for seg in all_segments:
            if len(seg["text"]) > chunk_size:
                sub_chunks = self._sliding_window(
                    seg["text"], chunk_size, overlap, doc_id,
                    seg.get("section_title", ""),
                )
                for sc in sub_chunks:
                    sc.chunk_index = idx
                    sc.page_num = sc.page_num or seg.get("page_num")
                    sc.section_title = sc.section_title or seg.get("section_title", "")
                    sc.doc_id = doc_id
                    chunks.append(sc)
                    idx += 1
            else:
                chunks.append(Chunk(
                    id=uuid.uuid4().hex[:16],
                    text=seg["text"],
                    doc_id=doc_id,
                    chunk_index=idx,
                    start_char=seg["start_char"],
                    end_char=seg["end_char"],
                    page_num=seg.get("page_num"),
                    section_title=seg.get("section_title", ""),
                    token_count=_estimate_tokens(seg["text"]),
                    metadata={"strategy": "structural"},
                ))
                idx += 1

        return chunks

    # ── Paragraph-structure-aware chunking (for docx) ─────────────

    def _structural_chunk_from_paragraphs(
        self,
        paragraphs: list[dict],
        chunk_size: int,
        overlap: int,
        doc_id: str,
    ) -> list[Chunk]:
        """Use paragraph-level heading detection for accurate splitting + context injection."""
        heading_stack: list[str] = []   # breadcrumb titles
        current_body: list[str] = []     # body paragraphs under current heading
        sections: list[dict] = []        # [{heading_path, text}]

        for para in paragraphs:
            text = para["text"]
            level = para.get("level")

            if level is not None:
                if current_body:
                    sections.append({
                        "heading_path": " > ".join(heading_stack) if heading_stack else "",
                        "text": "\n".join(current_body),
                    })
                    current_body = []
                # Pop headings at or deeper than this level
                while heading_stack and len(heading_stack) >= level:
                    heading_stack.pop()
                heading_stack.append(text)
            else:
                if text.strip():
                    current_body.append(text)

        if current_body:
            sections.append({
                "heading_path": " > ".join(heading_stack) if heading_stack else "",
                "text": "\n".join(current_body),
            })

        chunks: list[Chunk] = []
        idx = 0
        pos = 0

        for section in sections:
            body = section["text"]
            heading = section["heading_path"]
            prefix = f"[{heading}]\n" if heading else ""
            full_text = prefix + body

            if len(full_text) > chunk_size and len(body) > overlap:
                sub = self._sliding_window_with_context(
                    body, prefix, chunk_size, overlap, doc_id, heading
                )
                for sc in sub:
                    sc.chunk_index = idx
                    sc.doc_id = doc_id
                    chunks.append(sc)
                    idx += 1
            else:
                chunks.append(Chunk(
                    id=uuid.uuid4().hex[:16],
                    text=full_text,
                    doc_id=doc_id,
                    chunk_index=idx,
                    start_char=pos,
                    end_char=pos + len(full_text),
                    section_title=heading,
                    token_count=_estimate_tokens(full_text),
                    metadata={"strategy": "structural"},
                ))
                idx += 1
            pos += len(full_text)

        return chunks

    def _sliding_window_with_context(
        self,
        text: str,
        prefix: str,
        chunk_size: int,
        overlap: int,
        doc_id: str,
        section_title: str,
    ) -> list[Chunk]:
        """Sliding window that prepends heading context to every chunk."""
        effective_size = chunk_size - len(prefix)
        if effective_size <= 100:
            effective_size = max(100, chunk_size // 2)
        step = effective_size - overlap
        if step <= 0:
            step = max(1, effective_size // 2)

        chunks: list[Chunk] = []
        pos = 0
        while pos < len(text):
            end = min(pos + effective_size, len(text))
            chunk_text = prefix + text[pos:end]
            chunks.append(Chunk(
                id=uuid.uuid4().hex[:16],
                text=chunk_text,
                doc_id=doc_id,
                chunk_index=0,
                start_char=pos,
                end_char=end,
                section_title=section_title,
                token_count=_estimate_tokens(chunk_text),
                metadata={"strategy": "sliding_window"},
            ))
            pos += step
        return chunks

    # ── Page splitting ───────────────────────────────────────────

    def _split_by_page(self, text: str) -> list[tuple[int | None, str]]:
        """Split text by [页码:N] markers. Returns [(page_num, text), ...]."""
        parts = PAGE_MARKER_RE.split(text)
        markers = PAGE_MARKER_RE.findall(text)

        if not markers:
            return [(None, text)]

        blocks: list[tuple[int | None, str]] = []
        # Text before first page marker
        if parts[0].strip():
            blocks.append((None, parts[0]))

        for i, marker_text in enumerate(markers):
            m = re.search(r"\d+", marker_text)
            page_num = int(m.group()) if m else None
            block_text = parts[i + 1] if i + 1 < len(parts) else ""
            if block_text.strip():
                blocks.append((page_num, block_text))

        return blocks

    # ── Structural boundary detection ────────────────────────────

    def _split_structural(self, text: str, page_num: int | None) -> list[dict]:
        """Split a page's text by: paragraphs → headings → clauses."""
        # First try heading-based splits
        boundaries = self._find_heading_boundaries(text)
        if boundaries:
            return self._make_segments(text, boundaries, page_num)

        # Fallback: paragraph-based splits — try double newlines first, then single
        paras = re.split(r"\n{2,}", text)
        if len(paras) <= 1:
            paras = re.split(r"\n", text)
        segments: list[dict] = []
        pos = 0
        for para in paras:
            para = para.strip()
            if not para:
                pos = text.find(para, pos) if para else pos
                continue
            start = text.find(para, pos)
            end = start + len(para)
            segments.append({
                "text": para,
                "start_char": start,
                "end_char": end,
                "page_num": page_num,
                "section_title": _extract_section_title(para),
            })
            pos = end
        return segments

    def _find_heading_boundaries(self, text: str) -> list[int]:
        """Find character positions where headings start."""
        boundaries: set[int] = set()
        for pat in HEADING_PATTERNS:
            for m in pat.finditer(text):
                boundaries.add(m.start())
        return sorted(boundaries)

    def _make_segments(self, text: str, boundaries: list[int], page_num: int | None) -> list[dict]:
        """Slice text at heading boundaries into segments."""
        segments: list[dict] = []
        for i, pos in enumerate(boundaries):
            end = boundaries[i + 1] if i + 1 < len(boundaries) else len(text)
            seg_text = text[pos:end].strip()
            if seg_text:
                segments.append({
                    "text": seg_text,
                    "start_char": pos,
                    "end_char": end,
                    "page_num": page_num,
                    "section_title": _extract_section_title(seg_text),
                })
        # Include text before first heading
        if boundaries and boundaries[0] > 0:
            pre_text = text[:boundaries[0]].strip()
            if pre_text:
                segments.insert(0, {
                    "text": pre_text,
                    "start_char": 0,
                    "end_char": boundaries[0],
                    "page_num": page_num,
                    "section_title": "",
                })
        return segments

    # ── Level 2: Sliding window for overlong segments ────────────

    def _sliding_window(
        self, text: str, chunk_size: int, overlap: int, doc_id: str, section_title: str
    ) -> list[Chunk]:
        chunks: list[Chunk] = []
        step = chunk_size - overlap
        if step <= 0:
            step = max(1, chunk_size // 2)
        pos = 0
        while pos < len(text):
            end = min(pos + chunk_size, len(text))
            chunk_text = text[pos:end]
            page_num = None
            m = re.search(r"\[页码[:\s]*(\d+)\]", chunk_text)
            if m:
                page_num = int(m.group(1))
            chunks.append(Chunk(
                id=uuid.uuid4().hex[:16],
                text=chunk_text,
                doc_id=doc_id,
                chunk_index=0,  # caller reassigns
                start_char=pos,
                end_char=end,
                page_num=page_num,
                section_title=section_title,
                token_count=_estimate_tokens(chunk_text),
                metadata={"strategy": "sliding_window"},
            ))
            pos += step
        return chunks

    # ── Fallback: sentence chunk (kept for compatibility) ────────

    def _sentence_chunk(self, text: str, chunk_size: int, overlap: int, doc_id: str) -> list[Chunk]:
        sentences = re.split(r"(?<=[。！？.!?\n])\s*", text)
        chunks: list[Chunk] = []
        current = ""
        idx = 0
        start = 0
        safe_overlap = max(1, overlap)
        for sent in sentences:
            if len(current) + len(sent) > chunk_size and current:
                chunks.append(Chunk(
                    id=uuid.uuid4().hex[:16],
                    text=current.strip(),
                    doc_id=doc_id,
                    chunk_index=idx,
                    start_char=start,
                    end_char=start + len(current),
                    section_title="",
                    token_count=_estimate_tokens(current),
                    metadata={"strategy": "sentence"},
                ))
                old_len = len(current)
                overlap_text = current[-safe_overlap:] if old_len > safe_overlap else current
                current = overlap_text + sent
                start = start + old_len - len(overlap_text)
                idx += 1
            else:
                current += sent
        if current.strip():
            chunks.append(Chunk(
                id=uuid.uuid4().hex[:16],
                text=current.strip(),
                doc_id=doc_id,
                chunk_index=idx,
                start_char=start,
                end_char=start + len(current),
                section_title="",
                token_count=_estimate_tokens(current),
                metadata={"strategy": "sentence"},
            ))
        return chunks
