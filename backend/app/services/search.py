"""Proposal and global search, and Ask mode (spec §9.1–9.2). No FastAPI or Celery imports.

Search reads go through SearchService; this module scopes the request, joins hits with PostgreSQL
(names, labels, archived proposals dropped) and, in Ask mode, answers from the top passages with the
`answer` purpose. Citations are mapped from prompt refs to documents and verified against page text.
"""

import time
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.errors import AIUnavailable, StructuredOutputError
from app.ai.gateway import gateway
from app.ai.prompts import ChunkRef, render
from app.db.models import Proposal, ProposalDocument
from app.errors import ApiError, NotFound
from app.extraction import citations as cit
from app.schemas.api.search import AnswerOut, CitationOut, PassageOut, SearchRequest, SearchResponse
from app.schemas.extraction.common import AnswerLLM, Citation
from app.search.service import SearchHit, SearchScope, SearchUnavailable, search_service
from app.services.documents import doc_labels
from app.settings import get_settings

ASK_PASSAGES = 8               # spec §9.2: top 8 go to the `answer` purpose
DISPLAY_CHARS = 1200


@dataclass
class _DocInfo:
    document_id: uuid.UUID
    proposal_id: uuid.UUID
    proposal_name: str
    label: str
    filename: str
    kind: str


def _unavailable(exc: Exception) -> ApiError:
    return ApiError(503, "search_unavailable", "Search is temporarily unavailable. Please try again in a minute.",
                    {"reason": str(exc)[:300]})


def _scope(session: Session, req: SearchRequest) -> SearchScope:
    kinds = list(req.filters.document_kinds)
    if req.scope == "proposal":
        if req.proposal_id is None:
            raise ApiError(422, "proposal_required", "Choose a proposal to search in.")
        if session.get(Proposal, req.proposal_id) is None:
            raise NotFound("Proposal")
        return SearchScope.proposals([req.proposal_id], kinds)
    ids = session.scalars(select(Proposal.id).where(Proposal.status != "archived")).all()
    return SearchScope.proposals(list(ids), kinds)


def doc_infos(session: Session, document_ids: set[uuid.UUID]) -> dict[uuid.UUID, _DocInfo]:
    """Current document facts for display; documents removed since indexing are simply absent."""
    if not document_ids:
        return {}
    rows = session.execute(
        select(ProposalDocument, Proposal.name).join(Proposal, Proposal.id == ProposalDocument.proposal_id)
        .where(ProposalDocument.id.in_(document_ids), Proposal.status != "archived")).all()
    labels: dict[uuid.UUID, dict[uuid.UUID, str]] = {}
    out = {}
    for doc, pname in rows:
        if doc.proposal_id not in labels:
            labels[doc.proposal_id] = doc_labels(session, doc.proposal_id)
        out[doc.id] = _DocInfo(doc.id, doc.proposal_id, pname, labels[doc.proposal_id].get(doc.id, "D?"),
                               doc.filename, doc.kind)
    return out


def citation_out(c: Citation, docs: dict[uuid.UUID, _DocInfo]) -> CitationOut | None:
    d = docs.get(c.document_id)
    if d is None:
        return None
    return CitationOut(document_id=c.document_id, document_label=d.label, filename=d.filename,
                       proposal_id=d.proposal_id, page=c.page, quote=c.quote, verified=c.verified)


def _passage(h: SearchHit, d: _DocInfo) -> PassageOut:
    text = h.text if len(h.text) <= DISPLAY_CHARS else h.text[:DISPLAY_CHARS].rsplit(" ", 1)[0] + " …"
    return PassageOut(chunk_id=h.chunk_id, proposal_id=d.proposal_id, proposal_name=d.proposal_name,
                      document_id=d.document_id, document_label=d.label, filename=d.filename,
                      document_kind=d.kind, page_start=h.page_start, page_end=h.page_end, heading=h.heading,
                      text=text, highlights=h.highlights, score=round(h.score, 4))


def _ask(session: Session, question: str, hits: list[SearchHit], docs: dict[uuid.UUID, _DocInfo]) -> AnswerOut:
    budget = gateway.budget("answer") or 6000
    refs: dict[uuid.UUID, str] = {}
    chunks, used = [], 0
    for h in hits[:ASK_PASSAGES]:
        cost = len(h.text) // 4 + 40
        if chunks and used + cost > budget:
            break
        d = docs[h.document_id]  # type: ignore[index]
        ref = refs.setdefault(d.document_id, f"D{len(refs) + 1}")
        chunks.append(ChunkRef(doc_ref=ref, text=h.text, page_start=h.page_start, page_end=h.page_end,
                               heading=h.heading or None, doc_kind=d.kind))
        used += cost
    if not chunks:
        return AnswerOut(status="not_found", answer="", citations=[], model_id=gateway.info("answer").model_id)

    prompt = render("answer.md.j2", question=question, guidance=None, chunks=chunks).text
    try:
        out = gateway.complete_structured("answer", prompt, AnswerLLM)
    except AIUnavailable as exc:
        raise ApiError(503, "ai_unavailable", "The answering model isn't reachable right now. Passages are still "
                       "shown; try Ask again in a minute.", {"reason": str(exc)[:300]}) from exc
    except StructuredOutputError as exc:
        raise ApiError(502, "answer_failed", "The model returned an unusable answer twice. Try rephrasing the "
                       "question.", {"reason": exc.args[0] if exc.args else ""}) from exc

    mapped = cit.verify(session, cit.map_llm_citations(out.citations, {r: d for d, r in refs.items()}))
    cites = [c for c in (citation_out(c, docs) for c in mapped) if c is not None]
    status, answer = out.status, out.answer.strip()
    if status != "not_found" and not answer:
        status = "not_found"
    if status == "not_found":
        answer, cites = "", []
    return AnswerOut(status=status, answer=answer, citations=cites, model_id=gateway.info("answer").model_id)


def search(session: Session, req: SearchRequest) -> SearchResponse:
    started = time.monotonic()
    scope = _scope(session, req)
    top_k = req.top_k or get_settings().search_top_k
    try:
        hits = search_service.hybrid(req.query, scope, top_k=max(top_k, ASK_PASSAGES if req.mode == "ask" else 0))
    except SearchUnavailable as exc:
        raise _unavailable(exc) from exc

    docs = doc_infos(session, {h.document_id for h in hits if h.document_id})
    hits = [h for h in hits if h.document_id in docs]          # drop stale index entries
    answer = _ask(session, req.query, hits, docs) if req.mode == "ask" else None
    return SearchResponse(query=req.query, scope=req.scope, mode=req.mode,
                          passages=[_passage(h, docs[h.document_id]) for h in hits[:top_k]],  # type: ignore[index]
                          answer=answer, took_ms=int((time.monotonic() - started) * 1000))
