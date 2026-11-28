"""Proposals: create, list, read, update, archive, processing status (FR-1, FR-4, FR-6)."""

import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from app.auth.identity import User
from app.db.models import Job, Proposal, ProposalDocument
from app.errors import NotFound
from app.schemas.api.proposals import ProposalCreate, ProposalUpdate


def create(session: Session, data: ProposalCreate, user: User) -> Proposal:
    p = Proposal(name=data.name.strip(), client_name=(data.client_name or "").strip() or None,
                 submission_date=data.submission_date, status="draft", created_by=user.id)
    session.add(p)
    session.flush()
    return p


def get(session: Session, proposal_id: uuid.UUID) -> Proposal:
    p = session.get(Proposal, proposal_id)
    if p is None:
        raise NotFound("Proposal")
    return p


def attach_categories(session: Session, proposals: Sequence[Proposal]) -> None:
    """Effective Overview service categories (user edit, else AI) as a display attribute (FR-6)."""
    from app.db.models import Extraction, FieldOverride
    ids = [p.id for p in proposals]
    if not ids:
        return
    ai = dict(session.execute(select(Extraction.proposal_id, Extraction.data["service_categories"]).where(
        Extraction.proposal_id.in_(ids), Extraction.section == "overview", Extraction.is_current.is_(True))).all())
    edits = dict(session.execute(select(FieldOverride.proposal_id, FieldOverride.value).where(
        FieldOverride.proposal_id.in_(ids), FieldOverride.section == "overview", FieldOverride.item_key == "field",
        FieldOverride.field == "service_categories")).all())
    for p in proposals:
        cats = edits.get(p.id, ai.get(p.id)) or []
        p.service_categories = [c for c in cats if isinstance(c, str)]  # type: ignore[attr-defined]


def list_(session: Session, *, status: str | None = None, client: str | None = None,
          due_from: date | None = None, due_to: date | None = None, category: str | None = None,
          include_archived: bool = False, sort: str = "deadline") -> Sequence[Proposal]:
    q = select(Proposal)
    if status:
        q = q.where(Proposal.status == status)
    elif not include_archived:
        q = q.where(Proposal.status != "archived")
    if client:
        like = f"%{client}%"
        q = q.where(or_(Proposal.client_name.ilike(like), Proposal.name.ilike(like)))
    if due_from:
        q = q.where(Proposal.submission_date >= due_from)
    if due_to:
        q = q.where(Proposal.submission_date <= due_to)
    if sort == "deadline":
        q = q.order_by(Proposal.submission_date.asc().nulls_last(), Proposal.created_at.desc())
    else:
        q = q.order_by(Proposal.updated_at.desc())
    rows = session.scalars(q).all()
    attach_categories(session, rows)
    if category:
        rows = [p for p in rows if category.casefold() in (c.casefold() for c in p.service_categories)]  # type: ignore[attr-defined]
    return rows


def update(session: Session, proposal_id: uuid.UUID, data: ProposalUpdate) -> Proposal:
    p = get(session, proposal_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    return p


def archive(session: Session, proposal_id: uuid.UUID) -> Proposal:
    p = get(session, proposal_id)
    p.status = "archived"
    return p


def latest_jobs(session: Session, proposal_id: uuid.UUID) -> list[Job]:
    """Latest job per (target, step) for the proposal and its documents."""
    doc_ids = list(session.scalars(select(ProposalDocument.id).where(ProposalDocument.proposal_id == proposal_id)))
    targets = [proposal_id, *doc_ids]
    ranked = (select(Job, func.row_number().over(partition_by=(Job.target_id, Job.step),
                                                 order_by=Job.created_at.desc()).label("rn"))
              .where(Job.target_id.in_(targets)).subquery())
    j = aliased(Job, ranked)
    return list(session.scalars(select(j).where(ranked.c.rn == 1).order_by(j.created_at)))


def refresh_status(session: Session, proposal_id: uuid.UUID) -> str:
    """processing while any step runs; attention if a step failed or a document has no text; else ready
    (spec §5.1). Proposals without documents are draft; archived proposals keep their status."""
    p = session.get(Proposal, proposal_id)
    if p is None or p.status == "archived":
        return p.status if p else "missing"
    docs = list(session.scalars(select(ProposalDocument).where(ProposalDocument.proposal_id == proposal_id)))
    jobs = latest_jobs(session, proposal_id)
    if not docs:
        p.status = "draft"
    elif any(j.status in ("queued", "running") for j in jobs):
        p.status = "processing"
    elif any(j.status == "failed" for j in jobs) or any(
            d.parse_status == "failed" or d.text_status == "no_text" for d in docs):
        p.status = "attention"
    else:
        p.status = "ready"
    return p.status
