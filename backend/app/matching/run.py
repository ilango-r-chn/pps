"""Case study matching (spec §10). No FastAPI or Celery imports.

For each effective in-scope requirement: hybrid search over active case study chunks (incl. card chunks), top 40 →
rerank (scores 0–1) → top 15. Per case study: req_score = best chunk per requirement (2 evidence chunks kept);
coverage (must-have weight 2) over MATCH_COVER_THRESHOLD; strength = mean of the top 3 req_scores; metadata boost =
mean(industry match, same country 1 / region 0.5, recency). Score = weighted sum. Keep MATCH_TOP_N (plus any the
team already mapped or dismissed); rationale for the top 10. Mapped/dismissed states carry over; new ones are marked.
No category or department signal (decided 2026-11-29).
"""

import datetime as dt
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.ai.errors import AIUnavailable, StructuredOutputError
from app.ai.gateway import gateway
from app.ai.prompts import ChunkRef, render
from app.db.base import utcnow
from app.db.models import CaseStudy, CaseStudyMatch, MatchRun
from app.db.session import session_scope
from app.logs import get_logger
from app.search.service import SearchHit, SearchScope, search_service
from app.services import sections as sections_service
from app.settings import get_settings

log = get_logger(__name__)
CANDIDATES, KEEP_PER_REQ, EVIDENCE, RATIONALES = 40, 15, 2, 10
SNIPPET = 400


class Rationale(BaseModel):
    rationale: str = Field(description="2–3 sentences", json_schema_extra={"maxLength": 700})


@dataclass
class _Req:
    key: str
    text: str
    must_have: bool


@dataclass
class _Acc:
    per_req: dict[str, tuple[float, list[SearchHit]]] = field(default_factory=dict)


def _norm(s: str | None) -> str:
    return " ".join((s or "").casefold().replace("&", "and").split())


def metadata_boost(card: dict, industry: str | None, country: str | None, region: str | None, year_now: int) -> float:
    ind = 1.0 if industry and card.get("industry") and (
        _norm(industry) == _norm(card["industry"]) or _norm(industry) in _norm(card["industry"])
        or _norm(card["industry"]) in _norm(industry)) else 0.0
    if country and _norm(card.get("country")) == _norm(country):
        geo = 1.0
    elif region and _norm(card.get("region")) == _norm(region):
        geo = 0.5
    else:
        geo = 0.0
    y = card.get("year")
    rec = 0.0 if not y else 1.0 if year_now - int(y) <= 5 else 0.5 if year_now - int(y) <= 10 else 0.0
    return round((ind + geo + rec) / 3, 4)


def _context(proposal_id: uuid.UUID) -> tuple[list[_Req], str | None, str | None, str | None]:
    with session_scope() as s:
        req, _, _ = sections_service.effective(s, proposal_id, "requirements")
        ov, _, _ = sections_service.effective(s, proposal_id, "overview")
    reqs = [_Req(it["item_key"], it["text"], bool(it.get("must_have"))) for it in req.get("items") or [] if it.get("text")]
    client = ov.get("client") or {}
    industry = _value(client.get("industry")) or _value(req.get("industry"))
    return reqs, industry, _value(client.get("country")), _value(req.get("region"))


def _value(v: dict | str | None) -> str | None:
    """A field from effective section data: a Cited value ({"value": …}) or a plain string."""
    if isinstance(v, dict):
        v = v.get("value")
    return v.strip() if isinstance(v, str) and v.strip() else None


