"""RFP documents: upload, list, re-classify, delete, page text (FR-2, FR-5, FR-7; spec §3.1).

Processing steps live in services/ingestion.py; Celery orchestration in workers/pipelines.py.
"""

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import BinaryIO

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.auth.identity import User
from app.db.models import Chunk, DocumentPage, ProposalDocument
from app.documents.files import RFP_EXTENSIONS, extension, sha256_of, size_of, sniff_ok
from app.documents.storage import get_store
from app.errors import ApiError, NotFound
from app.search import outbox
from app.services import jobs as job_service
from app.services import proposals as proposal_service
from app.settings import get_settings

DOC_STEPS = ("convert", "parse", "chunk", "index", "classify")
KIND_LABELS = {"main": "Main RFP", "annexure": "Annexure", "pricing": "Pricing format", "contract": "Contract",
               "addendum": "Addendum/Corrigendum", "other": "Other"}

_KIND_HINTS: list[tuple[str, str]] = [
    (r"addend|corrigend|amendment|clarification|pre[-\s]?bid\s*(response|repl)|replies", "addendum"),
    (r"price|pricing|commercial|financial|\bboq\b|rate[-\s]?card|cost", "pricing"),
    (r"contract|agreement|\bmsa\b|\bsla\b", "contract"),
    (r"annex|appendix|schedule|attachment|exhibit|form", "annexure"),
    (r"\brfp\b|\brfq\b|tender|bid\s*document|request\s*for\s*proposal|part\s*[a1i]\b", "main"),
]


def guess_kind(filename: str) -> str:
    """First guess from the filename; the `fast` model refines it after parsing (kind_source = ai)."""
    name = filename.lower().replace("_", " ")
    for pattern, kind in _KIND_HINTS:
        if re.search(pattern, name):
            return kind
    return "other"


@dataclass
class UploadError:
    filename: str
    message: str


def storage_prefix(doc: ProposalDocument) -> str:
    return f"proposals/{doc.proposal_id}/{doc.id}"


def upload(session: Session, proposal_id: uuid.UUID, files: list[tuple[str, BinaryIO]], user: User
           ) -> tuple[list[ProposalDocument], list[UploadError]]:
    """Validate and store files; create document rows and queued step jobs. Commit is the caller's."""
    proposal = proposal_service.get(session, proposal_id)
    if proposal.status == "archived":
        raise ApiError(409, "archived", "This proposal is archived; restore it before uploading documents.")
    max_bytes = get_settings().upload_max_file_mb * 1024 * 1024
    seq = int(session.scalar(select(func.coalesce(func.max(ProposalDocument.sequence), 0))
                             .where(ProposalDocument.proposal_id == proposal_id)) or 0)
    existing = {sha: name for sha, name in session.execute(
        select(ProposalDocument.sha256, ProposalDocument.filename).where(ProposalDocument.proposal_id == proposal_id))}
    created, errors = [], []
    store = get_store()
    for filename, fobj in files:
        ext = extension(filename)
        if ext not in RFP_EXTENSIONS:
            errors.append(UploadError(filename, "Only PDF, DOCX and DOC files can be uploaded."))
            continue
        if size_of(fobj) > max_bytes:
            errors.append(UploadError(filename, f"The file is larger than {get_settings().upload_max_file_mb} MB."))
            continue
        head = fobj.read(1024)
        fobj.seek(0)
        if not sniff_ok(ext, head):
            errors.append(UploadError(filename, f"The file content doesn't match its {ext} extension."))
            continue
        sha = sha256_of(fobj)
        if sha in existing:
            errors.append(UploadError(filename, f"Already uploaded (same content as “{existing[sha]}”)."))
            continue
        seq += 1
        doc = ProposalDocument(id=uuid.uuid4(), proposal_id=proposal_id, filename=filename, kind=guess_kind(filename),
                               kind_source="ai", sequence=seq, original_key="", sha256=sha,
                               parse_status="pending", uploaded_by=user.id)
        doc.original_key = f"{storage_prefix(doc)}/original{ext}"
        store.put(doc.original_key, fobj)
        session.add(doc)
        session.flush()
        create_step_jobs(session, doc, DOC_STEPS, user.id)
        existing[sha] = filename
        created.append(doc)
    if created:
        proposal.status = "processing"
    return created, errors


def create_step_jobs(session: Session, doc: ProposalDocument, steps: Sequence[str], user_id: str | None) -> None:
    for step in steps:
        job_service.create_job(session, f"document.{step}", target_type="document", target_id=doc.id, step=step,
                               created_by=user_id, message="Waiting")


def get(session: Session, document_id: uuid.UUID) -> ProposalDocument:
    doc = session.get(ProposalDocument, document_id)
    if doc is None:
        raise NotFound("Document")
    return doc


def list_for_proposal(session: Session, proposal_id: uuid.UUID) -> Sequence[ProposalDocument]:
    return session.scalars(select(ProposalDocument).where(ProposalDocument.proposal_id == proposal_id)
                           .order_by(ProposalDocument.sequence)).all()


def doc_labels(session: Session, proposal_id: uuid.UUID) -> dict[uuid.UUID, str]:
    """D1, D2… by upload order (the same short labels prompts use)."""
    return {d.id: f"D{i + 1}" for i, d in enumerate(list_for_proposal(session, proposal_id))}


def set_kind(session: Session, document_id: uuid.UUID, kind: str) -> ProposalDocument:
    if kind not in KIND_LABELS:
        raise ApiError(422, "invalid_kind", f"Unknown document kind '{kind}'")
    doc = get(session, document_id)
    doc.kind, doc.kind_source = kind, "user"   # never overwritten by AI classification again
    chunk_ids = session.scalars(select(Chunk.id).where(Chunk.document_id == doc.id)).all()
    outbox.enqueue(session, "upsert", "chunk", chunk_ids)   # document_kind is a search field
    return doc


def remove(session: Session, document_id: uuid.UUID) -> uuid.UUID:
    """Delete a document, its pages and chunks (search entries through the outbox) and its files."""
    doc = get(session, document_id)
    proposal_id = doc.proposal_id
    chunk_ids = session.scalars(select(Chunk.id).where(Chunk.document_id == doc.id)).all()
    outbox.enqueue(session, "delete", "chunk", chunk_ids)
    session.execute(delete(Chunk).where(Chunk.document_id == doc.id))
    session.execute(delete(DocumentPage).where(DocumentPage.document_id == doc.id))
    prefix = storage_prefix(doc)
    session.delete(doc)
    session.flush()
    get_store().delete_prefix(prefix)
    proposal_service.refresh_status(session, proposal_id)
    return proposal_id


def page_text(session: Session, document_id: uuid.UUID, page_no: int) -> DocumentPage:
    page = session.scalar(select(DocumentPage).where(DocumentPage.document_id == document_id,
                                                     DocumentPage.page_no == page_no))
    if page is None:
        raise NotFound("Page")
    return page
