"""Parse a canonical PDF (spec §5.1 parse): page text + structure, OCR disabled (no OCR, CLAUDE.md).

- Page text comes from the PDF text layer (pypdfium2): exact, fast, and what citation verification
  and the viewer's quote highlighting compare against. It also decides text_status.
- Structure (reading order, headings, lists, tables) comes from Docling with OCR off and table
  structure on, run in page batches to bound memory on 300-page RFPs. Page headers/footers
  ("furniture") are dropped so running headers don't pollute every chunk.
"""

import json
import re
import threading
from dataclasses import asdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import pypdfium2 as pdfium

from app.logs import get_logger
from app.settings import get_settings

log = get_logger(__name__)

TextStatus = Literal["ok", "low_text", "no_text"]


class ParseError(Exception):
    """Plain-language parse failure (password-protected, damaged…)."""


@dataclass
class Element:
    kind: Literal["heading", "text", "list", "table"]
    text: str
    page_start: int
    page_end: int
    level: int | None = None              # headings: section depth from numbering ("3.2.1" → 3)
    numbered: bool = False                # headings: True when the level came from section numbering
    caption: str | None = None            # tables
    table_cells: Any | None = None        # tables: Docling cell grid (JSON-able)


@dataclass
class ParsedDocument:
    page_count: int
    pages: list[str]                       # index 0 = page 1
    text_status: TextStatus
    elements: list[Element] = field(default_factory=list)


# ------------------------------------------------------------------ page text


def read_pages(pdf_path: Path) -> list[str]:
    try:
        pdf = pdfium.PdfDocument(str(pdf_path))
    except pdfium.PdfiumError as exc:
        msg = str(exc).lower()
        if "password" in msg:
            raise ParseError("The PDF is password-protected. Upload an unprotected copy.") from exc
        raise ParseError("The file is damaged or isn't a valid PDF.") from exc
    try:
        return [pdf[i].get_textpage().get_text_range() for i in range(len(pdf))]
    finally:
        pdf.close()


def text_status(pages: list[str]) -> TextStatus:
    s = get_settings()
    avg = sum(len(p.strip()) for p in pages) / max(1, len(pages))
    if avg < s.no_text_chars_per_page:
        return "no_text"
    if avg < s.low_text_chars_per_page:
        return "low_text"
    return "ok"


# ------------------------------------------------------------------ Docling structure

_converter = None
_conv_lock = threading.Lock()


def _get_converter():
    global _converter
    with _conv_lock:
        if _converter is None:
            from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption

            s = get_settings()
            opts = PdfPipelineOptions(
                artifacts_path=s.docling_artifacts_path,
                do_ocr=False,                      # no OCR, by design
                do_table_structure=True,
                generate_page_images=False,
                generate_picture_images=False,
                accelerator_options=AcceleratorOptions(num_threads=s.docling_threads, device=AcceleratorDevice.CPU),
            )
            _converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
    return _converter


# "3.2.1 Scope", "F.1 Rate Card", "A.2.3 …", "IV.2 …" (letter/roman prefixes are common in annexures)
_NUMBERED = re.compile(r"^\s*((?:\d+|[A-Z]|[IVX]{1,4})(?:\.\d+)+|\d+)[.)]?\s+\S")


def heading_level(text: str, docling_level: int | None) -> int:
    """Docling often reports every section header at level 1. RFPs number their sections, so
    '3.2.1 Scope' → 3 and 'F.1 Rate Card' → 2; otherwise fall back to Docling's level."""
    m = _NUMBERED.match(text)
    if m:
        return m.group(1).count(".") + 1
    return max(1, int(docling_level or 1))


def is_numbered(text: str) -> bool:
    return _NUMBERED.match(text) is not None


def section_number(text: str) -> tuple[str, ...] | None:
    """'3.2.1 Scope' → ('3', '2', '1'); 'F.1 Rate Card' → ('F', '1'); unnumbered → None."""
    m = _NUMBERED.match(text)
    return tuple(m.group(1).split(".")) if m else None


def looks_like_sentence(text: str) -> bool:
    """Lead-in sentences ("…shall cover the following components:") that Docling labels as headers."""
    t = text.strip()
    return not is_numbered(t) and (len(t.split()) > 12 or t.endswith((":", ";", ",")))