def run(proposal_id: uuid.UUID, run_id: uuid.UUID, progress: Callable[[int, str], None]) -> str:
    cfg = get_settings()
    reqs, industry, country, region = _context(proposal_id)
    if not reqs:
        raise RuntimeError("The Scope screen has no in-scope items yet; extract the scope first.")
    with session_scope() as s:
        active = {c.id: c for c in s.scalars(select(CaseStudy).where(CaseStudy.status == "active"))}
        cards = {cid: {**(c.card or {}), **(c.card_overrides or {})} for cid, c in active.items()}
    if not active:
        raise RuntimeError("The case study library has no active case studies yet.")
    scope = SearchScope(owner_type="case_study", extra=(("status", "active"),))

    # 1–3: candidates per requirement, best chunk per (case study, requirement)
    acc: dict[uuid.UUID, _Acc] = {}
    for i, r in enumerate(reqs):
        progress(int(60 * i / len(reqs)), f"Searching for requirement {i + 1} of {len(reqs)}")
        hits = search_service.hybrid(r.text, scope, top_k=CANDIDATES)[:KEEP_PER_REQ]
        for h in hits:
            if h.case_study_id not in active:
                continue
            a = acc.setdefault(h.case_study_id, _Acc())
            best, ev = a.per_req.get(r.key, (0.0, []))
            ev = sorted([*ev, h], key=lambda x: -x.score)[:EVIDENCE]
            a.per_req[r.key] = (max(best, h.score), ev)

    # 4–7: scores
    w_total = sum(2 if r.must_have else 1 for r in reqs)
    year_now = dt.date.today().year
    scored = []
    for cid, a in acc.items():
        covered = sum((2 if r.must_have else 1) for r in reqs if a.per_req.get(r.key, (0.0, []))[0] >= cfg.match_cover_threshold)
        coverage = covered / w_total if w_total else 0.0
        top3 = sorted((v[0] for v in a.per_req.values()), reverse=True)[:3]
        strength = sum(top3) / len(top3) if top3 else 0.0
        meta = metadata_boost(cards[cid], industry, country, region, year_now)
        score = cfg.match_weight_coverage * coverage + cfg.match_weight_strength * strength + cfg.match_weight_metadata * meta
        per_req = [{"requirement_key": r.key, "score": round(a.per_req[r.key][0], 4),
                    "evidence": [{"chunk_id": str(h.chunk_id), "page": h.page_start, "element_type": h.element_type,
                                  "snippet": " ".join(h.text.split())[:SNIPPET]} for h in a.per_req[r.key][1]]}
                   for r in reqs if r.key in a.per_req]
        scored.append((cid, round(score, 4), round(coverage, 4), round(strength, 4), meta, per_req))
    scored.sort(key=lambda x: -x[1])

    # 8–9: keep top N plus everything the team already decided on; carry states; mark new
    with session_scope() as s:
        prev_run = s.scalar(select(MatchRun).where(MatchRun.proposal_id == proposal_id, MatchRun.status == "done",
                                                   MatchRun.id != run_id).order_by(MatchRun.finished_at.desc()))
        prev = {m.case_study_id: m for m in s.scalars(select(CaseStudyMatch).where(CaseStudyMatch.run_id == prev_run.id))} if prev_run else {}
    decided = {cid for cid, m in prev.items() if m.status in ("mapped", "dismissed")}
    keep = [x for i, x in enumerate(scored) if i < cfg.match_top_n or x[0] in decided]
    kept_ids = {x[0] for x in keep}
    for cid in decided - kept_ids:          # decided but no longer retrieved at all: keep it with a zero score
        if cid in active:
            keep.append((cid, 0.0, 0.0, 0.0, metadata_boost(cards[cid], industry, country, region, year_now), []))

    req_text = {r.key: r.text for r in reqs}
    rationales: dict[uuid.UUID, str | None] = {}
    for i, (cid, score, *_rest, per_req) in enumerate(keep[:RATIONALES]):
        progress(60 + int(35 * i / max(1, min(RATIONALES, len(keep)))), f"Writing rationale {i + 1} of {min(RATIONALES, len(keep))}")
        rationales[cid] = _rationale(cards[cid], per_req, req_text, cfg.match_cover_threshold)

    with session_scope() as s:
        for cid, score, coverage, strength, meta, per_req in keep:
            p = prev.get(cid)
            s.add(CaseStudyMatch(proposal_id=proposal_id, case_study_id=cid, run_id=run_id, score=score, coverage=coverage,
                                 strength=strength, metadata_boost=meta, per_requirement=per_req, rationale=rationales.get(cid),
                                 status=p.status if p else "suggested", mapped_requirement_keys=list(p.mapped_requirement_keys or []) if p else [],
                                 status_by=p.status_by if p else None, is_new=bool(prev_run) and p is None))
        # Only the latest run's matches are kept; runs stay as history.
        s.execute(delete(CaseStudyMatch).where(CaseStudyMatch.proposal_id == proposal_id, CaseStudyMatch.run_id != run_id))
        r = s.get(MatchRun, run_id)
        r.status, r.finished_at = "done", utcnow()
    covered_reqs = sum(1 for r in reqs if any(m[5] and any(pr["requirement_key"] == r.key and pr["score"] >= cfg.match_cover_threshold
                                                           for pr in m[5]) for m in keep))
    return f"{len(keep)} case studies ranked; {covered_reqs} of {len(reqs)} requirements covered"


def _rationale(card: dict, per_req: list[dict], req_text: dict[str, str], threshold: float) -> str | None:
    covered = [req_text[pr["requirement_key"]] for pr in sorted(per_req, key=lambda x: -x["score"]) if pr["score"] >= threshold][:6]
    if not covered:
        return None
    card_txt = "\n".join(f"{k}: {v}" for k, v in card.items() if v not in (None, [], {}, "") and k not in ("multiple_case_studies_detected",))
    chunks = [ChunkRef(doc_ref="CS", text=card_txt, heading="Case study card")]
    for pr in sorted(per_req, key=lambda x: -x["score"])[:4]:
        for e in pr["evidence"][:1]:
            chunks.append(ChunkRef(doc_ref="CS", text=e["snippet"], page_start=e["page"]))
    try:
        out = gateway.complete_structured("rationale", render("match_rationale.md.j2", requirements=covered, chunks=chunks).text, Rationale)
        return out.rationale.strip() or None
    except (AIUnavailable, StructuredOutputError) as exc:
        log.warning("match.rationale_failed", error=str(exc)[:200])
        return None
