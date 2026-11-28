"""Helpers for thin task wrappers: run a step against its `jobs` row (status, progress, errors)."""

import traceback
import uuid
from collections.abc import Callable
from typing import Any

from app.db.session import session_scope
from app.logs import get_logger
from app.services import jobs as job_service

log = get_logger(__name__)


class JobContext:
    """Passed to step functions so they can report progress. Each update commits immediately."""

    def __init__(self, job_id: uuid.UUID):
        self.job_id = job_id

    def progress(self, pct: int, message: str | None = None) -> None:
        with session_scope() as s:
            job_service.set_progress(s, job_service.get_job(s, self.job_id), pct, message)


def run_job(job_id: str | uuid.UUID, fn: Callable[[JobContext], Any]) -> Any:
    jid = uuid.UUID(str(job_id))
    with session_scope() as s:
        job_service.mark_running(s, job_service.get_job(s, jid))
    try:
        result = fn(JobContext(jid))
    except Exception as exc:
        log.error("job.failed", job_id=str(jid), error=str(exc), tb=traceback.format_exc())
        with session_scope() as s:
            job_service.mark_failed(s, job_service.get_job(s, jid), f"{type(exc).__name__}: {exc}")
        raise
    with session_scope() as s:
        msg = result if isinstance(result, str) else None
        job_service.mark_done(s, job_service.get_job(s, jid), msg)
    return result
