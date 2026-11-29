"""Q&A: questions, answers, suggestions and common questions (spec §8, FR-21 to FR-29). No FastAPI/Celery imports.

Answers are produced by the `llm` worker (tasks_qa.py → qa/answer.py). A question waits for an answer while
`answer_requested_at` is set; `queue_answering` makes sure an `answer_questions` job exists. Question texts are
kept in the search index through the outbox (duplicate checks, spec §3.2).
"""

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.identity import User, user_names
from app.auth.permissions import Permission
from app.db.base import utcnow
from app.db.models import CommonQuestion, Job, Proposal, ProposalQuestion, QuestionSuggestion
from app.errors import ApiError, Forbidden, NotFound
from app.schemas.api.qa import (
    CommonQuestionIn,
    CommonQuestionUpdate,
    DuplicateMatchOut,
    PendingAnswerOut,
    QuestionCreate,
    QuestionOut,
    QuestionUpdate,
    SuggestionOut,
)
from app.schemas.extraction.common import Citation
from app.search import outbox
from app.search.service import SearchUnavailable, search_service
from app.services import jobs as job_service
from app.services import proposals as proposal_service
from app.services.search import citation_out, doc_infos
from app.settings import get_settings

ANSWER_STEP = "answer_questions"
SUGGEST_STEP = "suggest_questions"


# ------------------------------------------------------------------ helpers


def _question(session: Session, question_id: uuid.UUID) -> ProposalQuestion:
    q = session.get(ProposalQuestion, question_id)
    if q is None:
        raise NotFound("Question")
    return q


def can_answer(user: User, q: ProposalQuestion) -> bool:
    """Bid Team: any question; Delivery/Practice: questions owned by their role (spec §2.2)."""
    return user.can(Permission.QA_ANSWER) and q.owner_role in {r.value for r in user.qa_answer_roles}


def _require_answer(user: User, q: ProposalQuestion) -> None:
    if not can_answer(user, q):
        raise Forbidden("Only the Bid Team or the question's owner role can change this answer.", Permission.QA_ANSWER)


def _cites(raw: list | None) -> list[Citation]:
    """Stored citations, one per document page (a list answer often quotes many lines of one page); a verified
    quote is preferred for the viewer highlight."""
    best: dict[tuple, Citation] = {}
    for c in (Citation.model_validate(x) for x in raw or []):
        key = (c.document_id, c.page)
        if key not in best or (c.verified and not best[key].verified):
            best[key] = c
    return list(best.values())


def to_out(session: Session, qs: Sequence[ProposalQuestion], user: User) -> list[QuestionOut]:
    docs = doc_infos(session, {c.document_id for q in qs for c in _cites(q.citations) + _cites((q.pending_answer or {}).get("citations"))})
    names = user_names(session)
    out = []
    for q in qs:
        cites = [c for c in (citation_out(c, docs) for c in _cites(q.citations)) if c is not None]
        pending = None
        if q.pending_answer:
            pa = q.pending_answer
            pending = PendingAnswerOut(status=pa["status"], text=pa.get("text") or "",
                                       citations=[c for c in (citation_out(c, docs) for c in _cites(pa.get("citations"))) if c])
        out.append(QuestionOut(
            id=q.id, proposal_id=q.proposal_id, source=q.source, common_question_id=q.common_question_id, text=q.text,
            category=q.category, owner_role=q.owner_role, guidance=q.guidance, answer_status=q.answer_status,
            answer_text=q.answer_text, citations=cites, answer_model_id=q.answer_model_id, answer_edited=q.answer_edited,
            pending_answer=pending, answer_error=q.answer_error, reviewed_by=q.reviewed_by,
            reviewed_by_name=names.get(q.reviewed_by or "", q.reviewed_by), reviewed_at=q.reviewed_at,
            created_by=q.created_by, created_by_name=names.get(q.created_by, q.created_by),
            in_queue=q.answer_requested_at is not None, can_answer=can_answer(user, q),
            can_delete=q.source != "common" and user.can(Permission.QA_CONTRIBUTE), created_at=q.created_at))
    return out


# ------------------------------------------------------------------ reading


def list_questions(session: Session, proposal_id: uuid.UUID, *, owner_role: str | None = None,
                   status: str | None = None, source: str | None = None) -> list[ProposalQuestion]:
    proposal_service.get(session, proposal_id)
    q = (select(ProposalQuestion).outerjoin(CommonQuestion, CommonQuestion.id == ProposalQuestion.common_question_id)
         .where(ProposalQuestion.proposal_id == proposal_id)
         .order_by(ProposalQuestion.category, CommonQuestion.sort_order.nulls_last(), ProposalQuestion.created_at))
    if owner_role:
        q = q.where(ProposalQuestion.owner_role == owner_role)
    if status:
        q = q.where(ProposalQuestion.answer_status == status)
    if source:
        q = q.where(ProposalQuestion.source == source)
    return list(session.scalars(q))


