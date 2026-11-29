"""Q&A tasks on the `llm` queue (spec §5.1, §8): answer waiting questions; suggest questions. Thin: the work is in
qa/answer.py and qa/suggest.py; job rows, question rows and proposal status are updated here."""

import uuid

from sqlalchemy import select

from app.ai.errors import AIUnavailable, StructuredOutputError
from app.db.base import utcnow
from app.db.models import Job, ProposalQuestion
from app.db.session import session_scope
from app.logs import get_logger
from app.qa.answer import answer_question
from app.qa.suggest import suggest
from app.search.service import SearchUnavailable
from app.services import jobs as job_service
from app.services import proposals as proposal_service
from app.services.qa import ANSWER_STEP, SUGGEST_STEP
from app.workers.celery_app import celery_app

log = get_logger(__name__)


def _job(session, proposal_id: uuid.UUID, step: str) -> Job | None:
    """The proposal's queued or running job for this step (a running one was interrupted: resume it)."""
    return session.scalar(select(Job).where(Job.target_id == proposal_id, Job.step == step,
                                            Job.status.in_(("queued", "running"))).order_by(Job.created_at))


@celery_app.task(name="llm.answer_questions")
def answer_questions(proposal_id: str) -> None:
    pid = uuid.UUID(proposal_id)
    with session_scope() as s:
        job = _job(s, pid, ANSWER_STEP)
        if job is None:
            return
        job_service.mark_running(s, job, "Answering questions")
        proposal_service.refresh_status(s, pid)
        job_id = job.id
    done = failed = 0
    while True:
        with session_scope() as s:
            waiting = s.scalars(select(ProposalQuestion).where(ProposalQuestion.proposal_id == pid,
                                                               ProposalQuestion.answer_requested_at.is_not(None))
                                .order_by(ProposalQuestion.answer_requested_at, ProposalQuestion.created_at)).all()
            if not waiting:
                break
            q = waiting[0]
            qid, text, guidance, requested = q.id, q.text, q.guidance, q.answer_requested_at
            job = s.get(Job, job_id)
            if job is not None:
                total = done + failed + len(waiting)
                job_service.set_progress(s, job, int(100 * (done + failed) / max(total, 1)),
                                         f"Question {done + failed + 1} of {total}: {text[:60]}")
        try:
            result, error = answer_question(pid, text, guidance), None
        except SearchUnavailable:
            result, error = None, SearchUnavailable.USER_MESSAGE
        except (AIUnavailable, StructuredOutputError) as exc:
            result, error = None, str(exc)[:500]
        except Exception as exc:  # recorded on the question; the next one still runs
            log.exception("qa.answer_failed", question_id=str(qid))
            result, error = None, f"{type(exc).__name__}: {exc}"[:500]
        with session_scope() as s:
            q = s.get(ProposalQuestion, qid)
            if q is None:                               # deleted meanwhile
                continue
            if q.answer_requested_at != requested:      # asked again meanwhile: answer the newer request next
                continue
            q.answer_requested_at = None
            if result is None:
                q.answer_error = error
                if q.answer_status == "pending":
                    q.answer_status = "failed"
                failed += 1
                continue
            stored = [c.model_dump(mode="json") for c in result.citations]
            if q.answer_edited and q.answer_text:
                # Never overwrite the user's edit: offer the new answer instead (spec §8.1 step 4).
                q.pending_answer = {"status": result.status, "text": result.text, "citations": stored,
                                    "model_id": result.model_id, "created_at": utcnow().isoformat()}
            else:
                q.answer_status, q.answer_text, q.citations = result.status, result.text or None, stored
                q.answer_model_id, q.answer_edited, q.pending_answer = result.model_id, False, None
                q.reviewed_by = q.reviewed_at = None
            q.answer_error = None
            done += 1
    with session_scope() as s:
        job = s.get(Job, job_id)
        if job is not None:
            msg = f"{done} answered" + (f", {failed} failed" if failed else "")
            if failed and not done:
                job_service.mark_failed(s, job, f"No question could be answered ({failed} failed). Check that the model and search are running, then regenerate.")
            else:
                job_service.mark_done(s, job, msg)
        proposal_service.refresh_status(s, pid)


@celery_app.task(name="llm.suggest_questions")
def suggest_questions(proposal_id: str) -> None:
    pid = uuid.UUID(proposal_id)
    with session_scope() as s:
        job = _job(s, pid, SUGGEST_STEP)
        if job is None:
            return
        job_service.mark_running(s, job, "Preparing suggestions")
        job_id = job.id

    def progress(pct: int, msg: str) -> None:
        with session_scope() as s:
            j = s.get(Job, job_id)
            if j is not None:
                job_service.set_progress(s, j, pct, msg)

    try:
        kept, dup = suggest(pid, uuid.uuid4(), progress)
    except (AIUnavailable, SearchUnavailable, StructuredOutputError, RuntimeError) as exc:
        message = SearchUnavailable.USER_MESSAGE if isinstance(exc, SearchUnavailable) else str(exc)[:500]
        with session_scope() as s:
            j = s.get(Job, job_id)
            if j is not None:
                job_service.mark_failed(s, j, message)
        return
    with session_scope() as s:
        j = s.get(Job, job_id)
        if j is not None:
            job_service.mark_done(s, j, f"{kept} suggested" + (f", {dup} duplicate{'s' if dup != 1 else ''} removed" if dup else ""))
