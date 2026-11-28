"""Outbox drain: load current rows from PostgreSQL → embed → bulk index (design.md §6).

- Rows are locked with FOR UPDATE SKIP LOCKED, so several drains can run safely.
- Rows for one entity are collapsed in created_at order: a later delete wins over an earlier upsert.
- OpenSearch `_id` = chunk / question id, so replays are harmless.
- Failures keep the rows with `last_error` and exponential backoff; nothing is lost if OpenSearch is down.
"""

import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from opensearchpy import helpers
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embedders import EmbedderUnavailable, get_embedder
from app.db.base import utcnow
from app.db.models import (
    CaseStudy,
    Chunk,
    CommonQuestion,
    EmbeddingSpace,
    ProposalDocument,
    ProposalQuestion,
    QuestionSuggestion,
    SearchOutbox,
)
from app.db.session import session_scope
from app.logs import get_logger
from app.search.client import get_client
from app.search.spaces import active_space, building_space
from app.settings import get_settings

log = get_logger(__name__)
MAX_BACKOFF_S = 600


@dataclass
class _Work:
    """Collapsed work for one target space."""

    space: EmbeddingSpace
    upsert: dict[str, set[uuid.UUID]] = field(default_factory=lambda: {"chunk": set(), "question": set()})
    delete: dict[str, set[uuid.UUID]] = field(default_factory=lambda: {"chunk": set(), "question": set()})
    case_status: set[uuid.UUID] = field(default_factory=set)
    case_delete: set[uuid.UUID] = field(default_factory=set)


# ------------------------------------------------------------------ document builders


def effective_card(cs: CaseStudy) -> dict[str, Any]:
    card = dict(cs.card or {})
    card.update(cs.card_overrides or {})
    return card


def case_study_fields(cs: CaseStudy) -> dict[str, Any]:
    card = effective_card(cs)
    return {
        "status": "active" if cs.status == "active" else "archived",
        "service_categories": card.get("service_categories") or [],
        "industry": card.get("industry"),
        "country": card.get("country"),
        "year": card.get("year") or cs.year,
    }


