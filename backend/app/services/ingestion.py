"""Document processing steps (spec §5.1): convert → parse → chunk → index → classify_kind.

Each step is idempotent (re-running replaces that step's outputs for the document) and can be retried
on its own (NFR-6). No HTTP or Celery here; workers/pipelines.py calls these and records job rows.
"""

import uuid
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.ai.gateway import gateway
from app.ai.prompts import ChunkRef, render
from app.db.models import Chunk, DocumentPage, ProposalDocument
from app.db.session import session_scope
from app.documents.chunk import chunk_document
from app.documents.convert import convert_to_pdf
from app.documents.parse import ParsedDocument, ParseError, load_parsed, parse_pdf, save_parsed
from app.documents.storage import get_store
from app.logs import get_logger
from app.search import outbox
from app.services.documents import storage_prefix

log = get_logger(__name__)
Progress = Callable[[int, str], None]


class StepSkipped(Exception):
    """The step doesn't apply (e.g. no extractable text); recorded as `skipped`, not failed."""


def _doc(session, document_id: uuid.UUID) -> ProposalDocument:
    doc = session.get(ProposalDocument, document_id)
    if doc is None:
        raise StepSkipped("The document was removed")
    return doc


# ------------------------------------------------------------------ convert


def convert(document_id: uuid.UUID, progress: Progress) -> str:
    with session_scope() as s:
        doc = _doc(s, document_id)
        src_key, pdf_key = doc.original_key, f"{storage_prefix(doc)}/canonical.pdf"
    store = get_store()
    progress(10, "Converting to PDF" if not src_key.endswith(".pdf") else "Copying PDF")
    convert_to_pdf(store.local_path(src_key), store.local_path(pdf_key))
    with session_scope() as s:
        _doc(s, document_id).pdf_key = pdf_key
    return "Canonical PDF ready"


# ------------------------------------------------------------------ parse + chunk (one parse, two job rows)


def parse_and_chunk(document_id: uuid.UUID, parse_progress: Progress, on_parsed: Callable[[str], None]) -> str:
    """Parse once (page text + structure) and write pages; then chunk and queue indexing.
    Returns the chunk step's message. Raises StepSkipped for scanned documents."""
    with session_scope() as s:
        doc = _doc(s, document_id)
        if not doc.pdf_key:
            raise RuntimeError("Convert step hasn't produced a PDF yet")
        pdf_path = get_store().local_path(doc.pdf_key)
    try:
        parsed = parse_pdf(pdf_path, progress=lambda done, total: parse_progress(
            int(done * 100 / max(1, total)), f"Parsed {done} of {total} pages"))
    except ParseError as exc:
        with session_scope() as s:
            d = _doc(s, document_id)
            d.parse_status, d.parse_error = "failed", str(exc)
        raise
    with session_scope() as s:
        d = _doc(s, document_id)
        s.execute(delete(DocumentPage).where(DocumentPage.document_id == document_id))
        s.add_all(DocumentPage(document_id=document_id, page_no=i + 1, text=t) for i, t in enumerate(parsed.pages))
        d.page_count, d.text_status, d.parse_status, d.parse_error = parsed.page_count, parsed.text_status, "done", None
    save_parsed(parsed, pdf_path.with_name("parsed.json"))
    on_parsed(f"{parsed.page_count} pages, text {parsed.text_status.replace('_', ' ')}")
    if parsed.text_status == "no_text":
        raise StepSkipped("No extractable text (possibly scanned). OCR is not supported.")
    return write_chunks(document_id, parsed)


def chunk_only(document_id: uuid.UUID) -> str:
    """Re-run the chunk step from the saved parse (no Docling run)."""
    with session_scope() as s:
        doc = _doc(s, document_id)
        if doc.text_status == "no_text":
            raise StepSkipped("No extractable text (possibly scanned). OCR is not supported.")
        if not doc.pdf_key:
            raise RuntimeError("The document hasn't been converted yet")
        saved = get_store().local_path(doc.pdf_key).with_name("parsed.json")
        pages = [p.text for p in s.scalars(select(DocumentPage).where(DocumentPage.document_id == document_id)
                                         .order_by(DocumentPage.page_no))]
    if not saved.exists():
        raise RuntimeError("No saved parse for this document; reprocess from the parse step")
    return write_chunks(document_id, load_parsed(saved, pages))


