"""Case study library (spec §11): zip batches, files, the library, cards, archive, files. Thin routes."""

import uuid

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.auth.deps import require
from app.auth.identity import User
from app.auth.permissions import Permission
from app.casestudies import ingest
from app.db.session import get_db
from app.documents.storage import get_store
from app.errors import NotFound
from app.schemas.api.case_studies import (
    BatchDetailOut,
    BatchOut,
    CardUpdate,
    CaseStudyList,
    CaseStudyOut,
    PageOut,
    ResolveIn,
)
from app.services import case_studies as svc
from app.workers import dispatch

router = APIRouter(prefix="/case-studies", tags=["case studies"])


@router.post("/batches", response_model=BatchOut, status_code=201)
def upload_batch(file: UploadFile = File(...), user: User = require(Permission.LIBRARY_MANAGE), db: Session = Depends(get_db)):
    """FR-39: a zip of PDF, PPTX, PPT, DOCX and DOC case studies; processed in the background."""
    b = svc.create_batch(db, file.filename or "case-studies.zip", file.file, user)
    db.commit()
    dispatch.send("ingest.unpack_case_study_batch", str(b.id))
    return next(x for x in svc.list_batches(db) if x.id == b.id)


@router.get("/batches", response_model=list[BatchOut], dependencies=[require(Permission.LIBRARY_VIEW)])
def batches(db: Session = Depends(get_db)):
    return svc.list_batches(db)


@router.get("/batches/{batch_id}", response_model=BatchDetailOut, dependencies=[require(Permission.LIBRARY_VIEW)])
def batch(batch_id: uuid.UUID, db: Session = Depends(get_db)):
    return svc.get_batch(db, batch_id)


@router.post("/files/{file_id}/retry", response_model=BatchDetailOut, dependencies=[require(Permission.LIBRARY_MANAGE)])
def retry(file_id: uuid.UUID, db: Session = Depends(get_db)):
    f = svc.retry_file(db, file_id)
    db.commit()
    dispatch.send("ingest.process_case_study_file", str(f.id))
    return svc.get_batch(db, f.batch_id)


@router.post("/files/{file_id}/resolve-version", response_model=BatchDetailOut, dependencies=[require(Permission.LIBRARY_MANAGE)])
def resolve(file_id: uuid.UUID, body: ResolveIn, db: Session = Depends(get_db)):
    f = svc.resolve_version(db, file_id, body.action)
    db.commit()
    dispatch.send("ingest.process_case_study_file", str(f.id))
    return svc.get_batch(db, f.batch_id)


@router.get("", response_model=CaseStudyList, dependencies=[require(Permission.LIBRARY_VIEW)])
def library(q: str | None = None, department: uuid.UUID | None = None, industry: str | None = None,
            technology: str | None = None, country: str | None = None, year: int | None = None,
            status: str | None = None, db: Session = Depends(get_db)):
    return svc.list_case_studies(db, q=q, department=department, industry=industry, technology=technology,
                                 country=country, year=year, status=status)


@router.get("/{case_study_id}", response_model=CaseStudyOut, dependencies=[require(Permission.LIBRARY_VIEW)])
def detail(case_study_id: uuid.UUID, db: Session = Depends(get_db)):
    return svc.to_out(db, svc.get_case_study(db, case_study_id))


@router.patch("/{case_study_id}/card", response_model=CaseStudyOut, dependencies=[require(Permission.LIBRARY_MANAGE)])
def edit_card(case_study_id: uuid.UUID, body: CardUpdate, db: Session = Depends(get_db)):
    cs = svc.update_card(db, case_study_id, body)
    db.commit()
    ingest.reindex_card(cs.id)          # card chunk + metadata on every chunk, through the outbox
    dispatch.send("embed.drain_outbox")
    db.expire_all()
    return svc.to_out(db, svc.get_case_study(db, case_study_id))


@router.post("/{case_study_id}/archive", response_model=CaseStudyOut, dependencies=[require(Permission.LIBRARY_MANAGE)])
def archive(case_study_id: uuid.UUID, db: Session = Depends(get_db)):
    cs = svc.set_status(db, case_study_id, "archived")
    db.commit()
    return svc.to_out(db, cs)


@router.post("/{case_study_id}/activate", response_model=CaseStudyOut, dependencies=[require(Permission.LIBRARY_MANAGE)])
def activate(case_study_id: uuid.UUID, db: Session = Depends(get_db)):
    """Restore an archived case study, or approve one flagged for review (several case studies in one file)."""
    cs = svc.set_status(db, case_study_id, "active")
    db.commit()
    return svc.to_out(db, cs)


@router.post("/{case_study_id}/rebuild-card", response_model=CaseStudyOut, dependencies=[require(Permission.LIBRARY_MANAGE)])
def rebuild_card(case_study_id: uuid.UUID, db: Session = Depends(get_db)):
    """Re-run the AI card (e.g. after improving the model); Practice edits and departments they chose are kept."""
    cs = svc.start_rebuild(db, case_study_id)
    db.commit()
    dispatch.send("llm.case_study_card", str(cs.source_file_id))
    return svc.to_out(db, cs)


@router.get("/{case_study_id}/pages", response_model=list[PageOut], dependencies=[require(Permission.LIBRARY_VIEW)])
def page_text(case_study_id: uuid.UUID, db: Session = Depends(get_db)):
    return svc.pages(db, case_study_id)


@router.get("/{case_study_id}/pdf", response_class=FileResponse, dependencies=[require(Permission.LIBRARY_VIEW)],
            responses={200: {"content": {"application/pdf": {}}}})
def pdf(case_study_id: uuid.UUID, db: Session = Depends(get_db)):
    cs = svc.get_case_study(db, case_study_id)
    path = get_store().local_path(cs.pdf_key) if cs.pdf_key else None
    if path is None or not path.exists():
        raise NotFound("PDF")
    return FileResponse(path, media_type="application/pdf", headers={"Cache-Control": "private, max-age=300"})


@router.get("/{case_study_id}/original", response_class=FileResponse, dependencies=[require(Permission.LIBRARY_VIEW)])
def original(case_study_id: uuid.UUID, db: Session = Depends(get_db)):
    cs = svc.get_case_study(db, case_study_id)
    return FileResponse(get_store().local_path(cs.original_key), filename=cs.filename)