_PAD = re.compile(r" {2,}")
_RULE = re.compile(r"^\|?(\s*:?-{3,}:?\s*\|)+\s*:?-*:?\s*$")


def compact_markdown_table(md: str) -> str:
    """Docling pads cells to the column width; long cells turn into thousands of spaces that inflate
    token counts and embeddings. Collapse padding and shorten separator rules."""
    out = []
    for line in md.strip().splitlines():
        if _RULE.match(line.strip()):
            cols = line.strip().strip("|").count("|") + 1
            out.append("|" + "---|" * cols)
        else:
            out.append(_PAD.sub(" ", line).strip())
    return "\n".join(out)


def _pages_of(item: Any) -> tuple[int, int]:
    nums = [p.page_no for p in (getattr(item, "prov", None) or []) if getattr(p, "page_no", None)]
    return (min(nums), max(nums)) if nums else (0, 0)


def _table_cells(item: Any) -> Any:
    data = getattr(item, "data", None)
    if data is None:
        return None
    try:
        return {"num_rows": data.num_rows, "num_cols": data.num_cols,
                "grid": [[c.text for c in row] for row in data.grid]}
    except Exception:  # cell grid is optional; markdown is the primary form
        return None


def _elements(doc: Any) -> Iterator[Element]:
    from docling_core.types.doc import DocItemLabel

    for item, _level in doc.iterate_items():   # body only: page headers/footers are furniture
        label = getattr(item, "label", None)
        p1, p2 = _pages_of(item)
        if label in (DocItemLabel.PAGE_HEADER, DocItemLabel.PAGE_FOOTER):
            continue
        if label == DocItemLabel.TABLE:
            md = compact_markdown_table(item.export_to_markdown(doc=doc))
            if md.strip():
                cap = item.caption_text(doc) if hasattr(item, "caption_text") else None
                yield Element("table", md, p1, p2, caption=cap or None, table_cells=_table_cells(item))
            continue
        text = (getattr(item, "text", "") or "").strip()
        if not text:
            continue
        if label in (DocItemLabel.SECTION_HEADER, DocItemLabel.TITLE):
            if looks_like_sentence(text):
                yield Element("text", text, p1, p2)
            else:
                yield Element("heading", text, p1, p2, level=heading_level(text, getattr(item, "level", 1)),
                              numbered=is_numbered(text))
        elif label == DocItemLabel.LIST_ITEM:
            marker = getattr(item, "marker", "") or "-"
            yield Element("list", f"{marker} {text}".strip(), p1, p2)
        elif label in (DocItemLabel.CAPTION, DocItemLabel.PICTURE):
            continue   # captions are attached to their tables
        else:
            yield Element("text", text, p1, p2)


def parse_pdf(pdf_path: Path, progress: Callable[[int, int], None] | None = None) -> ParsedDocument:
    pages = read_pages(pdf_path)
    status = text_status(pages)
    parsed = ParsedDocument(page_count=len(pages), pages=pages, text_status=status)
    if status == "no_text" or not pages:
        return parsed   # scanned: flagged, later steps skipped (FR-3)
    batch = get_settings().docling_page_batch
    conv = _get_converter()
    for start in range(1, len(pages) + 1, batch):
        end = min(len(pages), start + batch - 1)
        result = conv.convert(str(pdf_path), page_range=(start, end), raises_on_error=False)
        doc = getattr(result, "document", None)
        if doc is None:
            log.warning("parse.batch_failed", pages=f"{start}-{end}", status=str(getattr(result, "status", "")))
            # Fall back to plain page text for this range so nothing is lost.
            parsed.elements += [Element("text", pages[i - 1], i, i) for i in range(start, end + 1) if pages[i - 1].strip()]
        else:
            parsed.elements += list(_elements(doc))
        if progress:
            progress(end, len(pages))
    return parsed


def save_parsed(parsed: ParsedDocument, path: Path) -> None:
    """Keep the structure so the chunk step can be re-run without re-parsing (NFR-6)."""
    path.write_text(json.dumps({"page_count": parsed.page_count, "text_status": parsed.text_status,
                                "elements": [asdict(e) for e in parsed.elements]}))


def load_parsed(path: Path, pages: list[str]) -> ParsedDocument:
    data = json.loads(path.read_text())
    return ParsedDocument(page_count=data["page_count"], pages=pages, text_status=data["text_status"],
                          elements=[Element(**e) for e in data["elements"]])