def chunk_docs(session: Session, ids: set[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:
    chunks = session.scalars(select(Chunk).where(Chunk.id.in_(ids))).all()
    doc_ids = {c.document_id for c in chunks if c.owner_type == "proposal_document" and c.document_id}
    kinds = dict(session.execute(
        select(ProposalDocument.id, ProposalDocument.kind).where(ProposalDocument.id.in_(doc_ids))
    ).all()) if doc_ids else {}
    cs_ids = {c.owner_id for c in chunks if c.owner_type == "case_study"}
    cases = {c.id: c for c in session.scalars(select(CaseStudy).where(CaseStudy.id.in_(cs_ids)))} if cs_ids else {}

    out: dict[uuid.UUID, dict[str, Any]] = {}
    for c in chunks:
        doc: dict[str, Any] = {
            "chunk_id": str(c.id), "owner_type": c.owner_type, "owner_id": str(c.owner_id),
            "proposal_id": str(c.proposal_id) if c.proposal_id else None,
            "document_id": str(c.document_id) if c.document_id else None,
            "element_type": c.element_type, "page_start": c.page_start, "page_end": c.page_end,
            "ordinal": c.ordinal, "heading": " > ".join(c.heading_path or []), "text": c.text,
            "status": "active",
        }
        if c.owner_type == "proposal_document":
            doc["document_kind"] = kinds.get(c.document_id)
        elif (cs := cases.get(c.owner_id)) is not None:
            doc["case_study_id"] = str(cs.id)
            doc.update(case_study_fields(cs))
        out[c.id] = doc
    return out


def question_docs(session: Session, ids: set[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:
    out: dict[uuid.UUID, dict[str, Any]] = {}
    for q in session.scalars(select(CommonQuestion).where(CommonQuestion.id.in_(ids))):
        out[q.id] = {"question_ref": str(q.id), "ref_type": "common", "proposal_id": None,
                     "active": q.active, "text": q.text}
    for q in session.scalars(select(ProposalQuestion).where(ProposalQuestion.id.in_(ids))):
        out[q.id] = {"question_ref": str(q.id), "ref_type": "proposal", "proposal_id": str(q.proposal_id),
                     "active": True, "text": q.text}
    for s in session.scalars(select(QuestionSuggestion).where(QuestionSuggestion.id.in_(ids))):
        out[s.id] = {"question_ref": str(s.id), "ref_type": "suggestion", "proposal_id": str(s.proposal_id),
                     "active": s.status == "suggested", "text": s.text}
    return out


def embed_text(entity_type: str, doc: dict[str, Any]) -> str:
    if entity_type == "chunk" and doc.get("heading"):
        return f"{doc['heading']}\n\n{doc['text']}"
    return doc["text"]


# ------------------------------------------------------------------ drain


def _targets(row: SearchOutbox, active: EmbeddingSpace | None, building: EmbeddingSpace | None):
    if row.target in ("active", "both") and active is not None:
        yield active
    if row.target in ("building", "both") and building is not None:
        yield building


def _collapse(rows: list[SearchOutbox], active, building) -> dict[uuid.UUID, _Work]:
    """Last op per (space, entity) wins; upsert after delete re-creates."""
    latest: dict[tuple[uuid.UUID, str, uuid.UUID], str] = {}
    spaces: dict[uuid.UUID, EmbeddingSpace] = {}
    for r in rows:  # already ordered by created_at
        for sp in _targets(r, active, building):
            spaces[sp.id] = sp
            key = (sp.id, r.entity_type, r.entity_id)
            prev = latest.get(key)
            # update_status never downgrades a pending upsert (upsert reloads status anyway).
            if r.op == "update_status" and prev == "upsert":
                continue
            latest[key] = r.op
    work = {sid: _Work(space=sp) for sid, sp in spaces.items()}
    for (sid, etype, eid), op in latest.items():
        w = work[sid]
        if etype == "case_study":
            (w.case_delete if op == "delete" else w.case_status).add(eid)
        elif op == "delete":
            w.delete[etype].add(eid)
        else:
            w.upsert[etype].add(eid)
    return work


def _apply(session: Session, w: _Work, building_exists: bool = False) -> None:
    client = get_client()
    index = {"chunk": w.space.chunks_index, "question": w.space.questions_index}
    actions: list[dict[str, Any]] = []

    loaded: dict[str, dict[uuid.UUID, dict[str, Any]]] = {
        "chunk": chunk_docs(session, w.upsert["chunk"]) if w.upsert["chunk"] else {},
        "question": question_docs(session, w.upsert["question"]) if w.upsert["question"] else {},
    }
    for etype in ("chunk", "question"):
        # Entities gone from PostgreSQL are deleted from the index.
        missing = w.upsert[etype] - set(loaded[etype])
        w.delete[etype] |= missing
        docs = loaded[etype]
        if docs:
            try:
                embedder = get_embedder(w.space.name)
            except EmbedderUnavailable:
                if w.space.status == "active" and building_exists:
                    # The old model is gone from models.yaml while the new space builds: the new space
                    # gets this content; the old index misses it until the alias swap retires it.
                    log.info("search.skip_old_space", space=w.space.name, entity=etype, count=len(docs))
                    continue
                raise
            ids = list(docs)
            vectors = embedder.embed_documents([embed_text(etype, docs[i]) for i in ids])
            for i, vec in zip(ids, vectors, strict=True):
                body = {k: v for k, v in docs[i].items() if v is not None}
                body["embedding"] = [float(x) for x in vec]
                actions.append({"_op_type": "index", "_index": index[etype], "_id": str(i), "_source": body})
        for eid in w.delete[etype]:
            actions.append({"_op_type": "delete", "_index": index[etype], "_id": str(eid)})

    if actions:
        _, errors = helpers.bulk(client, actions, raise_on_error=False, raise_on_exception=True, refresh=False)
        real = [e for e in errors if list(e.values())[0].get("status") != 404]  # deleting a missing doc is fine
        if real:
            raise RuntimeError(f"Bulk indexing errors: {str(real[:3])[:800]}")

    for cs_id in w.case_delete:
        client.delete_by_query(index=w.space.chunks_index, body={"query": {"term": {"owner_id": str(cs_id)}}},
                               conflicts="proceed", refresh=True)
    if w.case_status:
        cases = session.scalars(select(CaseStudy).where(CaseStudy.id.in_(w.case_status))).all()
        for cs in cases:
            fields = case_study_fields(cs)
            client.update_by_query(
                index=w.space.chunks_index, conflicts="proceed", refresh=True,
                body={"query": {"term": {"owner_id": str(cs.id)}},
                      "script": {"lang": "painless", "params": fields,
                                 "source": "for (e in params.entrySet()) { ctx._source[e.getKey()] = e.getValue(); }"}},
            )


def drain(batch_size: int | None = None) -> int:
    """Process up to `batch_size` outbox rows. Returns the number of rows processed."""
    batch_size = batch_size or get_settings().outbox_batch_size
    with session_scope() as session:
        now = utcnow()
        rows = session.scalars(
            select(SearchOutbox)
            .where(SearchOutbox.processed_at.is_(None))
            .where((SearchOutbox.next_attempt_at.is_(None)) | (SearchOutbox.next_attempt_at <= now))
            .order_by(SearchOutbox.created_at)
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        ).all()
        if not rows:
            return 0
        active, building = active_space(session), building_space(session)
        try:
            for w in _collapse(rows, active, building).values():
                _apply(session, w, building_exists=building is not None)
        except Exception as exc:  # keep rows, back off, surface error in Setup → AI models
            msg = f"{type(exc).__name__}: {exc}"[:2000]
            for r in rows:
                r.attempts += 1
                r.last_error = msg
                r.next_attempt_at = now + timedelta(seconds=min(5 * 2 ** min(r.attempts, 10), MAX_BACKOFF_S))
            level = log.info if isinstance(exc, EmbedderUnavailable) else log.warning
            level("search.outbox_drain_failed", rows=len(rows), error=msg)
            return 0
        for r in rows:
            r.processed_at = now
            r.last_error = None
        log.info("search.outbox_drained", rows=len(rows))
        return len(rows)


def drain_all(max_rounds: int = 100) -> int:
    total = 0
    for _ in range(max_rounds):
        n = drain()
        if n == 0:
            break
        total += n
    return total
