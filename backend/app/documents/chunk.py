"""Chunking (spec §6).

- Walk elements in reading order, tracking the heading path.
- Text and lists: accumulate paragraphs under the same heading until ~CHUNK_TARGET tokens (max CHUNK_MAX);
  never split mid-paragraph unless one paragraph alone exceeds the max (then split on sentences).
  Overlap: the last sentence of a chunk is carried into the next chunk of the same section.
- Tables: one chunk per table as Markdown with heading path and caption; tables over the max are split
  by rows, repeating the header row in every part. Docling cells are kept for pricing templates.
- Slides (case studies): one chunk per slide/page, merging consecutive short slides up to the target.
- Tokens ≈ len(text) / 4. Every chunk keeps page_start / page_end.
"""

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from app.documents.parse import Element, ParsedDocument, section_number
from app.settings import get_settings

_SENT = re.compile(r"(?<=[.!?;:])\s+(?=[A-Z0-9(\"'“])")
_TOC_LINE = re.compile(r"(\.{4,}|…{2,}|_{4,})\s*\d*\s*$")


def tokens(text: str) -> int:
    return max(1, len(text) // 4)


@dataclass
class ChunkDraft:
    ordinal: int
    text: str
    heading_path: list[str]
    page_start: int
    page_end: int
    element_type: Literal["text", "table", "list", "slide", "card"]
    table_cells: Any | None = None
    token_count: int = 0
    content_hash: str = ""

    def finalize(self) -> "ChunkDraft":
        self.token_count = tokens(self.text)
        h = hashlib.sha256()
        h.update(" > ".join(self.heading_path).encode())
        h.update(b"\x00")
        h.update(self.text.encode())
        self.content_hash = h.hexdigest()
        return self


@dataclass
class _Acc:
    parts: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)
    kinds: set[str] = field(default_factory=set)

    def size(self) -> int:
        return sum(tokens(p) for p in self.parts)


def split_sentences(text: str) -> list[str]:
    return [s for s in _SENT.split(text) if s.strip()]


def _split_long(text: str, max_tokens: int) -> list[str]:
    out, cur = [], ""
    for s in split_sentences(text) or [text]:
        if cur and tokens(cur + " " + s) > max_tokens:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
        while tokens(cur) > max_tokens:   # a single huge "sentence": hard cut
            cut = max_tokens * 4
            out.append(cur[:cut])
            cur = cur[cut:]
    if cur:
        out.append(cur)
    return out


def _split_table(md: str, max_tokens: int) -> list[str]:
    """Split by rows, repeating the header row in every part. A single row that is itself over the
    limit (cells holding whole paragraphs) is split by sentences, each part keeping the header."""
    lines = md.strip().splitlines()
    if tokens(md) <= max_tokens:
        return [md]
    header, rows = (lines[:2], lines[2:]) if len(lines) > 2 else (lines[:1], lines[1:])
    budget = max(50, max_tokens - tokens("\n".join(header)))
    parts, cur = [], []
    for row in rows:
        if tokens(row) > budget:
            if cur:
                parts.append("\n".join(header + cur))
                cur = []
            parts += ["\n".join(header + [piece]) for piece in _split_long(row, budget)]
            continue
        if cur and tokens("\n".join(header + cur + [row])) > max_tokens:
            parts.append("\n".join(header + cur))
            cur = []
        cur.append(row)
    if cur:
        parts.append("\n".join(header + cur))
    return parts or [md]


Path = list[tuple[tuple[str, ...] | None, str]]
_ENUM = re.compile(r"^\s*\(?(?:[ivxlc]{1,5}|[a-z])[.)]\s+\S")   # "ii. CCTV Signage", "a) Poles": list items, not parts


def next_heading_path(path: Path, text: str) -> Path:
    """Heading hierarchy from section numbers, which RFPs use consistently while Docling's levels are flat.

    - '3.2' nests under its numbered parent '3'; '3.3' replaces its sibling '3.2'.
    - Numbering that restarts ('2.1' after '19.') — e.g. Part B, or an annexure with its own numbering —
      keeps the plain heading that introduced the restart ("Scope of Work > 2.1 …") instead of nesting
      under the unrelated '19.'. A new top-level number starts a fresh path.
    - Plain (unnumbered) headings sit under the current numbered section and replace each other.
    """
    num = section_number(text)
    last_num = max((i for i, (n, _) in enumerate(path) if n is not None), default=-1)
    if num is None:
        return path[: last_num + 1] + [(None, text)]
    for i in range(len(path) - 1, -1, -1):          # deepest numbered parent: proper prefix
        n = path[i][0]
        if n is not None and len(n) < len(num) and num[: len(n)] == n:
            return path[: i + 1] + [(num, text)]
    for i in range(len(path) - 1, -1, -1):          # sibling: same depth, same parent prefix
        n = path[i][0]
        if n is not None and len(n) == len(num) and n[:-1] == num[:-1]:
            return path[:i] + [(num, text)]
    # No numbered relative: a new top-level section ('1.', '16.') starts a fresh path (front-matter titles
    # like "Issued By" don't prefix the document); a restart ('2.1' after '19.') keeps only the plain
    # heading(s) that introduced it, e.g. "Scope of Work > 2.1 …" or "Annexure F … > F.1 …".
    trailing = [e for e in path[last_num + 1:] if e[0] is None and not _ENUM.match(e[1])] if len(num) > 1 else []
    return trailing + [(num, text)]


