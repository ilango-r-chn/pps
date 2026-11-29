import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import require
from app.auth.identity import User
from app.auth.permissions import Permission
from app.db.session import get_db
from app.schemas.api.proposals import (
    ProposalCreate,
    ProposalDepartmentOut,
    ProposalDepartmentsIn,
    ProposalOut,
    ProposalStatus,
    ProposalUpdate,
)
from app.services import proposals as svc

router = APIRouter(prefix="/proposals", tags=["proposals"])


@router.get("", response_model=list[ProposalOut], dependencies=[require(Permission.VIEW)])
def list_proposals(status: ProposalStatus | None = None, client: str | None = None,
                   due_from: date | None = None, due_to: date | None = None, department: uuid.UUID | None = None,
                   sort: Literal["deadline", "updated"] = "deadline", db: Session = Depends(get_db)):
    return svc.list_(db, status=status, client=client, due_from=due_from, due_to=due_to, department=department, sort=sort)


@router.post("", response_model=ProposalOut, status_code=201)
def create_proposal(body: ProposalCreate, user: User = require(Permission.PROPOSAL_MANAGE),
                    db: Session = Depends(get_db)):
    p = svc.create(db, body, user)
    db.commit()
    return p


@router.get("/{proposal_id}", response_model=ProposalOut, dependencies=[require(Permission.VIEW)])
def get_proposal(proposal_id: uuid.UUID, db: Session = Depends(get_db)):
    p = svc.get(db, proposal_id)
    svc.attach_departments(db, [p])
    return p


@router.patch("/{proposal_id}", response_model=ProposalOut, dependencies=[require(Permission.PROPOSAL_MANAGE)])
def update_proposal(proposal_id: uuid.UUID, body: ProposalUpdate, db: Session = Depends(get_db)):
    p = svc.update(db, proposal_id, body)
    db.commit()
    return p


@router.post("/{proposal_id}/archive", response_model=ProposalOut,
             dependencies=[require(Permission.PROPOSAL_MANAGE)])
def archive_proposal(proposal_id: uuid.UUID, db: Session = Depends(get_db)):
    p = svc.archive(db, proposal_id)
    db.commit()
    return p


@router.get("/{proposal_id}/departments", response_model=list[ProposalDepartmentOut],
            dependencies=[require(Permission.VIEW)])
def get_departments(proposal_id: uuid.UUID, db: Session = Depends(get_db)):
    p = svc.get(db, proposal_id)
    svc.attach_departments(db, [p])
    return p.departments  # type: ignore[attr-defined]


@router.put("/{proposal_id}/departments", response_model=list[ProposalDepartmentOut],
            dependencies=[require(Permission.PROPOSAL_MANAGE)])
def set_departments(proposal_id: uuid.UUID, body: ProposalDepartmentsIn, db: Session = Depends(get_db)):
    """Replace the departments and people assigned to the proposal (Bid Team; informational for now)."""
    svc.set_departments(db, proposal_id, body.departments)
    db.commit()
    p = svc.get(db, proposal_id)
    svc.attach_departments(db, [p])
    return p.departments  # type: ignore[attr-defined]
