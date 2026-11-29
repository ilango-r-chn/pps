"""SearchService (spec §9.1, design.md §5): one hybrid OpenSearch request + app-side rerank.

    hits = search_service.hybrid("penalty for delay", SearchScope.proposals([pid]), top_k=10)

1. Query vector from the `embed` purpose (`embed_queries`, the model's query prompt).
2. One `hybrid` query on the `rfpw-chunks` alias: BM25 `multi_match` (text, text.exact, heading^2) and
   k-NN on `embedding`, both carrying the same scope filter; fused by the `rfpw-hybrid-rrf` pipeline.
3. Highlighting on `text`; fragments are delimited with HL_START/HL_END (not HTML) so clients can render
   them safely.
4. Rerank the top RERANK_TOP fused hits with the `rerank` purpose; return the top `top_k`.

Results carry index fields only. Joining with PostgreSQL (names, labels, current status) is the caller's job.
Reads only: writes go through the outbox (CLAUDE.md).
"""

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from opensearchpy.exceptions import ConnectionError as OSConnectionError
from opensearchpy.exceptions import TransportError

from app.ai.embedders import EmbedderUnavailable, get_embedder
from app.ai.rerankers import get_reranker
from app.logs import get_logger
from app.search.client import get_client
from app.settings import get_settings

log = get_logger(__name__)

HL_START, HL_END = "\u0002", "\u0003"
SNIPPET_CHARS = 220


class SearchUnavailable(Exception):
    """OpenSearch or the query embedder can't serve the request right now (spec §13)."""

    USER_MESSAGE = "Search is temporarily unavailable, so this couldn't run. It recovers by itself; try again in a minute."


@dataclass(frozen=True)
class SearchScope:
    """What to search. Built with the class methods; every filter applies to both sub-queries."""

    owner_type: str = "proposal_document"
    proposal_ids: tuple[str, ...] = ()
    document_kinds: tuple[str, ...] = ()
    extra: tuple[tuple[str, Any], ...] = ()      # (field, value | list) term filters, e.g. case study status

    @classmethod
    def proposals(cls, proposal_ids: list[uuid.UUID], document_kinds: list[str] | None = None) -> "SearchScope":
        return cls(proposal_ids=tuple(str(p) for p in proposal_ids), document_kinds=tuple(document_kinds or ()))

    def filters(self) -> list[dict[str, Any]]:
        f: list[dict[str, Any]] = [{"term": {"owner_type": self.owner_type}}]
        if self.owner_type == "proposal_document":
            f.append({"terms": {"proposal_id": list(self.proposal_ids)}})
        if self.document_kinds:
            f.append({"terms": {"document_kind": list(self.document_kinds)}})
        for name, value in self.extra:
            f.append({"terms" if isinstance(value, list | tuple) else "term": {name: value}})
        return f


@dataclass
class SearchHit:
    chunk_id: uuid.UUID
    proposal_id: uuid.UUID | None
    document_id: uuid.UUID | None
    case_study_id: uuid.UUID | None
    document_kind: str | None
    element_type: str
    page_start: int | None
    page_end: int | None
    heading: str
    text: str
    highlights: list[str] = field(default_factory=list)
    fused_rank: int = 0
    score: float = 0.0          # rerank score 0–1 (or 0 when rerank=False)


