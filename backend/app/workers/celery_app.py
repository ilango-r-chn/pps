"""Celery app: queues ingest, embed, llm; beat schedule for outbox drain and reconciliation (spec §5.2)."""

from celery import Celery
from celery.signals import setup_logging, worker_process_init
from kombu import Queue

from app.logs import configure_logging
from app.settings import get_settings

settings = get_settings()

celery_app = Celery("rfpw", broker=settings.celery_broker_url, include=[
    "app.workers.tasks_embed",
    "app.workers.tasks_dev",
    "app.workers.pipelines",
    "app.workers.tasks_extract",
    "app.workers.tasks_qa",
    "app.workers.tasks_case_studies",
    "app.workers.tasks_matching",
])

celery_app.conf.update(
    task_queues=[Queue("ingest"), Queue("embed"), Queue("llm")],
    task_default_queue="ingest",
    task_routes={
        "embed.*": {"queue": "embed"},
        "ingest.*": {"queue": "ingest"},
        "llm.*": {"queue": "llm"},
        "dev.*": {"queue": "ingest"},
    },
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    timezone="UTC",
    beat_schedule={
        "drain-outbox": {"task": "embed.drain_outbox", "schedule": 5.0, "options": {"expires": 10}},
        "sync-embedding-space": {"task": "embed.sync_space", "schedule": 60.0, "options": {"expires": 50}},
        "cleanup-retired-spaces": {"task": "embed.cleanup_spaces", "schedule": 6 * 3600.0, "options": {"expires": 600}},
        "reconcile-search": {
            "task": "embed.reconcile",
            "schedule": settings.reconcile_interval_min * 60.0,
            "options": {"expires": 600},
        },
    },
)


@setup_logging.connect
def _setup_logging(**_kwargs):
    configure_logging()


@worker_process_init.connect
def _reset_db_pool(**_kwargs):
    # Forked worker processes must not share the parent's DB connections.
    from app.db.session import engine

    engine.dispose(close=False)


app = celery_app
