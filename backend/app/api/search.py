"""Search and Key Considerations routes (spec §11). Thin: services do the work."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import require
from app.auth.identity import User
from app.auth.permissions import Permission
from app.db.session import get_db
from app.schemas.api.key_considerations import (
    CategorySuggestOut,
    CategorySuggestRequest,
    KeyConsiderationCreate,
    KeyConsiderationOut,
    KeyConsiderationUpdate,
)
from app.schemas.api.search import SearchRequest, SearchResponse
from app.services import key_considerations as kcs
from app.services import search as svc

router = APIRouter(tags=["search"])


@router.post("/search", response_model=SearchResponse, dependencies=[require(Permission.VIEW)])
def search(body: SearchRequest, db: Session = Depends(get_db)):
    return svc.search(db, body)


@router.get("/proposals/{proposal_id}/key-considerations", response_model=list[KeyConsiderationOut])
def list_key_considerations(proposal_id: uuid.UUID, user: User = require(Permission.VIEW),
                            db: Session = Depends(get_db)):
    return kcs.to_out(db, kcs.list_for_proposal(db, proposal_id), user)


@router.post("/proposals/{proposal_id}/key-considerations", response_model=KeyConsiderationOut, status_code=201)
def create_key_consideration(proposal_id: uuid.UUID, body: KeyConsiderationCreate,
                             user: User = require(Permission.KC_ADD), db: Session = Depends(get_db)):
    kc = kcs.create(db, proposal_id, body, user)
    db.commit()
    return kcs.to_out(db, [kc], user)[0]


@router.patch("/key-considerations/{kc_id}", response_model=KeyConsiderationOut)
def update_key_consideration(kc_id: uuid.UUID, body: KeyConsiderationUpdate,
                             user: User = require(Permission.KC_ADD), db: Session = Depends(get_db)):
    kc = kcs.update(db, kc_id, body, user)
    db.commit()
    return kcs.to_out(db, [kc], user)[0]


@router.delete("/key-considerations/{kc_id}", status_code=204)
def delete_key_consideration(kc_id: uuid.UUID, user: User = require(Permission.KC_ADD),
                             db: Session = Depends(get_db)):
    kcs.delete(db, kc_id, user)
    db.commit()


@router.post("/key-considerations/suggest-category", response_model=CategorySuggestOut,
             dependencies=[require(Permission.KC_ADD)])
def suggest_category(body: CategorySuggestRequest):
    return CategorySuggestOut(category=kcs.suggest_category(body.text))  # type: ignore[arg-type]
