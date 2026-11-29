"""Case study matching task (spec §5.1 match_case_studies, §10) on the `llm` queue. Thin: work is in matching/run.py."""

import uuid

from sqlalchemy import select

from app.ai.errors import AIUnavailable
from app.db.base import utcnow
from app.db.models import Job, MatchRun
from app.db.session import session_scope
from app.logs import get_logger
from app.matching.run import run as run_matching
from app.search.service import SearchUnavailable
from app.services import jobs as job_service
from app.services import proposals as proposal_service
from app.services.matching import STEP
from app.workers.celery_app import celery_app

log = get_logger(__name__)


@celery_app.task(name="llm.match_case_studies")
def match_case_studies(proposal_id: str) -> None:
    pid = uuid.UUID(proposal_id)
    with session_scope() as s:
        run = s.scalar(select(MatchRun).where(MatchRun.proposal_id == pid, MatchRun.status.in_(("queued", "running")))
                       .order_by(MatchRun.created_at))
        job = s.scalar(select(Job).where(Job.target_id == pid, Job.step == STEP, Job.status.in_(("queued", "running")))
                       .order_by(Job.created_at))
        if run is None or job is None:
            return
        run.status, run.started_at = "running", utcnow()
        job_service.mark_running(s, job, "Searching the library")
        proposal_service.refresh_status(s, pid)
        run_id, job_id = run.id, job.id

    def progress(pct: int, msg: str) -> None:
        with session_scope() as s:
            j = s.get(Job, job_id)
            if j is not None:
                job_service.set_progress(s, j, pct, msg)

    try:
        msg, error = run_matching(pid, run_id, progress), None
    except SearchUnavailable:
        msg, error = None, SearchUnavailable.USER_MESSAGE
    except (AIUnavailable, RuntimeError) as exc:
        msg, error = None, str(exc)[:500]
    except Exception as exc:
        log.exception("match.failed", proposal_id=proposal_id)
        msg, error = None, f"{type(exc).__name__}: {str(exc)[:400]}"
    with session_scope() as s:
        j = s.get(Job, job_id)
        if error is not None:
            r = s.get(MatchRun, run_id)
            r.status, r.finished_at = "failed", utcnow()
            if j is not None:
                job_service.mark_failed(s, j, error)
        elif j is not None:
            job_service.mark_done(s, j, msg)
        proposal_service.refresh_status(s, pid)
