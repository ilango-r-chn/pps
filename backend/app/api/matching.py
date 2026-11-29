"""Matching (spec §11): run, list, map/dismiss. Thin routes."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import require
from app.auth.identity import User
from app.auth.permissions import Permission
from app.db.session import get_db
from app.schemas.api.matching import MatchesOut, MatchUpdate
from app.services import matching as svc
from app.workers import dispatch

router = APIRouter(tags=["matching"])


@router.post("/proposals/{proposal_id}/matches/run", response_model=MatchesOut, status_code=202)
def run(proposal_id: uuid.UUID, user: User = require(Permission.MATCHES_MANAGE), db: Session = Depends(get_db)):
    svc.queue_run(db, proposal_id, user.id)
    db.commit()
    dispatch.send("llm.match_case_studies", str(proposal_id))
    return svc.get_matches(db, proposal_id)


@router.get("/proposals/{proposal_id}/matches", response_model=MatchesOut, dependencies=[require(Permission.VIEW)])
def matches(proposal_id: uuid.UUID, db: Session = Depends(get_db)):
    return svc.get_matches(db, proposal_id)


@router.patch("/matches/{match_id}", response_model=MatchesOut)
def update(match_id: uuid.UUID, body: MatchUpdate, user: User = require(Permission.MATCHES_MANAGE), db: Session = Depends(get_db)):
    m = svc.update_match(db, match_id, body, user)
    db.commit()
    return svc.get_matches(db, m.proposal_id)
