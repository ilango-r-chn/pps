"""FastAPI app factory. Applies search setup on startup (retrying in the background if OpenSearch is down)."""

import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import case_studies, dev, documents, jobs, matching, me, proposals, qa, search, sections, setup, system
from app.api.errors import install_error_handlers
from app.logs import configure_logging, get_logger

API_PREFIX = "/api/v1"
log = get_logger(__name__)


def _search_setup_with_retry(stop: threading.Event) -> None:
    from app.search.setup import run_setup

    delay = 2.0
    while not stop.is_set():
        try:
            run_setup()
            break
        except Exception as exc:  # OpenSearch may still be starting
            log.warning("search.setup_retry", error=str(exc)[:300], retry_in=delay)
            stop.wait(delay)
            delay = min(delay * 2, 30)
    if not stop.is_set():
        from app.search.service import warm_up

        warm_up()


def _cancel_superseded_jobs() -> None:
    """Housekeeping at start: jobs replaced by newer runs no longer show as queued/running."""
    from app.db.session import session_scope
    from app.services.jobs import cancel_superseded

    try:
        with session_scope() as s:
            n = cancel_superseded(s)
        if n:
            log.info("jobs.cancelled_superseded", count=n)
    except Exception as exc:  # the database may still be starting; next start tries again
        log.warning("jobs.cleanup_skipped", error=str(exc)[:200])


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()
    _cancel_superseded_jobs()
    stop = threading.Event()
    threading.Thread(target=_search_setup_with_retry, args=(stop,), daemon=True, name="search-setup").start()
    yield
    stop.set()


def create_app() -> FastAPI:
    app = FastAPI(
        title="RFP Workbench API",
        version="0.1.0",
        lifespan=lifespan,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
    )
    install_error_handlers(app)
    for r in (system.router, me.router, jobs.router, proposals.router, documents.router, search.router, qa.router, case_studies.router, matching.router,
              sections.router, setup.router, dev.router):
        app.include_router(r, prefix=API_PREFIX)
    return app


app = create_app()
