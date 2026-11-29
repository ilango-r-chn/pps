"""AI question suggestions with duplicate filtering (spec §8.2). No FastAPI or Celery imports.

The `suggest` purpose proposes up to QA_SUGGEST_MAX questions from the scope (summary + in-scope items) and the
document outline, told which questions already exist. Each suggestion is then checked against active common
questions, this proposal's questions and pending suggestions: similarity ≥ QA_DUP_HIGH → auto_duplicate; between
QA_DUP_LOW and QA_DUP_HIGH the `fast` purpose judges "same intent?"; otherwise it is suggested. Against
another suggestion from the same run, the judge decides from QA_DUP_LOW up (shared phrasing inflates similarity).
"""

import uuid
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select

from app.ai.errors import StructuredOutputError
from app.ai.gateway import gateway
from app.ai.prompts import ChunkRef, render
from app.db.models import Chunk, CommonQuestion, ProposalQuestion, QuestionSuggestion
from app.db.session import session_scope
from app.search import outbox
from app.search.service import QuestionMatch, search_service
from app.services import sections as sections_service
from app.settings import get_settings

OUTLINE_LINES = 300


class SuggestionLLM(BaseModel):
    text: str = Field(description="The question, ≤ 25 words, specific to this RFP", json_schema_extra={"maxLength": 220})
    category: str = Field(description="Short topic, e.g. Delivery, Technical, Commercial, Compliance, Staffing, Risk",
                          json_schema_extra={"maxLength": 40})
    owner_role: Literal["bid_team", "delivery", "practice"]
    reason: str = Field(description="One line: why the answer matters for the bid", json_schema_extra={"maxLength": 200})


class SuggestionsLLM(BaseModel):
    suggestions: list[SuggestionLLM] = Field(json_schema_extra={"maxItems": 10})


class SameIntent(BaseModel):
    same: bool


def _inputs(proposal_id: uuid.UUID) -> tuple[list[ChunkRef], list[str]]:
    """Scope (summary + items) and the document outline as data blocks; existing question texts."""
    with session_scope() as s:
        eff, _, _ = sections_service.effective(s, proposal_id, "requirements")
        rows = s.execute(select(Chunk.heading_path).where(Chunk.proposal_id == proposal_id, Chunk.owner_type == "proposal_document")
                         .order_by(Chunk.document_id, Chunk.ordinal)).all()
        existing = [t for (t,) in s.execute(select(CommonQuestion.text).where(CommonQuestion.active.is_(True)))]
        existing += [t for (t,) in s.execute(select(ProposalQuestion.text).where(ProposalQuestion.proposal_id == proposal_id))]
        existing += [t for (t,) in s.execute(select(QuestionSuggestion.text).where(
            QuestionSuggestion.proposal_id == proposal_id, QuestionSuggestion.status == "suggested"))]
    outline, seen = [], set()
    for (path,) in rows:
        line = " › ".join(p for p in (path or []) if p)
        if line and line not in seen:
            seen.add(line)
            outline.append(line)
    scope_lines = [((eff.get("summary") or {}).get("value") or "").strip()]
    scope_lines += [f"- {it.get('text')}" for it in eff.get("items") or [] if it.get("text")]
    chunks = []
    if any(scope_lines):
        chunks.append(ChunkRef(doc_ref="SCOPE", text="\n".join(x for x in scope_lines if x), heading="Scope of work (extracted)"))
    if outline:
        chunks.append(ChunkRef(doc_ref="OUTLINE", text="\n".join(outline[:OUTLINE_LINES]), heading="Document outline"))
    return chunks, existing


def _judge_same(a: str, b: str) -> bool:
    try:
        return gateway.complete_structured("fast", render("same_intent.md.j2", a=a, b=b).text, SameIntent).same
    except StructuredOutputError:
        return True          # can't tell: treat as a duplicate rather than show a likely repeat


def suggest(proposal_id: uuid.UUID, run_id: uuid.UUID, progress: Callable[[int, str], None]) -> tuple[int, int]:
    """Create suggestion rows for one run. Returns (suggested, auto_duplicate)."""
    cfg = get_settings()
    progress(5, "Reading the scope and document outline")
    chunks, existing = _inputs(proposal_id)
    if not chunks:
        raise RuntimeError("Nothing to suggest from yet: the proposal has no indexed documents or extracted scope.")
    progress(15, "Asking the model for questions")
    prompt = render("suggest_questions.md.j2", max_items=cfg.qa_suggest_max, existing=existing, chunks=chunks).text
    out = gateway.complete_structured("suggest", prompt, SuggestionsLLM)
    items = [s for s in out.suggestions if s.text.strip()][: cfg.qa_suggest_max]
    kept_texts: list[tuple[str, str]] = []           # (suggestion id, text) accepted earlier in this run
    suggested = dup = 0
    for i, item in enumerate(items):
        progress(20 + int(75 * i / max(len(items), 1)), f"Checking suggestion {i + 1} of {len(items)} for duplicates")
        text = " ".join(item.text.split())
        matches = search_service.similar_questions(text, proposal_id, k=5)
        best: QuestionMatch | None = matches[0] if matches else None
        local = _closest_local(text, kept_texts)       # this run's suggestions aren't in the index yet
        if local and (best is None or local.similarity > best.similarity):
            best = local
        status = "suggested"
        if best and best.ref_type == "suggestion" and best is local:
            # Suggestions from one run often share a template ("What are the specific requirements for X?"), which
            # lifts similarity above QA_DUP_HIGH for different subjects: within a run, always ask the judge.
            if best.similarity >= cfg.qa_dup_low and _judge_same(text, best.text):
                status = "auto_duplicate"
        elif best and best.similarity >= cfg.qa_dup_high:
            status = "auto_duplicate"
        elif best and best.similarity >= cfg.qa_dup_low and _judge_same(text, best.text):
            status = "auto_duplicate"
        with session_scope() as s:
            row = QuestionSuggestion(proposal_id=proposal_id, text=text, category=item.category.strip() or "General",
                                     owner_role=item.owner_role, reason=item.reason.strip() or None, status=status,
                                     duplicate_of_ref=best.ref if status == "auto_duplicate" and best else None,
                                     duplicate_of_text=best.text if status == "auto_duplicate" and best else None,
                                     similarity=best.similarity if best else None, run_id=run_id)
            s.add(row)
            s.flush()
            if status == "suggested":
                outbox.enqueue(s, "upsert", "question", [row.id])
                kept_texts.append((str(row.id), text))
                suggested += 1
            else:
                dup += 1
    return suggested, dup


def _closest_local(text: str, kept: list[tuple[str, str]]) -> QuestionMatch | None:
    """Cosine similarity against suggestions kept earlier in this run (not yet in the index)."""
    if not kept:
        return None
    vecs = search_service.embed_for_similarity([text] + [t for _, t in kept])
    sims = vecs[1:] @ vecs[0]
    i = int(sims.argmax())
    return QuestionMatch(ref=kept[i][0], ref_type="suggestion", text=kept[i][1], similarity=round(float(sims[i]), 4))
