"""Dev-only dummy job, used to check progress reporting end to end (design.md §11 phase 1)."""

import time

from app.workers.celery_app import celery_app
from app.workers.runner import JobContext, run_job

STEPS = ["Preparing", "Converting", "Parsing", "Chunking", "Indexing", "Finishing"]


@celery_app.task(name="dev.dummy_job")
def dummy_job(job_id: str, seconds: int = 18) -> None:
    def work(ctx: JobContext) -> str:
        n = len(STEPS)
        for i, step in enumerate(STEPS):
            ctx.progress(int(i * 100 / n), f"{step}…")
            time.sleep(seconds / n)
        return "Dummy job finished"

    run_job(job_id, work)
