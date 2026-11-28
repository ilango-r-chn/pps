"""Send Celery tasks by name (used by routers; services stay free of Celery)."""

from typing import Any

from app.workers.celery_app import celery_app


def send(task_name: str, *args: Any, **kwargs: Any) -> str:
    return celery_app.send_task(task_name, args=args, kwargs=kwargs).id
