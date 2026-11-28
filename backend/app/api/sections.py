"""Extracted sections: effective values, edits, revert, pricing export (spec §11). Thin routes."""

import uuid
from collections.abc import Callable

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import require
from app.auth.identity import User
from app.auth.permissions import Permission
from app.db.models import ProposalDocument
from app.db.session import get_db
from app.exports.pricing_xlsx import pricing_workbook
from app.extraction.groups import SECTION_MODELS
from app.schemas.api.sections import (
    DocRefOut,
    FieldUpdate,
    ItemSave,
    ItemSaved,
    PqMet,
    RevertRequest,
    ScoreEstimates,
    SectionView,
)
from app.services import evaluation as evaluation_service
from app.services import proposals as proposal_service
from app.services import sections as svc
from app.services.documents import doc_labels

router = APIRouter(tags=["sections"])


def build_view(db: Session, proposal_id: uuid.UUID, section: str, user: User) -> dict:
    proposal_service.get(db, proposal_id)
    eff, review, deleted = svc.effective(db, proposal_id, section)
    labels = doc_labels(db, proposal_id)
    names = dict(db.execute(select(ProposalDocument.id, ProposalDocument.filename)
                            .where(ProposalDocument.proposal_id == proposal_id)).all())
    computed = ({f"payment_total:{k}": v for k, v in svc.payment_totals(eff).items()} if section == "pricing" else {})
    return {"section": section, "data": eff, "review": review, "deleted": deleted,
            "groups": svc.groups_state(user, section), "run": svc.run_state(db, proposal_id, section),
            "documents": {d: DocRefOut(label=labels.get(d, "D?"), filename=n) for d, n in names.items()},
            "computed": computed}


def _register(section: str, model: type[BaseModel]) -> None:
    view = SectionView[model]  # type: ignore[valid-type]
    base = f"/proposals/{{proposal_id}}/{section}"
    tag = section.replace("requirements", "scope")

    def get_view(proposal_id: uuid.UUID, user: User = require(Permission.VIEW), db: Session = Depends(get_db)):
        return build_view(db, proposal_id, section, user)

    def set_field(proposal_id: uuid.UUID, path: str, body: FieldUpdate, user: User = require(Permission.VIEW),
                  db: Session = Depends(get_db)):
        svc.set_field(db, proposal_id, section, path, body.value, user)
        db.commit()
        return build_view(db, proposal_id, section, user)

    def add_item(proposal_id: uuid.UUID, body: ItemSave, user: User = require(Permission.VIEW),
                 db: Session = Depends(get_db)):
        key = svc.save_item(db, proposal_id, section, body.path, None, body.item, user)
        db.commit()
        return ItemSaved(item_key=key)

    def edit_item(proposal_id: uuid.UUID, item_key: str, body: ItemSave, user: User = require(Permission.VIEW),
                  db: Session = Depends(get_db)):
        key = svc.save_item(db, proposal_id, section, body.path, item_key, body.item, user)
        db.commit()
        return ItemSaved(item_key=key)

    def delete_item(proposal_id: uuid.UUID, item_key: str, path: str = Query(...), user: User = require(Permission.VIEW),
                    db: Session = Depends(get_db)):
        svc.delete_item(db, proposal_id, section, path, item_key, user)
        db.commit()

    def revert(proposal_id: uuid.UUID, body: RevertRequest, user: User = require(Permission.VIEW),
               db: Session = Depends(get_db)):
        svc.revert(db, proposal_id, section, body.key, user)
        db.commit()
        return build_view(db, proposal_id, section, user)

    routes: list[tuple[str, str, Callable, dict]] = [
        ("GET", base, get_view, {"response_model": view}),
        ("PUT", base + "/fields/{path}", set_field, {"response_model": view}),
        ("POST", base + "/items", add_item, {"response_model": ItemSaved, "status_code": 201}),
        ("PUT", base + "/items/{item_key}", edit_item, {"response_model": ItemSaved}),
        ("DELETE", base + "/items/{item_key}", delete_item, {"status_code": 204}),
        ("POST", base + "/revert", revert, {"response_model": view}),
    ]
    for method, path, fn, kw in routes:
        router.add_api_route(path, fn, methods=[method], tags=[tag],
                             operation_id=f"{fn.__name__}_{section}", **kw)


for _section, _model in SECTION_MODELS.items():
    _register(_section, _model)


@router.get("/proposals/{proposal_id}/pricing/export.xlsx", tags=["pricing"],
            responses={200: {"content": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {}}}})
def export_pricing(proposal_id: uuid.UUID, user: User = require(Permission.PRICING_EDIT), db: Session = Depends(get_db)):
    """FR-20: one sheet per section, one per pricing template (effective values, with sources)."""
    p = proposal_service.get(db, proposal_id)
    content = pricing_workbook(db, proposal_id, build_view(db, proposal_id, "pricing", user))
    safe = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in p.name)[:80].strip() or "proposal"
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{safe} - Pricing.xlsx"'})


@router.get("/proposals/{proposal_id}/score-estimates", tags=["evaluation"], response_model=ScoreEstimates,
            dependencies=[require(Permission.VIEW)])
def get_score_estimates(proposal_id: uuid.UUID, db: Session = Depends(get_db)):
    return {"estimates": evaluation_service.get(db, proposal_id)}


@router.put("/proposals/{proposal_id}/score-estimates", tags=["evaluation"], response_model=ScoreEstimates,
            dependencies=[require(Permission.OVERVIEW_EDIT_COMMERCIAL)])
def set_score_estimates(proposal_id: uuid.UUID, body: ScoreEstimates, db: Session = Depends(get_db)):
    out = evaluation_service.set_(db, proposal_id, body.estimates)
    db.commit()
    return {"estimates": out}


@router.get("/proposals/{proposal_id}/pq-met", tags=["eligibility"], response_model=PqMet,
            dependencies=[require(Permission.VIEW)])
def get_pq_met(proposal_id: uuid.UUID, db: Session = Depends(get_db)):
    return {"met": evaluation_service.get_pq_met(db, proposal_id)}


@router.patch("/proposals/{proposal_id}/pq-met", tags=["eligibility"], response_model=PqMet,
              dependencies=[require(Permission.ELIGIBILITY_EDIT)])
def update_pq_met(proposal_id: uuid.UUID, body: PqMet, db: Session = Depends(get_db)):
    """Body: only the criteria that changed ({item_key: true|false}); returns everything marked met."""
    out = evaluation_service.update_pq_met(db, proposal_id, body.met)
    db.commit()
    return {"met": out}
