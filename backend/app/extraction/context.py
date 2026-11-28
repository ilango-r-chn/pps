"""Context assembly per group (spec §7.2).

1. Candidates: hybrid search for every hint query (no rerank) + chunks whose heading path contains a heading
   keyword + the first pages of each main document (or the first uploaded document when none is `main`).
   All of the proposal's documents are searched: kind only boosts (never filters).
2. Rerank all candidates with the group's main query (in slices the reranker accepts).
3. Batch 1 = the best chunks up to the call budget. A second "map" batch is added only when strong
   candidates overflow (score ≥ OVERFLOW_MIN), up to EXTRACT_MAX_BATCHES. Each batch is ordered by document
   sequence, then page, and wrapped as <chunk> blocks by the prompt.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, defer

from app.ai.gateway import gateway
from app.ai.prompts import ChunkRef
from app.ai.rerankers import get_reranker
from app.db.models import Chunk, ProposalDocument
from app.extraction.groups import Group
from app.logs import get_logger
from app.search.service import SearchScope, search_service
from app.settings import get_settings

log = get_logger(__name__)

FIRST_PAGES = 3
HINT_TOP_K = 15
HEADING_LIMIT = 40
OVERFLOW_MIN = 0.5          # second batch only for chunks the reranker rates clearly relevant
MIN_SCORE = 0.02            # below this a chunk is noise (sigmoid scores); pinned chunks are kept anyway
KIND_BOOST = 1.25
RERANK_SLICE = 30


@dataclass
class DocMeta:
    id: uuid.UUID
    label: str              # D1… (upload order)
    kind: str
    sequence: int


@dataclass
class Candidate:
    chunk: Chunk            # read only: never modify (it is attached to the session)
    score: float = 0.0
    pinned: bool = False
    text: str = ""          # the text sent to the model (trimmed when a chunk alone exceeds the budget)

    def __post_init__(self) -> None:
        self.text = self.text or self.chunk.text

    @property
    def tokens(self) -> int:
        return len(self.text) // 4 + 30   # + tag overhead


def documents(session: Session, proposal_id: uuid.UUID) -> dict[uuid.UUID, DocMeta]:
    docs = session.scalars(select(ProposalDocument).where(ProposalDocument.proposal_id == proposal_id)
                           .order_by(ProposalDocument.sequence, ProposalDocument.created_at)).all()
    return {d.id: DocMeta(d.id, f"D{i + 1}", d.kind, d.sequence) for i, d in enumerate(docs)}


def call_budget() -> int:
    return min(gateway.budget("extract") or 6000, get_settings().extract_call_tokens)


def _first_page_docs(docs: dict[uuid.UUID, DocMeta]) -> list[uuid.UUID]:
    mains = [d.id for d in docs.values() if d.kind == "main"]
    return mains or [min(docs.values(), key=lambda d: d.sequence).id] if docs else []


def candidates(session: Session, proposal_id: uuid.UUID, group: Group,
               docs: dict[uuid.UUID, DocMeta]) -> list[Candidate]:
    found: dict[uuid.UUID, Candidate] = {}
    base = (select(Chunk).options(defer(Chunk.table_cells))   # cell grids can be large; not needed here
            .where(Chunk.proposal_id == proposal_id, Chunk.owner_type == "proposal_document"))
    if group.tables_only:
        base = base.where(Chunk.element_type == "table")

    # 1a. hybrid search per hint query (index read; rerank happens once below)
    ids: list[uuid.UUID] = []
    scope = SearchScope.proposals([proposal_id])
    for q in group.queries:
        ids += [h.chunk_id for h in search_service.hybrid(q, scope, top_k=HINT_TOP_K, rerank=False)]
    if ids:
        for c in session.scalars(base.where(Chunk.id.in_(set(ids)))):
            found[c.id] = Candidate(c)

    # 1b. heading keywords
    if group.headings:
        heading = func.lower(func.array_to_string(Chunk.heading_path, " > "))
        rows = session.scalars(base.where(or_(*[heading.contains(k.lower()) for k in group.headings]))
                               .order_by(Chunk.document_id, Chunk.ordinal).limit(HEADING_LIMIT * 3)).all()
        for c in rows[: HEADING_LIMIT * 3]:
            found.setdefault(c.id, Candidate(c))

    # 1c. first pages of the main document(s): pinned, they hold fact sheets and NITs
    if group.first_pages:
        for c in session.scalars(base.where(Chunk.document_id.in_(_first_page_docs(docs)),
                                            Chunk.page_start <= FIRST_PAGES)):
            found[c.id] = Candidate(c, pinned=True)
    return list(found.values())


def rank(group: Group, cands: list[Candidate], docs: dict[uuid.UUID, DocMeta]) -> list[Candidate]:
    if not cands:
        return []
    reranker = get_reranker()
    for i in range(0, len(cands), RERANK_SLICE):
        part = cands[i:i + RERANK_SLICE]
        texts = [(" > ".join(c.chunk.heading_path or []) + "\n" + c.chunk.text)[:2500] for c in part]
        # Best of the first two hint queries: a group often covers two topics (e.g. client and dates).
        scores = [reranker.rerank(q, texts) for q in group.queries[:2]]
        for j, c in enumerate(part):
            meta = docs.get(c.chunk.document_id)  # type: ignore[arg-type]
            boost = KIND_BOOST if meta and meta.kind in group.boost_kinds else 1.0
            c.score = max(s[j] for s in scores) * boost
    return sorted(cands, key=lambda c: (not c.pinned, -c.score))


def batches(ranked: list[Candidate], docs: dict[uuid.UUID, DocMeta]) -> list[list[Candidate]]:
    """Fill batch 1 to the budget; add map batches only for strong overflow (spec §7.2 step 4)."""
    budget, max_batches = call_budget(), get_settings().extract_max_batches
    pinned_cap = budget // 3                      # first pages never crowd out the targeted passages
    out: list[list[Candidate]] = [[]]
    used, pinned_used = [0], 0
    for c in ranked:
        if c.pinned:
            if pinned_used + c.tokens > pinned_cap:
                continue
            pinned_used += c.tokens
        elif c.score < MIN_SCORE:
            continue
        if c.tokens > budget:                      # a single oversized chunk: trim to fit
            c.text = c.text[: (budget - 200) * 4]
        if used[-1] + c.tokens <= budget:
            out[-1].append(c)
            used[-1] += c.tokens
        elif len(out) < max_batches and c.score >= OVERFLOW_MIN:
            out.append([c])
            used.append(c.tokens)
    seq = {d.id: d.sequence for d in docs.values()}
    return [sorted(b, key=lambda c: (seq.get(c.chunk.document_id, 0), c.chunk.page_start or 0, c.chunk.ordinal))
            for b in out if b]


def chunk_refs(batch: list[Candidate], docs: dict[uuid.UUID, DocMeta]) -> list[ChunkRef]:
    out = []
    for cand in batch:
        c = cand.chunk
        d = docs.get(c.document_id)  # type: ignore[arg-type]
        if d is None:
            continue
        out.append(ChunkRef(doc_ref=d.label, text=cand.text, page_start=c.page_start, page_end=c.page_end,
                            heading=" > ".join(c.heading_path or []) or None, doc_kind=d.kind))
    return out