def chunk_document(parsed: ParsedDocument, mode: Literal["document", "slides"] = "document") -> list[ChunkDraft]:
    if mode == "slides":
        return _chunk_slides(parsed)
    s = get_settings()
    target, max_t = s.chunk_target_tokens, s.chunk_max_tokens
    out: list[ChunkDraft] = []
    path: list[tuple[tuple[str, ...] | None, str]] = []   # (section number or None, heading text)
    acc = _Acc()
    acc_path: list[str] = []

    def emit(text: str, pages: list[int], etype: str, hp: list[str], cells: Any = None) -> None:
        pages = [p for p in pages if p] or [0]
        out.append(ChunkDraft(len(out), text.strip(), hp, min(pages), max(pages), etype, cells).finalize())  # type: ignore[arg-type]

    def flush(carry: bool) -> None:
        nonlocal acc
        if not acc.parts or acc.kinds == {"overlap"}:   # nothing new since the carried sentence
            acc = _Acc()
            return
        etype = "list" if acc.kinds == {"list"} else "text"
        emit("\n".join(acc.parts), acc.pages, etype, acc_path)
        last = split_sentences(acc.parts[-1])
        acc = _Acc()
        if carry and last and tokens(last[-1]) < target // 4:
            acc.parts.append(last[-1])          # overlap: last sentence carries into the next chunk
            acc.pages.append(out[-1].page_end)
            acc.kinds.add("overlap")

    for el in parsed.elements:
        if el.kind == "heading" and "___" in el.text:
            el = Element("text", el.text, el.page_start, el.page_end)   # form fill-in line, not a section
        if el.kind == "heading":
            flush(carry=False)
            path = next_heading_path(path, el.text[:200])
            acc_path = [h for _, h in path]
            continue
        current = [h for _, h in path]
        if current != acc_path:
            flush(carry=False)
            acc_path = current
        if el.kind == "table":
            flush(carry=False)
            prefix = (" > ".join(current) + "\n") if current else ""
            caption = f"Table: {el.caption}\n" if el.caption else ""
            for part in _split_table(el.text, max_t - tokens(prefix + caption)):
                emit(prefix + caption + part, [el.page_start, el.page_end], "table", current, el.table_cells)
            continue
        text = el.text.strip()
        if _TOC_LINE.search(text) or text.lower() in ("table of contents", "contents"):
            continue   # table-of-contents lines would pollute search
        if tokens(text) > max_t:
            flush(carry=False)
            for piece in _split_long(text, target):
                acc.parts, acc.pages, acc.kinds = [piece], [el.page_start, el.page_end], {el.kind}
                flush(carry=False)
            continue
        if acc.parts and acc.size() + tokens(text) > max_t:
            flush(carry=True)
        acc.parts.append(text)
        acc.pages += [el.page_start, el.page_end]
        acc.kinds.add(el.kind)
        if acc.size() >= target:
            flush(carry=True)
    flush(carry=False)
    return _renumber([c for c in out if c.text])


def _renumber(chunks: list[ChunkDraft]) -> list[ChunkDraft]:
    for i, c in enumerate(chunks):
        c.ordinal = i
    return chunks


def _chunk_slides(parsed: ParsedDocument) -> list[ChunkDraft]:
    target = get_settings().chunk_target_tokens
    by_page: dict[int, list[Element]] = {}
    for el in parsed.elements:
        by_page.setdefault(el.page_start or 0, []).append(el)
    pages = sorted(by_page) or []
    if not pages:   # no structure: fall back to raw page text
        by_page = {i + 1: [Element("text", t, i + 1, i + 1)] for i, t in enumerate(parsed.pages) if t.strip()}
        pages = sorted(by_page)
    out: list[ChunkDraft] = []
    cur_text, cur_pages, cur_title = "", [], ""
    for p in pages:
        els = by_page[p]
        title = next((e.text for e in els if e.kind == "heading"), "")
        body = "\n".join(e.text for e in els)
        if cur_text and tokens(cur_text + "\n\n" + body) > target:
            out.append(ChunkDraft(len(out), cur_text, [cur_title] if cur_title else [], min(cur_pages), max(cur_pages), "slide").finalize())
            cur_text, cur_pages, cur_title = "", [], ""
        cur_text = f"{cur_text}\n\n{body}".strip()
        cur_pages.append(p)
        cur_title = cur_title or title
    if cur_text:
        out.append(ChunkDraft(len(out), cur_text, [cur_title] if cur_title else [], min(cur_pages), max(cur_pages), "slide").finalize())
    return out
