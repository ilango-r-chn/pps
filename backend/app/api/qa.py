"""Q&A (spec §11): questions, answers, duplicates, suggestions, sync, Word export. Thin routes."""

import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.auth.deps import require
from app.auth.identity import User
from app.auth.permissions import Permission
from app.db.session import get_db
from app.exports.qa_docx import qa_document
from app.schemas.api.jobs import JobOut
from app.schemas.api.qa import (
    DuplicateCheckIn,
    DuplicateMatchOut,
    QuestionCreate,
    QuestionOut,
    QuestionUpdate,
    QueuedOut,
    SuggestionOut,
)
from app.services import proposals as proposal_service
from app.services import qa as svc
from app.workers import dispatch

router = APIRouter(tags=["qa"])
ANSWER_TASK, SUGGEST_TASK = "llm.answer_questions", "llm.suggest_questions"


def _queue(db: Session, proposal_id: uuid.UUID, user_id: str) -> uuid.UUID | None:
    """Make sure the waiting questions get answered; returns the new job id (None if one is already running)."""
    job = svc.queue_answering(db, proposal_id, user_id)
    db.commit()
    if job is not None:
        job.celery_task_id = dispatch.send(ANSWER_TASK, str(proposal_id))
        db.commit()
    return job.id if job else None


@router.get("/proposals/{proposal_id}/questions", response_model=list[QuestionOut])
def list_questions(proposal_id: uuid.UUID, owner_role: str | None = None, status: str | None = None,
                   source: str | None = None, user: User = require(Permission.VIEW), db: Session = Depends(get_db)):
    return svc.to_out(db, svc.list_questions(db, proposal_id, owner_role=owner_role, status=status, source=source), user)


@router.post("/proposals/{proposal_id}/questions/check-duplicates", response_model=list[DuplicateMatchOut],
             dependencies=[require(Permission.VIEW)])
def check_duplicates(proposal_id: uuid.UUID, body: DuplicateCheckIn, db: Session = Depends(get_db)):
    proposal_service.get(db, proposal_id)
    return svc.similar(body.text, proposal_id, body.exclude_id)


@router.post("/proposals/{proposal_id}/questions", response_model=QuestionOut, status_code=201)
def add_question(proposal_id: uuid.UUID, body: QuestionCreate, user: User = require(Permission.QA_CONTRIBUTE),
                 db: Session = Depends(get_db)):
    q = svc.add_manual(db, proposal_id, body, user)
    db.commit()
    _queue(db, proposal_id, user.id)
    return svc.to_out(db, [q], user)[0]


@router.patch("/questions/{question_id}", response_model=QuestionOut)
def update_question(question_id: uuid.UUID, body: QuestionUpdate, user: User = require(Permission.QA_ANSWER),
                    db: Session = Depends(get_db)):
    q = svc.update_question(db, question_id, body, user)
    db.commit()
    return svc.to_out(db, [q], user)[0]


@router.post("/questions/{question_id}/regenerate", response_model=QuestionOut)
def regenerate(question_id: uuid.UUID, user: User = require(Permission.QA_ANSWER), db: Session = Depends(get_db)):
    q = svc.regenerate(db, question_id, user)
    db.commit()
    _queue(db, q.proposal_id, user.id)
    db.refresh(q)
    return svc.to_out(db, [q], user)[0]


@router.delete("/questions/{question_id}", status_code=204)
def delete_question(question_id: uuid.UUID, user: User = require(Permission.QA_CONTRIBUTE), db: Session = Depends(get_db)):
    svc.delete_question(db, question_id, user)
    db.commit()


@router.post("/proposals/{proposal_id}/questions/sync-common", response_model=QueuedOut)
def sync_common(proposal_id: uuid.UUID, user: User = require(Permission.QA_CONTRIBUTE), db: Session = Depends(get_db)):
    """Add active common questions the proposal doesn't have yet and answer them (FR-29)."""
    added = svc.sync_common(db, proposal_id, user.id)
    db.commit()
    job_id = _queue(db, proposal_id, user.id) if added else None
    return QueuedOut(queued=len(added), job_id=job_id)


@router.post("/proposals/{proposal_id}/questions/answer-all", response_model=QueuedOut)
def answer_all(proposal_id: uuid.UUID, user: User = require(Permission.PROPOSAL_MANAGE), db: Session = Depends(get_db)):
    """Re-answer every question (e.g. after documents changed). Edited answers get a new answer to compare."""
    n = svc.request_answers(db, svc.list_questions(db, proposal_id))
    db.commit()
    return QueuedOut(queued=n, job_id=_queue(db, proposal_id, user.id) if n else None)


@router.get("/proposals/{proposal_id}/questions/export.docx",
            responses={200: {"content": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document": {}}}})
def export_docx(proposal_id: uuid.UUID, user: User = require(Permission.QA_EXPORT), db: Session = Depends(get_db)):
    p = proposal_service.get(db, proposal_id)
    content = qa_document(db, proposal_id, user)
    safe = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in p.name)[:80].strip() or "proposal"
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="{safe} - Q&A.docx"'})


# ------------------------------------------------------------------ suggestions


@router.post("/proposals/{proposal_id}/questions/suggest", response_model=JobOut, status_code=202)
def suggest(proposal_id: uuid.UUID, user: User = require(Permission.QA_CONTRIBUTE), db: Session = Depends(get_db)):
    job = svc.start_suggest(db, proposal_id, user)
    db.commit()
    job.celery_task_id = dispatch.send(SUGGEST_TASK, str(proposal_id))
    db.commit()
    return job


@router.get("/proposals/{proposal_id}/suggestions", response_model=list[SuggestionOut],
            dependencies=[require(Permission.VIEW)])
def suggestions(proposal_id: uuid.UUID, db: Session = Depends(get_db)):
    return svc.list_suggestions(db, proposal_id)


@router.post("/suggestions/{suggestion_id}/accept", response_model=QuestionOut)
def accept(suggestion_id: uuid.UUID, user: User = require(Permission.QA_CONTRIBUTE), db: Session = Depends(get_db)):
    q = svc.accept_suggestion(db, suggestion_id, user)
    db.commit()
    _queue(db, q.proposal_id, user.id)
    return svc.to_out(db, [q], user)[0]


@router.post("/suggestions/{suggestion_id}/reject", response_model=SuggestionOut,
             dependencies=[require(Permission.QA_CONTRIBUTE)])
def reject(suggestion_id: uuid.UUID, db: Session = Depends(get_db)):
    s = svc.reject_suggestion(db, suggestion_id)
    db.commit()
    return SuggestionOut.model_validate(s, from_attributes=True)
