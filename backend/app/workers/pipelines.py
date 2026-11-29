"""Document pipeline (spec §5.1): convert → parse → chunk → index → classify_kind.

Thin orchestration: each step's work is in services/ingestion.py; here we move the step's `jobs` row
through queued → running → done/failed/skipped and chain the next step. Proposal status is refreshed
after every step. Proposal-level steps (extraction, answering, matching) attach in later phases.
"""

import uuid
from collections.abc import Callable

from sqlalchemy import select

from app.db.models import Job, ProposalDocument
from app.db.session import session_scope
from app.logs import get_logger
from app.services import extraction as extraction_service
from app.services import qa as qa_service
from app.services import ingestion
from app.services import jobs as job_service
from app.services import proposals as proposal_service
from app.services.documents import DOC_STEPS, create_step_jobs
from app.workers.celery_app import celery_app

log = get_logger(__name__)
INDEX_POLL_S = 3
INDEX_MAX_WAIT_S = 4 * 3600


def _job_id(doc_id: uuid.UUID, step: str) -> uuid.UUID | None:
    with session_scope() as s:
        return s.scalar(select(Job.id).where(Job.target_id == doc_id, Job.step == step)
                        .order_by(Job.created_at.desc()).limit(1))


def _update(job_id: uuid.UUID | None, fn: Callable) -> None:
    if job_id is None:
        return
    with session_scope() as s:
        job = s.get(Job, job_id)
        if job is not None:
            fn(s, job)


def _refresh(doc_id: uuid.UUID) -> None:
    """Refresh proposal status; when every document has settled after new content, queue extraction."""
    start = answer = False
    with session_scope() as s:
        pid = s.scalar(select(ProposalDocument.proposal_id).where(ProposalDocument.id == doc_id))
        if pid:
            proposal_service.refresh_status(s, pid)
            if extraction_service.needs_extraction(s, pid):
                start = bool(extraction_service.queue_sections(s, pid))
                # New content: add missing common questions and (re)answer every question (spec §5.1, FR-21).
                # Edited answers are kept; their new answer waits as an alternative (spec §8.1).
                qa_service.sync_common(s, pid, "system")
                qa_service.request_answers(s, qa_service.list_questions(s, pid))
                answer = qa_service.queue_answering(s, pid) is not None
    if start:
        celery_app.send_task("llm.extract_proposal", args=[str(pid)])
    if answer:   # same single-concurrency llm queue: runs after extraction
        celery_app.send_task("llm.answer_questions", args=[str(pid)])


def _skip_rest(doc_id: uuid.UUID, steps: list[str], reason: str) -> None:
    for st in steps:
        _update(_job_id(doc_id, st), lambda s, j: job_service.mark_skipped(s, j, reason)
                if j.status in ("queued", "running") else None)


def _progress(job_id: uuid.UUID | None) -> Callable[[int, str], None]:
    return lambda pct, msg: _update(job_id, lambda s, j: job_service.set_progress(s, j, pct, msg))


def _fail(doc_id: uuid.UUID, job_id: uuid.UUID | None, step: str, exc: Exception) -> None:
    msg = str(exc) if isinstance(exc, ingestion.ParseError) else f"{type(exc).__name__}: {exc}"
    log.error("pipeline.step_failed", document_id=str(doc_id), step=step, error=msg[:500])
    _update(job_id, lambda s, j: job_service.mark_failed(s, j, msg))
    later = list(DOC_STEPS[DOC_STEPS.index(step) + 1:])
    _skip_rest(doc_id, later, f"Not run: {step} failed")


