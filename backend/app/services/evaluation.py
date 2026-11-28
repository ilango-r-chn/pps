"""Estimated technical score (Evaluation screen) and pre-qualification criteria met (Eligibility screen).
No FastAPI or Celery imports.

The team enters its estimated marks per technical evaluation criterion; the totals are computed in the UI from the
effective criteria (spec §4.2). Estimates are keyed by the criterion's item_key, so they survive re-extraction
as long as the criterion does.
"""

import uuid

from sqlalchemy.orm import Session

from app.db.models import Proposal
from app.errors import ApiError, NotFound
from app.services import proposals as proposal_service
from app.services import sections as sections_service


def get(session: Session, proposal_id: uuid.UUID) -> dict[str, float]:
    return dict(proposal_service.get(session, proposal_id).score_estimates or {})


def set_(session: Session, proposal_id: uuid.UUID, estimates: dict[str, float | None]) -> dict[str, float]:
    """Replace the estimates; None removes one. Marks must be within 0 and the criterion's maximum."""
    p = proposal_service.get(session, proposal_id)
    eff, _, _ = sections_service.effective(session, proposal_id, "overview")
    criteria = {c["item_key"]: c for c in (eff.get("evaluation") or {}).get("criteria") or []}
    out: dict[str, float] = {}
    for key, marks in estimates.items():
        if marks is None:
            continue
        c = criteria.get(key)
        if c is None:
            continue                     # criterion deleted or no longer found: drop its estimate
        top = c.get("max_marks")
        if marks < 0 or (top is not None and marks > top):
            raise ApiError(422, "estimate_out_of_range",
                           f"The estimate for '{c.get('name')}' must be between 0 and {top:g}.")
        out[key] = float(marks)
    p.score_estimates = out
    return out


def get_pq_met(session: Session, proposal_id: uuid.UUID) -> dict[str, bool]:
    return dict(proposal_service.get(session, proposal_id).pq_met or {})


def update_pq_met(session: Session, proposal_id: uuid.UUID, changes: dict[str, bool]) -> dict[str, bool]:
    """Mark criteria met (true) or not met (false), merged into what is saved, so quick successive ticks can't
    overwrite each other. Keys of criteria that no longer exist are dropped."""
    p = session.get(Proposal, proposal_id, with_for_update=True)
    if p is None:
        raise NotFound("Proposal")
    eff, _, _ = sections_service.effective(session, proposal_id, "eligibility")
    keys = {c["item_key"] for c in eff.get("criteria") or []}
    merged = {k: True for k, v in {**(p.pq_met or {}), **changes}.items() if v and k in keys}
    p.pq_met = merged
    return merged
