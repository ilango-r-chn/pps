"""Case study matching state and decisions (spec §3.7, FR-46 to FR-49). No FastAPI or Celery imports.

The algorithm is in matching/run.py, run by the `llm` worker as an `match_case_studies` job.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.identity import User, user_names
from app.db.models import CaseStudy, CaseStudyMatch, Department, Job, MatchRun
from app.errors import ApiError, NotFound
from app.schemas.api.case_studies import DeptRef
from app.schemas.api.matching import MatchesOut, MatchOut, MatchUpdate, RequirementMatchOut, RequirementOut, RunOut
from app.search.spaces import active_space
from app.services import jobs as job_service
from app.services import proposals as proposal_service
from app.services import sections as sections_service
from app.settings import get_settings

STEP = "match_case_studies"


def queue_run(session: Session, proposal_id: uuid.UUID, user_id: str | None, *, auto: bool = False) -> MatchRun | None:
    """A queued run + job, unless one is already queued or running (or, when automatic, the library is empty)."""
    proposal_service.get(session, proposal_id)
    busy = session.scalar(select(MatchRun).where(MatchRun.proposal_id == proposal_id, MatchRun.status.in_(("queued", "running"))))
    if busy is not None:
        if auto:
            return None
        raise ApiError(409, "match_running", "Matching is already running for this proposal.")
    if auto and not session.scalar(select(func.count()).select_from(CaseStudy).where(CaseStudy.status == "active")):
        return None
    space = active_space(session)
    cfg = get_settings()
    run = MatchRun(proposal_id=proposal_id, space_id=space.id if space else None, status="queued",
                   params={"weights": {"coverage": cfg.match_weight_coverage, "strength": cfg.match_weight_strength,
                                       "metadata": cfg.match_weight_metadata},
                           "cover_threshold": cfg.match_cover_threshold, "top_n": cfg.match_top_n})
    session.add(run)
    session.flush()
    job_service.create_job(session, "match", target_type="proposal", target_id=proposal_id, step=STEP, created_by=user_id,
                           message="Waiting for the model")
    proposal_service.refresh_status(session, proposal_id)
    return run


def get_matches(session: Session, proposal_id: uuid.UUID) -> MatchesOut:
    proposal_service.get(session, proposal_id)
    cfg = get_settings()
    latest = session.scalar(select(MatchRun).where(MatchRun.proposal_id == proposal_id).order_by(MatchRun.created_at.desc()))
    job = session.scalar(select(Job).where(Job.target_id == proposal_id, Job.step == STEP).order_by(Job.created_at.desc()))
    done = session.scalar(select(MatchRun).where(MatchRun.proposal_id == proposal_id, MatchRun.status == "done")
                          .order_by(MatchRun.finished_at.desc()))
    rows = list(session.scalars(select(CaseStudyMatch).where(CaseStudyMatch.proposal_id == proposal_id)
                                .order_by(CaseStudyMatch.score.desc())))
    eff, _, _ = sections_service.effective(session, proposal_id, "requirements")
    reqs = [it for it in eff.get("items") or [] if it.get("text")]
    text = {it["item_key"]: it["text"] for it in reqs}
    cases = {c.id: c for c in session.scalars(select(CaseStudy).where(CaseStudy.id.in_({m.case_study_id for m in rows})))}
    depts = dict(session.execute(select(Department.id, Department.name)).all())
    names = user_names(session)
    th = cfg.match_cover_threshold
    matches = []
    for m in rows:
        cs = cases.get(m.case_study_id)
        if cs is None:
            continue
        c = {**(cs.card or {}), **(cs.card_overrides or {})}
        per = [RequirementMatchOut(requirement_key=p["requirement_key"], requirement_text=text.get(p["requirement_key"], "(removed from Scope)"),
                                   score=p["score"], covered=p["score"] >= th, evidence=p.get("evidence") or [])
               for p in sorted(m.per_requirement or [], key=lambda x: -x["score"])]
        matches.append(MatchOut(
            id=m.id, case_study_id=cs.id, title=cs.title, filename=cs.filename, client_display_name=c.get("client_display_name"),
            client_confidential=bool(c.get("client_confidential")), industry=c.get("industry"), country=c.get("country"),
            region=c.get("region"), year=c.get("year") or cs.year, technologies=c.get("technologies") or [],
            departments=[DeptRef(id=d, name=depts[d]) for d in cs.department_ids or [] if d in depts],
            score=m.score, coverage=m.coverage, strength=m.strength, metadata_boost=m.metadata_boost, requirements=per,
            rationale=m.rationale, status=m.status, mapped_requirement_keys=list(m.mapped_requirement_keys or []),
            status_by=m.status_by, status_by_name=names.get(m.status_by or "", m.status_by), is_new=m.is_new))
    listed = [m for m in matches if m.status != "dismissed"]
    requirements = []
    for it in reqs:
        scores = [p.score for m in listed for p in m.requirements if p.requirement_key == it["item_key"] and p.covered]
        requirements.append(RequirementOut(key=it["item_key"], text=it["text"], must_have=bool(it.get("must_have")),
                                           covering=len(scores), best=max(scores, default=0.0)))
    run_out = None
    if latest is not None:
        run_out = RunOut(id=latest.id, status=latest.status, started_at=latest.started_at, finished_at=latest.finished_at,
                         error=job.error if job and latest.status == "failed" else None,
                         progress=job.progress if job else 0, message=job.message if job else None)
    library = session.scalar(select(func.count()).select_from(CaseStudy).where(CaseStudy.status == "active")) or 0
    return MatchesOut(run=run_out, matched_at=done.finished_at if done else None, threshold=th, requirements=requirements,
                      matches=matches, library_size=library)


def update_match(session: Session, match_id: uuid.UUID, data: MatchUpdate, user: User) -> CaseStudyMatch:
    """Map (optionally to requirements) or dismiss; kept across re-runs (FR-48)."""
    m = session.get(CaseStudyMatch, match_id)
    if m is None:
        raise NotFound("Match")
    if data.status is not None:
        m.status = data.status
        if data.status != "mapped":
            m.mapped_requirement_keys = []
    if data.mapped_requirement_keys is not None:
        m.mapped_requirement_keys = list(dict.fromkeys(data.mapped_requirement_keys))
    m.status_by = user.id
    m.is_new = False
    return m
