"""Case study library (spec §3.6, FR-39 to FR-45). No FastAPI or Celery imports; routes send the tasks."""

import uuid
from typing import BinaryIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.identity import User, user_names
from app.casestudies import ingest
from app.db.models import CaseStudy, CaseStudyBatch, CaseStudyFile, Department, DocumentPage
from app.documents.storage import get_store
from app.errors import ApiError, NotFound
from app.schemas.api.case_studies import (
    BatchDetailOut,
    BatchFileOut,
    BatchOut,
    CardUpdate,
    CaseStudyFacets,
    CaseStudyItem,
    CaseStudyList,
    CaseStudyOut,
    DeptRef,
    PageOut,
)
from app.schemas.extraction.case_study import CaseStudyCard
from app.search import outbox

CARD_FIELDS = set(CaseStudyCard.model_fields) - {"practice_departments", "multiple_case_studies_detected"}


# ------------------------------------------------------------------ batches


def create_batch(session: Session, filename: str, data: BinaryIO, user: User) -> CaseStudyBatch:
    if not filename.lower().endswith(".zip"):
        raise ApiError(422, "not_a_zip", "Upload a .zip file of case studies.")
    b = CaseStudyBatch(filename=filename[:500], status="uploaded", uploaded_by=user.id)
    session.add(b)
    session.flush()
    b.storage_key = ingest.batch_key(b.id)
    store = get_store()
    store.put(b.storage_key, data)
    if store.local_path(b.storage_key).stat().st_size > ingest.MAX_ZIP_BYTES:
        store.delete(b.storage_key)
        raise ApiError(413, "zip_too_large", "The zip is larger than 1 GB.")
    return b


def _counts(session: Session, batch_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, int]]:
    out: dict[uuid.UUID, dict[str, int]] = {b: {} for b in batch_ids}
    for bid, st, n in session.execute(select(CaseStudyFile.batch_id, CaseStudyFile.status, func.count())
                                      .where(CaseStudyFile.batch_id.in_(batch_ids)).group_by(CaseStudyFile.batch_id, CaseStudyFile.status)):
        out[bid][st] = n
    return out


def _batch_out(b: CaseStudyBatch, counts: dict[str, int], names: dict[str, str]) -> dict:
    return {**{k: getattr(b, k) for k in ("id", "filename", "status", "total_files", "ready", "duplicates", "failed",
                                          "error", "uploaded_by", "created_at")},
            "counts": counts, "uploaded_by_name": names.get(b.uploaded_by, b.uploaded_by)}


def list_batches(session: Session) -> list[BatchOut]:
    rows = list(session.scalars(select(CaseStudyBatch).order_by(CaseStudyBatch.created_at.desc())))
    counts, names = _counts(session, [b.id for b in rows]), user_names(session)
    return [BatchOut(**_batch_out(b, counts[b.id], names)) for b in rows]


def get_batch(session: Session, batch_id: uuid.UUID) -> BatchDetailOut:
    b = session.get(CaseStudyBatch, batch_id)
    if b is None:
        raise NotFound("Batch")
    files = list(session.scalars(select(CaseStudyFile).where(CaseStudyFile.batch_id == batch_id).order_by(CaseStudyFile.path_in_zip)))
    titles = dict(session.execute(select(CaseStudy.id, CaseStudy.title).where(CaseStudy.id.in_(
        {f.case_study_id for f in files if f.case_study_id} | {f.conflict_case_study_id for f in files if f.conflict_case_study_id}))).all())
    out = [BatchFileOut(id=f.id, path_in_zip=f.path_in_zip, filename=f.filename, ext=f.ext, status=f.status, error=f.error,
                        case_study_id=f.case_study_id, case_study_title=titles.get(f.case_study_id),
                        conflict_case_study_id=f.conflict_case_study_id, conflict_title=titles.get(f.conflict_case_study_id))
           for f in files]
    return BatchDetailOut(**_batch_out(b, _counts(session, [b.id])[b.id], user_names(session)), files=out)


def _file(session: Session, file_id: uuid.UUID) -> CaseStudyFile:
    f = session.get(CaseStudyFile, file_id)
    if f is None:
        raise NotFound("File")
    return f


def retry_file(session: Session, file_id: uuid.UUID) -> CaseStudyFile:
    f = _file(session, file_id)
    if f.status != "failed":
        raise ApiError(409, "not_failed", "Only failed files can be retried.")
    f.status, f.error = "queued", None
    _reopen(session, f.batch_id)
    return f


def resolve_version(session: Session, file_id: uuid.UUID, action: str) -> CaseStudyFile:
    """FR-42: replace (the old case study is archived) or keep both; either way the new file is processed."""
    f = _file(session, file_id)
    if f.status != "version_conflict":
        raise ApiError(409, "no_conflict", "This file has no version conflict to resolve.")
    if action == "replace" and f.conflict_case_study_id and (old := session.get(CaseStudy, f.conflict_case_study_id)) is not None:
        old.status, old.review_reason = "archived", "replaced"
        outbox.enqueue(session, "update_status", "case_study", [old.id])
    f.status, f.error = "queued", None
    _reopen(session, f.batch_id)
    return f


def _reopen(session: Session, batch_id: uuid.UUID) -> None:
    b = session.get(CaseStudyBatch, batch_id)
    if b is not None and b.status == "done":
        b.status = "processing"


# ------------------------------------------------------------------ library


def _effective(cs: CaseStudy) -> dict:
    return {**(cs.card or {}), **(cs.card_overrides or {})}


def _depts(session: Session) -> dict[uuid.UUID, str]:
    return dict(session.execute(select(Department.id, Department.name)).all())