@celery_app.task(name="ingest.process_document")
def process_document(document_id: str, start_step: str = "convert") -> None:
    doc_id = uuid.UUID(document_id)
    steps = DOC_STEPS[DOC_STEPS.index(start_step):]
    try:
        if "convert" in steps:
            jid = _job_id(doc_id, "convert")
            _update(jid, lambda s, j: job_service.mark_running(s, j, "Converting"))
            try:
                msg = ingestion.convert(doc_id, _progress(jid))
            except Exception as exc:
                return _fail(doc_id, jid, "convert", exc)
            _update(jid, lambda s, j: job_service.mark_done(s, j, msg))

        if start_step == "chunk":
            cj = _job_id(doc_id, "chunk")
            _update(cj, lambda s, j: job_service.mark_running(s, j, "Chunking from the saved parse"))
            try:
                msg = ingestion.chunk_only(doc_id)
            except ingestion.StepSkipped as exc:
                return _skip_rest(doc_id, ["chunk", "index", "classify"], str(exc))
            except Exception as exc:
                return _fail(doc_id, cj, "chunk", exc)
            _update(cj, lambda s, j: job_service.mark_done(s, j, msg))
            celery_app.send_task("embed.drain_outbox")
        elif "parse" in steps:
            pj, cj = _job_id(doc_id, "parse"), _job_id(doc_id, "chunk")
            _update(pj, lambda s, j: job_service.mark_running(s, j, "Reading pages"))

            def parsed(msg: str) -> None:
                _update(pj, lambda s, j: job_service.mark_done(s, j, msg))
                _update(cj, lambda s, j: job_service.mark_running(s, j, "Chunking"))

            try:
                msg = ingestion.parse_and_chunk(doc_id, _progress(pj), parsed)
            except ingestion.StepSkipped as exc:
                return _skip_rest(doc_id, ["parse", "chunk", "index", "classify"], str(exc))
            except Exception as exc:
                # A failure after parsing finished belongs to the chunk step.
                with session_scope() as s:
                    parse_done = (s.get(Job, pj).status == "done") if pj else False
                return _fail(doc_id, cj if parse_done else pj, "chunk" if parse_done else "parse", exc)
            _update(cj, lambda s, j: job_service.mark_done(s, j, msg))
            celery_app.send_task("embed.drain_outbox")   # don't wait for the next beat tick

        if "index" in steps:
            _update(_job_id(doc_id, "index"), lambda s, j: job_service.mark_running(s, j, "Embedding and indexing"))
            celery_app.send_task("ingest.wait_index", args=[document_id])
        elif "classify" in steps:
            celery_app.send_task("llm.classify_kind", args=[document_id])
    finally:
        _refresh(doc_id)


@celery_app.task(name="ingest.wait_index", bind=True, max_retries=INDEX_MAX_WAIT_S // INDEX_POLL_S)
def wait_index(self, document_id: str) -> None:
    """The index step completes when the document's outbox entries are processed (spec §5.1)."""
    doc_id = uuid.UUID(document_id)
    jid = _job_id(doc_id, "index")
    total, pending = ingestion.index_status(doc_id)
    if pending:
        done = total - pending
        _update(jid, lambda s, j: job_service.set_progress(s, j, int(done * 100 / max(1, total)),
                                                           f"Indexed {done} of {total} chunks"))
        if self.request.retries >= self.max_retries:
            _update(jid, lambda s, j: job_service.mark_failed(s, j, "Indexing didn't finish within 4 hours; "
                                                              "check Setup → AI models (search sync)"))
            _refresh(doc_id)
            return
        raise self.retry(countdown=INDEX_POLL_S)
    _update(jid, lambda s, j: job_service.mark_done(s, j, f"{total} chunks searchable"))
    celery_app.send_task("llm.classify_kind", args=[document_id])
    _refresh(doc_id)


@celery_app.task(name="llm.classify_kind")
def classify_kind(document_id: str) -> None:
    doc_id = uuid.UUID(document_id)
    jid = _job_id(doc_id, "classify")
    _update(jid, lambda s, j: job_service.mark_running(s, j, "Classifying document kind"))
    try:
        msg = ingestion.classify_kind(doc_id)
        _update(jid, lambda s, j: job_service.mark_done(s, j, msg))
    except ingestion.StepSkipped as exc:
        _update(jid, lambda s, j: job_service.mark_skipped(s, j, str(exc)))
    except Exception as exc:
        _fail(doc_id, jid, "classify", exc)
    finally:
        _refresh(doc_id)


def reprocess_documents(document_ids: list[uuid.UUID], start_step: str, user_id: str) -> int:
    """Create fresh job rows from `start_step` on and queue the pipeline (FR-5, NFR-6)."""
    steps = DOC_STEPS[DOC_STEPS.index(start_step):]
    with session_scope() as s:
        docs = list(s.scalars(select(ProposalDocument).where(ProposalDocument.id.in_(document_ids))))
        for d in docs:
            if start_step != "classify" or d.kind_source == "ai":
                create_step_jobs(s, d, steps, user_id)
        pids = {d.proposal_id for d in docs}
        for pid in pids:
            proposal_service.refresh_status(s, pid)
    for d in docs:
        if start_step == "classify":
            celery_app.send_task("llm.classify_kind", args=[str(d.id)])
        elif start_step == "index":
            celery_app.send_task("ingest.wait_index", args=[str(d.id)])
        else:
            celery_app.send_task("ingest.process_document", args=[str(d.id), start_step])
    return len(docs)