def similar(text: str, proposal_id: uuid.UUID | None, exclude: uuid.UUID | None = None) -> list[DuplicateMatchOut]:
    """Existing questions with similarity ≥ QA_DUP_LOW (FR-22, FR-28). Search being down returns no matches."""
    low = get_settings().qa_dup_low
    try:
        matches = search_service.similar_questions(text, proposal_id, k=5, exclude_refs={str(exclude)} if exclude else None)
    except SearchUnavailable:
        return []
    return [DuplicateMatchOut(ref=m.ref, ref_type=m.ref_type, text=m.text, similarity=m.similarity)  # type: ignore[arg-type]
            for m in matches if m.similarity >= low]


# ------------------------------------------------------------------ answering queue


def request_answers(session: Session, questions: Sequence[ProposalQuestion]) -> int:
    now = utcnow()
    for q in questions:
        q.answer_requested_at = now
        q.answer_error = None
    return len(questions)


def queue_answering(session: Session, proposal_id: uuid.UUID, user_id: str | None = None) -> Job | None:
    """An `answer_questions` job for the proposal, unless one is already queued or running. Returns a new job."""
    busy = session.scalar(select(Job).where(Job.target_id == proposal_id, Job.step == ANSWER_STEP,
                                            Job.status.in_(("queued", "running"))))
    if busy is not None:
        return None
    job = job_service.create_job(session, "answer", target_type="proposal", target_id=proposal_id, step=ANSWER_STEP,
                                 created_by=user_id, message="Waiting for the model")
    proposal_service.refresh_status(session, proposal_id)
    return job


def sync_common(session: Session, proposal_id: uuid.UUID, user_id: str) -> list[ProposalQuestion]:
    """Add active common questions the proposal doesn't have yet (FR-29). Never removes or changes answered ones."""
    proposal_service.get(session, proposal_id)
    have = set(session.scalars(select(ProposalQuestion.common_question_id).where(
        ProposalQuestion.proposal_id == proposal_id, ProposalQuestion.common_question_id.is_not(None))))
    added = []
    for cq in session.scalars(select(CommonQuestion).where(CommonQuestion.active.is_(True)).order_by(CommonQuestion.sort_order)):
        if cq.id in have:
            continue
        q = ProposalQuestion(proposal_id=proposal_id, source="common", common_question_id=cq.id, text=cq.text,
                             category=cq.category, owner_role=cq.owner_role, guidance=cq.guidance,
                             answer_status="pending", citations=[], created_by=user_id)
        session.add(q)
        added.append(q)
    session.flush()
    request_answers(session, added)
    outbox.enqueue(session, "upsert", "question", [q.id for q in added])
    return added


# ------------------------------------------------------------------ writing


def add_manual(session: Session, proposal_id: uuid.UUID, data: QuestionCreate, user: User) -> ProposalQuestion:
    proposal_service.get(session, proposal_id)
    q = ProposalQuestion(proposal_id=proposal_id, source="manual", text=" ".join(data.text.split()),
                         category=data.category.strip(), owner_role=data.owner_role or user.roles[0].value,
                         guidance=(data.guidance or "").strip() or None, answer_status="pending", citations=[],
                         created_by=user.id)
    session.add(q)
    session.flush()
    request_answers(session, [q])
    outbox.enqueue(session, "upsert", "question", [q.id])
    return q


def update_question(session: Session, question_id: uuid.UUID, data: QuestionUpdate, user: User) -> ProposalQuestion:
    q = _question(session, question_id)
    _require_answer(user, q)
    if data.use_pending_answer and q.pending_answer:
        pa = q.pending_answer
        q.answer_status, q.answer_text, q.citations = pa["status"], pa.get("text") or None, pa.get("citations") or []
        q.answer_model_id, q.answer_edited, q.pending_answer = pa.get("model_id"), False, None
        q.reviewed_by = q.reviewed_at = None
    if data.dismiss_pending_answer:
        q.pending_answer = None
    if data.answer_text is not None:
        text = data.answer_text.strip()
        q.answer_text, q.answer_edited = text or None, True
        if text and q.answer_status in ("pending", "not_found", "failed"):
            q.answer_status = "answered"
        if not text:
            q.answer_status = "not_found"
        q.reviewed_by = q.reviewed_at = None          # an edit needs a fresh review
    if data.reviewed is not None:
        q.reviewed_by, q.reviewed_at = (user.id, utcnow()) if data.reviewed else (None, None)
    return q


def regenerate(session: Session, question_id: uuid.UUID, user: User) -> ProposalQuestion:
    """Queue a new answer. An edited answer is kept; the new one arrives as a pending alternative (FR-24)."""
    q = _question(session, question_id)
    _require_answer(user, q)
    request_answers(session, [q])
    return q


