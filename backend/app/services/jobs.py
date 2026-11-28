"""Job rows (spec §3.8). The UI reads progress from this table; Celery ids are for reference only."""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.db.models import Job
from app.errors import NotFound


def create_job(session: Session, type: str, *, target_type: str | None = None, target_id: uuid.UUID | None = None,
               step: str | None = None, created_by: str | None = None, message: str | None = None) -> Job:
    job = Job(type=type, target_type=target_type, target_id=target_id, step=step, status="queued",
              progress=0, message=message or "Queued", created_by=created_by)
    session.add(job)
    session.flush()
    return job


def get_job(session: Session, job_id: uuid.UUID) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise NotFound("Job")
    return job


def list_jobs(session: Session, *, target_type: str | None = None, target_id: uuid.UUID | None = None,
              limit: int = 100) -> Sequence[Job]:
    q = select(Job).order_by(Job.created_at.desc()).limit(limit)
    if target_type:
        q = q.where(Job.target_type == target_type)
    if target_id:
        q = q.where(Job.target_id == target_id)
    return session.scalars(q).all()


def mark_running(session: Session, job: Job, message: str | None = None) -> None:
    job.status = "running"
    job.attempts += 1
    job.started_at = job.started_at or utcnow()
    job.error = None
    job.message = message or "Running"


def set_progress(session: Session, job: Job, progress: int, message: str | None = None) -> None:
    job.progress = max(0, min(100, int(progress)))
    if message is not None:
        job.message = message


def mark_done(session: Session, job: Job, message: str | None = None) -> None:
    job.status = "done"
    job.progress = 100
    job.finished_at = utcnow()
    job.message = message or "Done"


def mark_failed(session: Session, job: Job, error: str) -> None:
    job.status = "failed"
    job.finished_at = utcnow()
    job.error = error[:4000]
    job.message = "Failed"


def mark_skipped(session: Session, job: Job, reason: str) -> None:
    job.status = "skipped"
    job.finished_at = utcnow()
    job.message = reason[:500]
