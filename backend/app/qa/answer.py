"""Answer one Q&A question from the proposal's documents (spec §8.1). No FastAPI or Celery imports.

Query = question text + guidance → hybrid search over the proposal's chunks (top 30 → rerank) → the best 8 within
the `answer` budget → `answer` purpose → citations mapped to documents and verified against page text.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select

from app.ai.gateway import gateway
from app.ai.prompts import ChunkRef, render
from app.db.models import ProposalDocument
from app.db.session import session_scope
from app.extraction import citations as cit
from app.schemas.extraction.common import AnswerLLM, Citation
from app.search.service import SearchScope, search_service

CANDIDATES = 30      # spec §8.1: top 30 → rerank
PASSAGES = 8         # keep the top 8 within the `answer` budget


@dataclass
class AnswerResult:
    status: str                    # answered | partial | not_found
    text: str
    citations: list[Citation]
    model_id: str


def answer_question(proposal_id: uuid.UUID, question: str, guidance: str | None) -> AnswerResult:
    """Raises SearchUnavailable / AIUnavailable / StructuredOutputError; the caller records failures."""
    query = f"{question}\n{guidance}" if guidance else question
    hits = search_service.hybrid(query, SearchScope.proposals([proposal_id]), top_k=CANDIDATES)
    with session_scope() as s:
        kinds = dict(s.execute(select(ProposalDocument.id, ProposalDocument.kind)
                               .where(ProposalDocument.proposal_id == proposal_id)).all())
    hits = [h for h in hits if h.document_id in kinds][:PASSAGES]   # documents removed since indexing drop out
    model_id = gateway.info("answer").model_id
    if not hits:
        return AnswerResult("not_found", "", [], model_id)

    budget = gateway.budget("answer") or 6000
    refs: dict[uuid.UUID, str] = {}
    chunks, used = [], 0
    for h in hits:
        cost = len(h.text) // 4 + 40
        if chunks and used + cost > budget:
            break
        ref = refs.setdefault(h.document_id, f"D{len(refs) + 1}")  # type: ignore[arg-type]
        chunks.append(ChunkRef(doc_ref=ref, text=h.text, page_start=h.page_start, page_end=h.page_end,
                               heading=h.heading or None, doc_kind=kinds.get(h.document_id)))  # type: ignore[arg-type]
        used += cost

    prompt = render("answer.md.j2", question=question, guidance=guidance, chunks=chunks).text
    out = gateway.complete_structured("answer", prompt, AnswerLLM)
    with session_scope() as s:
        mapped = cit.verify(s, cit.map_llm_citations(out.citations, {r: d for d, r in refs.items()}))
    status, text = out.status, out.answer.strip()
    if status != "not_found" and not text:
        status = "not_found"
    if status == "not_found":
        text, mapped = "", []
    return AnswerResult(status, text, mapped, model_id)
