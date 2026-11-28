"""When to run extraction, and its job rows (spec §5.1). No Celery/FastAPI imports.

Extraction is proposal-level: one job per section (step extract_overview, extract_requirements, …), run in
SECTION_ORDER by the `llm` worker. It is queued automatically when every document has finished processing
and some document's content was (re)indexed after the last extraction run; also after a document is removed,
and on demand (Reprocess → extraction only).
"""

import uuid
from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Job, ProposalDocument
from app.extraction.groups import SECTION_ORDER, SECTION_STEP
from app.services import jobs as job_service
from app.services import proposals as proposal_service

EXTRACT_STEPS = tuple(SECTION_STEP.values())


def _doc_ids(session: Session, proposal_id: uuid.UUID) -> list[uuid.UUID]:
    return list(session.scalars(select(ProposalDocument.id).where(ProposalDocument.proposal_id == proposal_id)))


def documents_settled(session: Session, proposal_id: uuid.UUID) -> bool:
    """True when the proposal has a document with text and no document step is queued or running."""
    ids = set(_doc_ids(session, proposal_id))
    if not ids:
        return False
    # Latest job per (document, step) only: superseded rows from earlier runs don't count (as in refresh_status).
    busy = any(j.target_id in ids and j.status in ("queued", "running")
               for j in proposal_service.latest_jobs(session, proposal_id))
    usable = session.scalar(select(func.count()).select_from(ProposalDocument).where(
        ProposalDocument.proposal_id == proposal_id, ProposalDocument.parse_status == "done",
        ProposalDocument.text_status != "no_text"))
    return not busy and bool(usable)


def queue_sections(session: Session, proposal_id: uuid.UUID, sections: Iterable[str] | None = None,
                   user_id: str | None = None) -> list[str]:
    """Create queued job rows (skipping sections already queued). Returns the sections queued."""
    wanted = [s for s in SECTION_ORDER if sections is None or s in set(sections)]
    queued_steps = set(session.scalars(select(Job.step).where(
        Job.target_id == proposal_id, Job.step.in_(EXTRACT_STEPS), Job.status == "queued")))
    out = []
    for sec in wanted:
        if SECTION_STEP[sec] in queued_steps:
            continue
        job_service.create_job(session, "extract", target_type="proposal", target_id=proposal_id,
                               step=SECTION_STEP[sec], created_by=user_id, message="Waiting for the model")
        out.append(sec)
    proposal_service.refresh_status(session, proposal_id)
    return out


def needs_extraction(session: Session, proposal_id: uuid.UUID) -> bool:
    """Documents settled and some document was indexed after the latest extraction run was queued."""
    if not documents_settled(session, proposal_id):
        return False
    ids = _doc_ids(session, proposal_id)
    last_index = session.scalar(select(func.max(Job.finished_at)).where(
        Job.target_id.in_(ids), Job.step == "index", Job.status == "done"))
    if last_index is None:
        return False
    last_extract = session.scalar(select(func.max(Job.created_at)).where(
        Job.target_id == proposal_id, Job.step.in_(EXTRACT_STEPS)))
    return last_extract is None or last_extract < last_index


def requeue_interrupted(session: Session, proposal_id: uuid.UUID) -> None:
    """A starting extraction task means no other is running (one llm worker, concurrency 1): any extract job
    still marked running was interrupted (worker restart) and is queued again."""
    for j in session.scalars(select(Job).where(Job.target_id == proposal_id, Job.step.in_(EXTRACT_STEPS),
                                               Job.status == "running")):
        j.status, j.message = "queued", "Restarting after an interruption"


def next_queued(session: Session, proposal_id: uuid.UUID) -> Job | None:
    jobs = session.scalars(select(Job).where(Job.target_id == proposal_id, Job.step.in_(EXTRACT_STEPS),
                                             Job.status == "queued")).all()
    order = {SECTION_STEP[s]: i for i, s in enumerate(SECTION_ORDER)}
    return min(jobs, key=lambda j: (order.get(j.step or "", 99), j.created_at)) if jobs else None
