import uuid

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.auth.deps import require
from app.auth.identity import User
from app.auth.permissions import Permission
from app.db.models import ProposalDocument
from app.db.session import get_db
from app.documents.storage import get_store
from app.errors import ApiError
from app.schemas.api.documents import (
    DocumentOut,
    DocumentUpdate,
    ExtractOut,
    ExtractRequest,
    PageTextOut,
    ProposalJobsOut,
    ReprocessOut,
    ReprocessRequest,
    UploadErrorOut,
    UploadResultOut,
)
from app.services import documents as svc
from app.services import extraction as extraction_service
from app.services import proposals as proposal_service
from app.workers import dispatch
from app.workers.pipelines import reprocess_documents

router = APIRouter(tags=["documents"])


def _out(doc: ProposalDocument, labels: dict[uuid.UUID, str]) -> DocumentOut:
    return DocumentOut.model_validate({**{c: getattr(doc, c) for c in DocumentOut.model_fields if hasattr(doc, c)},
                                       "label": labels.get(doc.id, "D?"), "has_pdf": bool(doc.pdf_key)})


@router.get("/proposals/{proposal_id}/documents", response_model=list[DocumentOut],
            dependencies=[require(Permission.VIEW)])
def list_documents(proposal_id: uuid.UUID, db: Session = Depends(get_db)):
    proposal_service.get(db, proposal_id)
    labels = svc.doc_labels(db, proposal_id)
    return [_out(d, labels) for d in svc.list_for_proposal(db, proposal_id)]


@router.post("/proposals/{proposal_id}/documents", response_model=UploadResultOut, status_code=201)
def upload_documents(proposal_id: uuid.UUID, files: list[UploadFile] = File(...),
                     user: User = require(Permission.PROPOSAL_MANAGE), db: Session = Depends(get_db)):
    """Upload one or more PDF/DOCX/DOC files (FR-2). Each starts processing in the background (FR-4)."""
    created, errors = svc.upload(db, proposal_id, [(f.filename or "upload", f.file) for f in files], user)
    db.commit()
    for d in created:
        dispatch.send("ingest.process_document", str(d.id))
    labels = svc.doc_labels(db, proposal_id)
    return UploadResultOut(documents=[_out(d, labels) for d in created],
                           errors=[UploadErrorOut(filename=e.filename, message=e.message) for e in errors])


@router.patch("/documents/{document_id}", response_model=DocumentOut, dependencies=[require(Permission.PROPOSAL_MANAGE)])
def update_document(document_id: uuid.UUID, body: DocumentUpdate, db: Session = Depends(get_db)):
    """Re-classify (FR-2). A user's kind is never overwritten by AI classification."""
    doc = svc.set_kind(db, document_id, body.kind)
    db.commit()
    return _out(doc, svc.doc_labels(db, doc.proposal_id))


@router.delete("/documents/{document_id}", status_code=204, dependencies=[require(Permission.PROPOSAL_MANAGE)])
def delete_document(document_id: uuid.UUID, db: Session = Depends(get_db)):
    proposal_id = svc.remove(db, document_id)
    queued = svc.list_for_proposal(db, proposal_id) and extraction_service.queue_sections(db, proposal_id)
    db.commit()
    if queued:   # spec §5.1: removing a document re-runs the proposal-level steps
        dispatch.send("llm.extract_proposal", str(proposal_id))


@router.get("/documents/{document_id}/pdf", dependencies=[require(Permission.VIEW)],
            response_class=FileResponse, responses={200: {"content": {"application/pdf": {}}}})
def document_pdf(document_id: uuid.UUID, db: Session = Depends(get_db)):
    """Canonical PDF (the page numbers every citation uses)."""
    doc = svc.get(db, document_id)
    if not doc.pdf_key:
        raise ApiError(409, "not_ready", "The PDF isn't ready yet; the document is still being converted.")
    name = doc.filename.rsplit(".", 1)[0] + ".pdf"
    return FileResponse(get_store().local_path(doc.pdf_key), media_type="application/pdf",
                        filename=name, content_disposition_type="inline")


@router.get("/documents/{document_id}/original", dependencies=[require(Permission.VIEW)], response_class=FileResponse)
def document_original(document_id: uuid.UUID, db: Session = Depends(get_db)):
    doc = svc.get(db, document_id)
    return FileResponse(get_store().local_path(doc.original_key), filename=doc.filename)


@router.get("/documents/{document_id}/pages/{page_no}", response_model=PageTextOut,
            dependencies=[require(Permission.VIEW)])
def document_page(document_id: uuid.UUID, page_no: int, db: Session = Depends(get_db)):
    p = svc.page_text(db, document_id, page_no)
    return PageTextOut(document_id=document_id, page_no=p.page_no, text=p.text)


@router.post("/proposals/{proposal_id}/reprocess", response_model=ReprocessOut, status_code=202)
def reprocess(proposal_id: uuid.UUID, body: ReprocessRequest, user: User = require(Permission.PROPOSAL_MANAGE),
              db: Session = Depends(get_db)):
    """Re-run processing from a step for some or all documents (FR-5, NFR-6). User edits are never touched."""
    docs = svc.list_for_proposal(db, proposal_id)
    ids = [d.id for d in docs if body.document_ids is None or d.id in set(body.document_ids)]
    if not ids:
        raise ApiError(409, "no_documents", "There are no documents to reprocess.")
    return ReprocessOut(documents_queued=reprocess_documents(ids, body.start_step, user.id))


@router.post("/proposals/{proposal_id}/extract", response_model=ExtractOut, status_code=202)
def extract(proposal_id: uuid.UUID, body: ExtractRequest, user: User = require(Permission.PROPOSAL_MANAGE),
            db: Session = Depends(get_db)):
    """Re-run extraction for some or all sections (spec §5.1). User edits are never touched."""
    proposal_service.get(db, proposal_id)
    if not extraction_service.documents_settled(db, proposal_id):
        raise ApiError(409, "documents_busy", "Documents are still processing (or none has readable text). "
                       "Extraction starts by itself when they finish.")
    sections = extraction_service.queue_sections(db, proposal_id, body.sections, user.id)
    db.commit()
    if sections:
        dispatch.send("llm.extract_proposal", str(proposal_id))
    return ExtractOut(sections_queued=sections)


@router.get("/proposals/{proposal_id}/jobs", response_model=ProposalJobsOut, dependencies=[require(Permission.VIEW)])
def proposal_jobs(proposal_id: uuid.UUID, db: Session = Depends(get_db)):
    """Latest job per (document, step) — the processing details view (FR-4)."""
    proposal_service.get(db, proposal_id)
    return ProposalJobsOut(jobs=proposal_service.latest_jobs(db, proposal_id))
