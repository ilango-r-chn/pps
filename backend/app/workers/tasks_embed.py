"""Embed queue: outbox drain, reconciliation, embedding-space re-index (thin wrappers)."""

from datetime import timedelta

from sqlalchemy import select

from app.db.base import utcnow
from app.db.models import Job
from app.db.session import session_scope
from app.search import indexer, reconcile, reindex
from app.search.client import is_available
from app.services import jobs as job_service
from app.workers.celery_app import celery_app
from app.workers.runner import JobContext, run_job

STALE_AFTER = timedelta(minutes=30)


@celery_app.task(name="embed.drain_outbox")
def drain_outbox() -> int:
    if not is_available():  # rows wait; retried on the next beat tick
        return 0
    return indexer.drain_all(max_rounds=20)


@celery_app.task(name="embed.reconcile")
def reconcile_search() -> dict:
    if not is_available():
        return {"skipped": "opensearch unavailable"}
    r = reconcile.reconcile()
    return {"checked": r.owners_checked, "repaired": len(r.repaired_owners), "orphans": len(r.orphan_owners)}


@celery_app.task(name="embed.sync_space")
def sync_space() -> str:
    """If models.yaml now names a different embedding space, build it in the background (once)."""
    if not is_available():
        return "opensearch unavailable"
    space_id = reindex.pending_build()
    if space_id is None:
        return "up to date"
    with session_scope() as s:
        running = s.scalar(select(Job).where(
            Job.type == "search.reindex", Job.target_id == space_id, Job.status.in_(("queued", "running"))))
        if running is not None:
            if utcnow() - running.updated_at < STALE_AFTER:
                return "already building"
            # Worker died mid-build (no progress for a while): fail it and start again.
            job_service.mark_failed(s, running, "No progress for 30 minutes (worker restarted?); restarting re-index")
        job = job_service.create_job(s, "search.reindex", target_type="embedding_space", target_id=space_id,
                                     step="reindex", created_by="system", message="Re-indexing for a new embedding model")
        job_id = str(job.id)

    def work(ctx: JobContext) -> str:
        return reindex.build_space(space_id, progress=lambda pct, msg: ctx.progress(pct, msg))

    return str(run_job(job_id, work))


@celery_app.task(name="embed.cleanup_spaces")
def cleanup_spaces() -> int:
    return reindex.delete_expired_spaces() if is_available() else 0