def delete_question(session: Session, question_id: uuid.UUID, user: User) -> uuid.UUID:
    q = _question(session, question_id)
    if q.source == "common":
        raise ApiError(422, "common_question", "Common questions stay on every proposal; deactivate them in Setup instead.")
    if not user.can(Permission.QA_CONTRIBUTE):
        raise Forbidden("Your role can't remove questions.", Permission.QA_CONTRIBUTE)
    pid = q.proposal_id
    session.delete(q)
    outbox.enqueue(session, "delete", "question", [question_id])
    return pid


# ------------------------------------------------------------------ suggestions


def list_suggestions(session: Session, proposal_id: uuid.UUID) -> list[SuggestionOut]:
    proposal_service.get(session, proposal_id)
    rows = session.scalars(select(QuestionSuggestion).where(QuestionSuggestion.proposal_id == proposal_id)
                           .order_by(QuestionSuggestion.created_at.desc()))
    return [SuggestionOut.model_validate(r, from_attributes=True) for r in rows]


def start_suggest(session: Session, proposal_id: uuid.UUID, user: User) -> Job:
    proposal_service.get(session, proposal_id)
    busy = session.scalar(select(Job).where(Job.target_id == proposal_id, Job.step == SUGGEST_STEP,
                                            Job.status.in_(("queued", "running"))))
    if busy is not None:
        raise ApiError(409, "suggest_running", "Suggestions are already being prepared for this proposal.")
    return job_service.create_job(session, "suggest", target_type="proposal", target_id=proposal_id, step=SUGGEST_STEP,
                                  created_by=user.id, message="Waiting for the model")


def _suggestion(session: Session, sid: uuid.UUID) -> QuestionSuggestion:
    s = session.get(QuestionSuggestion, sid)
    if s is None:
        raise NotFound("Suggestion")
    if s.status != "suggested":
        raise ApiError(409, "suggestion_decided", "This suggestion was already accepted or rejected.")
    return s


def accept_suggestion(session: Session, sid: uuid.UUID, user: User) -> ProposalQuestion:
    s = _suggestion(session, sid)
    q = ProposalQuestion(proposal_id=s.proposal_id, source="ai_suggested", text=s.text, category=s.category,
                         owner_role=s.owner_role, guidance=None, answer_status="pending", citations=[], created_by=user.id)
    session.add(q)
    s.status = "accepted"
    session.flush()
    request_answers(session, [q])
    outbox.enqueue(session, "upsert", "question", [q.id, s.id])       # the suggestion leaves the active set
    return q


def reject_suggestion(session: Session, sid: uuid.UUID) -> QuestionSuggestion:
    s = _suggestion(session, sid)
    s.status = "rejected"
    outbox.enqueue(session, "upsert", "question", [s.id])
    return s


# ------------------------------------------------------------------ common questions (Setup, FR-27 to FR-29)


def _common(session: Session, cid: uuid.UUID) -> CommonQuestion:
    c = session.get(CommonQuestion, cid)
    if c is None:
        raise NotFound("Common question")
    return c


def create_common(session: Session, data: CommonQuestionIn, user: User) -> CommonQuestion:
    last = session.scalar(select(func.max(CommonQuestion.sort_order))) or 0
    c = CommonQuestion(text=" ".join(data.text.split()), category=data.category.strip(), owner_role=data.owner_role,
                       guidance=(data.guidance or "").strip() or None, sort_order=last + 1, active=True, created_by=user.id)
    session.add(c)
    session.flush()
    outbox.enqueue(session, "upsert", "question", [c.id])
    return c


def update_common(session: Session, cid: uuid.UUID, data: CommonQuestionUpdate) -> CommonQuestion:
    """Changes apply to proposals synced from now on; existing proposal questions keep their wording (FR-29)."""
    c = _common(session, cid)
    for k, v in data.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(c, k, " ".join(v.split()) if k == "text" else v.strip() if isinstance(v, str) else v)
    if "guidance" in data.model_fields_set and not (data.guidance or "").strip():
        c.guidance = None
    outbox.enqueue(session, "upsert", "question", [c.id])
    return c


def reorder_common(session: Session, ids: list[uuid.UUID]) -> None:
    rows = {c.id: c for c in session.scalars(select(CommonQuestion))}
    if set(ids) != set(rows):
        raise ApiError(422, "reorder_mismatch", "Send every common question id exactly once.")
    for i, cid in enumerate(ids):
        rows[cid].sort_order = i


def proposals_needing_sync(session: Session) -> int:
    """Non-archived proposals that are missing at least one active common question (for the Setup hint)."""
    active = set(session.scalars(select(CommonQuestion.id).where(CommonQuestion.active.is_(True))))
    n = 0
    for pid in session.scalars(select(Proposal.id).where(Proposal.status != "archived")):
        have = set(session.scalars(select(ProposalQuestion.common_question_id).where(ProposalQuestion.proposal_id == pid)))
        n += bool(active - have)
    return n