def write_chunks(document_id: uuid.UUID, parsed: ParsedDocument) -> str:
    """Replace the document's chunks. Unchanged chunks (same content hash and pages) keep their id and
    aren't re-embedded; only new/changed chunks are upserted and removed ones deleted (via the outbox,
    in the same transaction), so re-chunking is cheap and search never loses the document meanwhile."""
    drafts = chunk_document(parsed, mode="document")
    with session_scope() as s:
        d = _doc(s, document_id)
        old = {(c.content_hash, c.page_start, c.page_end): c
               for c in s.scalars(select(Chunk).where(Chunk.document_id == document_id))}
        keep: set[uuid.UUID] = set()
        changed: list[Chunk] = []
        for c in drafts:
            prev = old.pop((c.content_hash, c.page_start, c.page_end), None)
            if prev is not None:
                prev.ordinal = c.ordinal
                keep.add(prev.id)
                continue
            row = Chunk(owner_type="proposal_document", owner_id=document_id, proposal_id=d.proposal_id,
                        document_id=document_id, ordinal=c.ordinal, text=c.text, heading_path=c.heading_path,
                        page_start=c.page_start, page_end=c.page_end, element_type=c.element_type,
                        token_count=c.token_count, table_cells=c.table_cells, content_hash=c.content_hash)
            s.add(row)
            changed.append(row)
        removed = [c.id for c in old.values()]
        if removed:
            s.execute(delete(Chunk).where(Chunk.id.in_(removed)))
            outbox.enqueue(s, "delete", "chunk", removed)
        s.flush()
        outbox.enqueue(s, "upsert", "chunk", [r.id for r in changed])   # same transaction (spec §3.2)
    tables = sum(1 for c in drafts if c.element_type == "table")
    return f"{len(drafts)} chunks ({tables} tables); {len(changed)} new or changed, {len(removed)} removed"


# ------------------------------------------------------------------ index


def index_status(document_id: uuid.UUID) -> tuple[int, int]:
    """(total chunks, chunks still waiting in the outbox)."""
    with session_scope() as s:
        ids = s.scalars(select(Chunk.id).where(Chunk.document_id == document_id)).all()
        return len(ids), outbox.pending_count(s, ids)


# ------------------------------------------------------------------ classify_kind


class KindGuess(BaseModel):
    kind: Literal["main", "annexure", "pricing", "contract", "addendum", "other"] = Field(
        description="main = the RFP/tender document itself (may also contain annexures and forms); "
                    "annexure = a separate attachment/appendix; pricing = commercial/price bid format or rate card; "
                    "contract = draft agreement/MSA; addendum = corrigendum/amendment/clarifications changing the RFP")
    reason: str = Field(description="One short sentence")


def classify_kind(document_id: uuid.UUID) -> str:
    """`fast` purpose: filename + first 2 pages → kind (only while kind_source = ai)."""
    with session_scope() as s:
        doc = _doc(s, document_id)
        if doc.kind_source != "ai":
            raise StepSkipped("Kind was set by a user")
        if doc.text_status == "no_text":
            raise StepSkipped("No extractable text")
        pages = s.scalars(select(DocumentPage).where(DocumentPage.document_id == document_id)
                          .order_by(DocumentPage.page_no).limit(2)).all()
        filename = doc.filename
        chunks = [ChunkRef(doc_ref="D", text=p.text[:6000], page_start=p.page_no) for p in pages]
    prompt = render("classify_kind.md.j2", filename=filename, chunks=chunks).text
    guess = gateway.complete_structured("fast", prompt, KindGuess)
    with session_scope() as s:
        doc = _doc(s, document_id)
        if doc.kind_source != "ai":            # a user changed it meanwhile: their choice wins
            raise StepSkipped("Kind was set by a user")
        changed = doc.kind != guess.kind
        doc.kind = guess.kind
        if changed:
            ids = s.scalars(select(Chunk.id).where(Chunk.document_id == document_id)).all()
            outbox.enqueue(s, "upsert", "chunk", ids)
    return f"{guess.kind}: {guess.reason}"