def _item(cs: CaseStudy, depts: dict[uuid.UUID, str]) -> dict:
    c = _effective(cs)
    return {"id": cs.id, "title": cs.title, "filename": cs.filename, "client_display_name": c.get("client_display_name"),
            "client_confidential": bool(c.get("client_confidential")), "industry": c.get("industry"),
            "region": c.get("region"), "country": c.get("country"), "year": c.get("year") or cs.year,
            "technologies": c.get("technologies") or [],
            "departments": [DeptRef(id=d, name=depts[d]) for d in cs.department_ids or [] if d in depts],
            "status": cs.status, "review_reason": cs.review_reason, "page_count": cs.page_count, "updated_at": cs.updated_at}


def list_case_studies(session: Session, *, q: str | None = None, department: uuid.UUID | None = None,
                      industry: str | None = None, technology: str | None = None, country: str | None = None,
                      year: int | None = None, status: str | None = None) -> CaseStudyList:
    stmt = select(CaseStudy).where(CaseStudy.review_reason.is_distinct_from("processing")).order_by(CaseStudy.updated_at.desc())
    stmt = stmt.where(CaseStudy.status == status) if status else stmt.where(CaseStudy.status != "archived")
    rows = list(session.scalars(stmt))
    depts = _depts(session)
    items = [_item(cs, depts) for cs in rows]
    facets = CaseStudyFacets(
        industries=sorted({i["industry"] for i in items if i["industry"]}),
        countries=sorted({x for i in items for x in (i["country"], i["region"]) if x}),
        technologies=sorted({t for i in items for t in i["technologies"]}, key=str.casefold),
        years=sorted({i["year"] for i in items if i["year"]}, reverse=True))
    needle = (q or "").strip().casefold()

    def keep(i: dict, cs: CaseStudy) -> bool:
        if department and department not in {d.id for d in i["departments"]}:
            return False
        if industry and (i["industry"] or "").casefold() != industry.casefold():
            return False
        if technology and technology.casefold() not in {t.casefold() for t in i["technologies"]}:
            return False
        if country and country.casefold() not in {(i["country"] or "").casefold(), (i["region"] or "").casefold()}:
            return False
        if year and i["year"] != year:
            return False
        if needle:
            hay = " ".join(str(v) for v in (i["title"], i["client_display_name"], i["industry"], i["country"], cs.filename,
                                            _effective(cs).get("scope_summary"), " ".join(i["technologies"])) if v).casefold()
            return needle in hay
        return True

    return CaseStudyList(items=[CaseStudyItem(**i) for i, cs in zip(items, rows) if keep(i, cs)], facets=facets)


def get_case_study(session: Session, cs_id: uuid.UUID) -> CaseStudy:
    cs = session.get(CaseStudy, cs_id)
    if cs is None:
        raise NotFound("Case study")
    return cs


def to_out(session: Session, cs: CaseStudy) -> CaseStudyOut:
    c = _effective(cs)
    card = CaseStudyCard.model_validate(c) if cs.card else None
    batch_id = session.scalar(select(CaseStudyFile.batch_id).where(CaseStudyFile.id == cs.source_file_id)) if cs.source_file_id else None
    return CaseStudyOut(**_item(cs, _depts(session)), card=card, edited_fields=sorted(cs.card_overrides or {}),
                        departments_edited=cs.departments_edited, source_file_id=cs.source_file_id, batch_id=batch_id)


def update_card(session: Session, cs_id: uuid.UUID, data: CardUpdate) -> CaseStudy:
    """Practice edits are kept over the AI card (never overwritten by a re-run); departments too."""
    cs = get_case_study(session, cs_id)
    if cs.card is None:
        raise ApiError(409, "no_card", "The card isn't built yet.")
    over = dict(cs.card_overrides or {})
    for k in data.model_fields_set & CARD_FIELDS:
        v = getattr(data, k)
        if isinstance(v, str):
            v = v.strip() or None
        if isinstance(v, list):
            v = [x.strip() for x in v if isinstance(x, str) and x.strip()]
        if v == (cs.card or {}).get(k):
            over.pop(k, None)                 # back to the AI value
        else:
            over[k] = v
    cs.card_overrides = over
    if data.department_ids is not None:
        known = set(_depts(session))
        cs.department_ids = [d for d in dict.fromkeys(data.department_ids) if d in known]
        cs.departments_edited = True
    eff = _effective(cs)
    cs.title = (eff.get("title") or cs.title)[:500]
    cs.year = eff.get("year")
    return cs


def set_status(session: Session, cs_id: uuid.UUID, status: str) -> CaseStudy:
    """Archive (drops out of matching, FR-45) or make active (restore, or approve a file flagged for review)."""
    cs = get_case_study(session, cs_id)
    if cs.review_reason == "processing":
        raise ApiError(409, "processing", "The case study is still being processed.")
    cs.status = status
    cs.review_reason = None if status == "active" else cs.review_reason
    outbox.enqueue(session, "update_status", "case_study", [cs.id])
    return cs


def start_rebuild(session: Session, cs_id: uuid.UUID) -> CaseStudy:
    cs = get_case_study(session, cs_id)
    if cs.source_file_id is None or cs.review_reason == "processing":
        raise ApiError(409, "cannot_rebuild", "This case study can't be rebuilt right now.")
    f = session.get(CaseStudyFile, cs.source_file_id)
    f.status, f.error = "processing", None
    _reopen(session, f.batch_id)
    return cs


def pages(session: Session, cs_id: uuid.UUID) -> list[PageOut]:
    get_case_study(session, cs_id)
    return [PageOut(page_no=p.page_no, text=p.text) for p in session.scalars(
        select(DocumentPage).where(DocumentPage.document_id == cs_id).order_by(DocumentPage.page_no))]