class OpenSearchSearchService:
    def hybrid(self, query: str, scope: SearchScope, *, top_k: int | None = None,
               rerank: bool = True) -> list[SearchHit]:
        s = get_settings()
        top_k = top_k or s.search_top_k
        query = " ".join(query.split())
        if not query:
            return []
        if scope.owner_type == "proposal_document" and not scope.proposal_ids:
            return []
        started = time.monotonic()
        try:
            vector = get_embedder().embed_queries([query])[0].tolist()
        except EmbedderUnavailable as exc:
            raise SearchUnavailable(str(exc)) from exc
        t_embed = time.monotonic()

        filters = scope.filters()
        body = {
            "size": max(s.rerank_top, top_k),
            "_source": {"excludes": ["embedding"]},
            "query": {"hybrid": {"queries": [
                {"bool": {"must": {"multi_match": {"query": query, "type": "best_fields",
                                                   "fields": ["text", "text.exact", "heading^2"]}},
                          "filter": filters}},
                {"knn": {"embedding": {"vector": vector, "k": s.search_candidates,
                                       "filter": {"bool": {"filter": filters}}}}},
            ]}},
            "highlight": {"pre_tags": [HL_START], "post_tags": [HL_END],
                          "fields": {"text": {"fragment_size": SNIPPET_CHARS, "number_of_fragments": 2}}},
        }
        try:
            resp = get_client().search(index=s.alias("chunks"), body=body,
                                       params={"search_pipeline": s.search_pipeline})
        except (OSConnectionError, TransportError) as exc:
            raise SearchUnavailable(f"OpenSearch: {exc}") from exc
        t_search = time.monotonic()

        hits, seen = [], set()
        for i, h in enumerate(resp["hits"]["hits"]):
            hit = self._hit(h, i)
            key = (hit.document_id, " ".join(hit.text.split())[:400])   # overlapping chunks can repeat a passage
            if key not in seen:
                seen.add(key)
                hits.append(hit)
        if rerank and hits:
            scores = get_reranker().rerank(query, [f"{h.heading}\n{h.text}" if h.heading else h.text for h in hits])
            for h, sc in zip(hits, scores, strict=True):
                h.score = sc
            hits.sort(key=lambda h: (-h.score, h.fused_rank))
        log.info("search.hybrid", owner_type=scope.owner_type, proposals=len(scope.proposal_ids), candidates=len(hits),
                 embed_ms=int((t_embed - started) * 1000), search_ms=int((t_search - t_embed) * 1000),
                 rerank_ms=int((time.monotonic() - t_search) * 1000))
        return hits[:top_k]

    @staticmethod
    def _hit(h: dict[str, Any], rank: int) -> SearchHit:
        src = h["_source"]
        uid = lambda k: uuid.UUID(src[k]) if src.get(k) else None  # noqa: E731
        return SearchHit(
            chunk_id=uuid.UUID(src.get("chunk_id") or h["_id"]), proposal_id=uid("proposal_id"),
            document_id=uid("document_id"), case_study_id=uid("case_study_id"),
            document_kind=src.get("document_kind"), element_type=src.get("element_type") or "text",
            page_start=src.get("page_start"), page_end=src.get("page_end"), heading=src.get("heading") or "",
            text=src.get("text") or "", highlights=list((h.get("highlight") or {}).get("text") or []), fused_rank=rank)


    # ------------------------------------------------------------------ question duplicates (spec §8.2–8.3)

    @staticmethod
    def embed_for_similarity(texts: list[str]):
        """L2-normalised document embeddings (numpy, n × dim), for comparing questions not yet in the index."""
        try:
            return get_embedder().embed_documents([" ".join(t.split()) for t in texts])
        except EmbedderUnavailable as exc:
            raise SearchUnavailable(str(exc)) from exc

    def similar_questions(self, text: str, proposal_id: uuid.UUID | None, *, k: int = 5,
                          exclude_refs: set[str] | None = None) -> list["QuestionMatch"]:
        """Questions closest in meaning to `text`, with cosine similarity: active common questions, plus this
        proposal's questions and its pending suggestions when a proposal is given. The probe is embedded as a
        document, like the indexed questions, so the comparison is symmetric."""
        text = " ".join(text.split())
        if not text:
            return []
        try:
            vector = get_embedder().embed_documents([text])[0].tolist()
        except EmbedderUnavailable as exc:
            raise SearchUnavailable(str(exc)) from exc
        scope: list[dict[str, Any]] = [{"bool": {"filter": [{"term": {"ref_type": "common"}}, {"term": {"active": True}}]}}]
        if proposal_id is not None:
            scope.append({"bool": {"filter": [{"term": {"proposal_id": str(proposal_id)}}, {"term": {"active": True}}]}})
        flt = {"bool": {"should": scope, "minimum_should_match": 1,
                        "must_not": [{"ids": {"values": sorted(exclude_refs)}}] if exclude_refs else []}}
        body = {"size": k, "_source": {"excludes": ["embedding"]},
                "query": {"knn": {"embedding": {"vector": vector, "k": max(k, 10), "filter": flt}}}}
        try:
            resp = get_client().search(index=get_settings().alias("questions"), body=body)
        except (OSConnectionError, TransportError) as exc:
            raise SearchUnavailable(f"OpenSearch: {exc}") from exc
        out = []
        for h in resp["hits"]["hits"]:
            src = h["_source"]
            out.append(QuestionMatch(ref=src["question_ref"], ref_type=src["ref_type"], text=src.get("text") or "",
                                     similarity=round(innerproduct_to_cosine(h["_score"]), 4)))
        return out


def innerproduct_to_cosine(score: float) -> float:
    """OpenSearch (faiss, innerproduct) scores are 1 + ip for ip ≥ 0 and 1 / (1 − ip) for ip < 0. Vectors are
    L2-normalised, so the inner product is the cosine similarity."""
    return score - 1.0 if score >= 1.0 else 1.0 - 1.0 / score


@dataclass
class QuestionMatch:
    ref: str              # question / suggestion id
    ref_type: str         # common | proposal | suggestion
    text: str
    similarity: float     # cosine, 0–1 for related texts


search_service = OpenSearchSearchService()


def warm_up() -> None:
    """Load the query embedder and reranker once at API start, so the first search isn't slow."""
    started = time.monotonic()
    try:
        get_embedder().embed_queries(["warm up"])
        get_reranker().rerank("warm up", ["warm up"])
        log.info("search.warmed_up", seconds=round(time.monotonic() - started, 1))
    except Exception as exc:  # not fatal: the first search loads them instead
        log.warning("search.warm_up_failed", error=str(exc)[:300])
