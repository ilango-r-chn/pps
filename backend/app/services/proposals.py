"""Proposals: create, list, read, update, archive, departments, processing status (FR-1, FR-4, FR-6)."""

import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.auth.identity import User
from app.db.models import Job, Proposal, ProposalDocument
from app.errors import ApiError, NotFound
from app.schemas.api.proposals import ProposalCreate, ProposalDepartmentIn, ProposalUpdate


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


def attach_departments(session: Session, proposals: Sequence[Proposal]) -> None:
    """Departments the Bid Team assigned, with their people, as a display attribute (spec §12.1–12.2)."""
    from app.db.models import AppUser, Department, ProposalDepartment
    ids = [p.id for p in proposals]
    by_prop: dict[uuid.UUID, list[dict]] = {i: [] for i in ids}
    if ids:
        names = dict(session.execute(select(AppUser.id, AppUser.name)).all())
        rows = session.execute(select(ProposalDepartment, Department).join(Department, Department.id == ProposalDepartment.department_id)
                               .where(ProposalDepartment.proposal_id.in_(ids))
                               .order_by(ProposalDepartment.sort_order, Department.type.desc(), Department.name)).all()
        for pd, d in rows:
            by_prop[pd.proposal_id].append({
                "department_id": d.id, "name": d.name, "type": d.type,
                "users": [{"id": u, "name": names.get(u, u)} for u in pd.user_ids or []]})
    for p in proposals:
        p.departments = by_prop.get(p.id, [])  # type: ignore[attr-defined]


def set_departments(session: Session, proposal_id: uuid.UUID, items: Sequence[ProposalDepartmentIn]) -> None:
    """Replace the proposal's departments and people. Each person must belong to that department."""
    from app.db.models import AppUser, Department, ProposalDepartment
    get(session, proposal_id)
    seen: set[uuid.UUID] = set()
    for it in items:
        if it.department_id in seen:
            raise ApiError(422, "duplicate_department", "A department can be assigned only once.")
        seen.add(it.department_id)
        d = session.get(Department, it.department_id)
        if d is None:
            raise NotFound("Department")
        for uid in it.user_ids:
            u = session.get(AppUser, uid)
            if u is None or u.department_id != d.id:
                raise ApiError(422, "user_not_in_department", f"{u.name if u else uid} is not in {d.name}.")
    session.execute(delete(ProposalDepartment).where(ProposalDepartment.proposal_id == proposal_id))
    for i, it in enumerate(items):
        session.add(ProposalDepartment(proposal_id=proposal_id, department_id=it.department_id,
                                       user_ids=list(dict.fromkeys(it.user_ids)), sort_order=i))
    session.flush()


def list_(session: Session, *, status: str | None = None, client: str | None = None,
          due_from: date | None = None, due_to: date | None = None, department: uuid.UUID | None = None,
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
    attach_departments(session, rows)
    if department:
        rows = [p for p in rows if any(d["department_id"] == department for d in p.departments)]  # type: ignore[attr-defined]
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
