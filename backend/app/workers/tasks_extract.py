"""Proposal extraction task (spec §5.1): runs the proposal's queued extract_* jobs in section order.

Thin: the work is in extraction/run.py; job rows and status are moved here. Queuing the task more than once
is harmless: each run picks up whatever is still queued.
"""

import uuid

from app.ai.errors import AIUnavailable
from app.db.models import Job
from app.db.session import session_scope
from app.extraction.groups import SECTION_STEP
from app.extraction.run import run_section
from app.logs import get_logger
from app.services import extraction as extraction_service
from app.services import jobs as job_service
from app.services import matching as matching_service
from app.services import proposals as proposal_service
from app.workers.celery_app import celery_app

log = get_logger(__name__)
STEP_SECTION = {v: k for k, v in SECTION_STEP.items()}


def _update(job_id: uuid.UUID, fn) -> None:
    with session_scope() as s:
        job = s.get(Job, job_id)
        if job is not None:
            fn(s, job)


@celery_app.task(name="llm.extract_proposal")
def extract_proposal(proposal_id: str) -> None:
    pid = uuid.UUID(proposal_id)
    with session_scope() as s:
        extraction_service.requeue_interrupted(s, pid)
    while True:
        with session_scope() as s:
            job = extraction_service.next_queued(s, pid)
            if job is None:
                proposal_service.refresh_status(s, pid)
                return
            job_service.mark_running(s, job, "Assembling context")
            proposal_service.refresh_status(s, pid)
            job_id, section = job.id, STEP_SECTION[job.step or ""]

        def progress(pct: int, msg: str, jid: uuid.UUID = job_id) -> None:
            _update(jid, lambda s, j: job_service.set_progress(s, j, pct, msg))

        try:
            result = run_section(pid, section, progress)
        except AIUnavailable as exc:
            _update(job_id, lambda s, j: job_service.mark_failed(
                s, j, f"The extraction model isn't reachable ({exc}). Check that Ollama is running, then retry."))
            continue
        except Exception as exc:  # recorded on the job; the next section still runs
            log.exception("extract.section_failed", proposal_id=proposal_id, section=section)
            _update(job_id, lambda s, j: job_service.mark_failed(s, j, f"{type(exc).__name__}: {exc}"))
            continue
        if result.failed_groups:
            # Data from the other groups is saved; the step shows failed so it can be retried (spec §13).
            _update(job_id, lambda s, j: job_service.mark_failed(s, j, result.message))
        else:
            _update(job_id, lambda s, j: job_service.mark_done(s, j, result.message))
        if section == "requirements":
            # New scope items: match the case study library against them (spec §5.1 match_case_studies).
            with session_scope() as s:
                queued = matching_service.queue_run(s, pid, None, auto=True) is not None
            if queued:
                celery_app.send_task("llm.match_case_studies", args=[proposal_id])
