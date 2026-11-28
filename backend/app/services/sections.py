"""Effective section values and user review (spec §3.3, FR-10 to FR-13). No FastAPI or Celery imports.

Effective value = override if any, else the current AI value. Overrides (field_overrides) are keyed:
- single values (Cited fields and plain fields):  item_key = "field", field = dotted path (e.g. "client.name")
- list items:                                      item_key = the item's key, field = the list's path
status: edited | added | deleted. `ai_value_at_edit` records what the AI said when the user acted,
so a later run with a different AI value shows "New AI value" (ai_changed) — the user's value is never replaced.
"""

import copy
import uuid
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.identity import User
from app.auth.permissions import OVERVIEW_GROUP_PERMISSION, Permission
from app.db.base import utcnow
from app.db.models import Extraction, FieldOverride, Job
from app.errors import ApiError, Forbidden, NotFound
from app.extraction.groups import SECTION_MODELS, SECTION_STEP
from app.extraction.merge import _norm
from app.extraction.schema import is_cited, is_submodel, item_class
from app.schemas.extraction.common import ItemBase

SINGLE = "field"

# Edit groups: which permission covers which top-level fields of the section model.
SECTION_GROUPS: dict[str, dict[str, tuple[str, ...]]] = {
    "overview": {f: (f,) for f in SECTION_MODELS["overview"].model_fields},
    "requirements": {"summary": ("summary", "industry", "region"), "items": ("items",),
                     "out_of_scope": ("out_of_scope",)},
    "eligibility": {"consortium": ("consortium_allowed", "consortium_conditions"), "criteria": ("criteria",)},
    "pricing": {"rate_cards": ("rate_cards_requested", "rate_card_items"), "payment_milestones": ("payment_milestones",),
                "pricing_templates": ("pricing_templates",), "commercial_terms": ("commercial_terms",)},
    "penalties": {"caps": ("overall_cap", "termination_threshold"), "items": ("items",)},
    "slas": {"service_levels": ("service_levels",), "support_coverage": ("support_coverage",),
             "reporting": ("reporting",)},
}
SECTION_PERMISSION: dict[str, Permission] = {
    "pricing": Permission.PRICING_EDIT, "requirements": Permission.REQUIREMENTS_EDIT,
    "eligibility": Permission.ELIGIBILITY_EDIT, "penalties": Permission.PENALTIES_EDIT, "slas": Permission.SLAS_EDIT,
}


def group_permission(section: str, group: str) -> Permission:
    if section == "overview":
        return OVERVIEW_GROUP_PERMISSION[group]
    return SECTION_PERMISSION[section]


def group_of(section: str, path: str) -> str:
    top = path.split(".")[0]
    for g, fields in SECTION_GROUPS[section].items():
        if top in fields:
            return g
    raise ApiError(422, "unknown_path", f"'{path}' is not a field of {section}")


# ------------------------------------------------------------------ paths in a section model


@dataclass(frozen=True)
class PathInfo:
    path: str
    kind: str                       # cited | items | plain
    annotation: Any
    item_cls: type[ItemBase] | None = None


def paths(model: type[BaseModel], prefix: str = "") -> list[PathInfo]:
    out: list[PathInfo] = []
    for name, f in model.model_fields.items():
        p = f"{prefix}{name}"
        tp = f.annotation
        if is_cited(tp):
            out.append(PathInfo(p, "cited", tp))
        elif (ic := item_class(tp)) is not None:
            out.append(PathInfo(p, "items", tp, ic))
        elif is_submodel(tp):
            out.extend(paths(tp, p + "."))
        else:
            out.append(PathInfo(p, "plain", tp))
    return out


def path_info(section: str, path: str) -> PathInfo:
    for pi in paths(SECTION_MODELS[section]):
        if pi.path == path:
            return pi
    raise ApiError(422, "unknown_path", f"'{path}' is not a field of {section}")


def _get(data: dict, path: str) -> Any:
    node: Any = data
    for part in path.split("."):
        node = node.get(part) if isinstance(node, dict) else None
    return node


def _set(data: dict, path: str, value: Any) -> None:
    parts = path.split(".")
    node = data
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    node[parts[-1]] = value


# ------------------------------------------------------------------ reading


def current(session: Session, proposal_id: uuid.UUID, section: str) -> Extraction | None:
    return session.scalar(select(Extraction).where(Extraction.proposal_id == proposal_id, Extraction.section == section,
                                                   Extraction.is_current.is_(True)))


def ai_data(session: Session, proposal_id: uuid.UUID, section: str) -> dict[str, Any]:
    ex = current(session, proposal_id, section)
    model = SECTION_MODELS[section]
    return model.model_validate(ex.data if ex else {}).model_dump(mode="json")


def _overrides(session: Session, proposal_id: uuid.UUID, section: str) -> list[FieldOverride]:
    return list(session.scalars(select(FieldOverride).where(FieldOverride.proposal_id == proposal_id,
                                                            FieldOverride.section == section)))


def _review(o: FieldOverride, ai_now: Any) -> dict[str, Any]:
    changed = o.status == "edited" and _norm(ai_now) != _norm(o.ai_value_at_edit)
    return {"status": o.status, "ai_changed": changed, "ai_value": ai_now if changed else None,
            "edited_by": o.edited_by, "edited_at": o.updated_at}


def effective(session: Session, proposal_id: uuid.UUID, section: str) -> tuple[dict, dict, list]:
    """(effective data, review map, deleted items). Review keys: 'field:<path>' or '<list path>|<item_key>'."""
    model = SECTION_MODELS[section]
    data = ai_data(session, proposal_id, section)
    eff = copy.deepcopy(data)
    ovs = _overrides(session, proposal_id, section)
    singles = {o.field: o for o in ovs if o.item_key == SINGLE}
    by_list: dict[str, dict[str, FieldOverride]] = {}
    for o in ovs:
        if o.item_key != SINGLE:
            by_list.setdefault(o.field, {})[o.item_key] = o
    review: dict[str, Any] = {}
    deleted: list[dict[str, Any]] = []

    for pi in paths(model):
        if pi.kind in ("cited", "plain"):
            o = singles.get(pi.path)
            if o is None:
                continue
            ai_now = (_get(data, pi.path) or {}).get("value") if pi.kind == "cited" else _get(data, pi.path)
            if pi.kind == "cited":
                node = copy.deepcopy(_get(data, pi.path) or {"value": None, "citations": [], "confidence": "medium",
                                                             "superseded": [], "conflicts": []})
                node["value"] = o.value
                _set(eff, pi.path, node)
            else:
                _set(eff, pi.path, o.value)
            review[f"field:{pi.path}"] = _review(o, ai_now)
            continue
        cls = pi.item_cls
        assert cls is not None
        ai_items = {it["item_key"]: it for it in (_get(data, pi.path) or [])}
        ovs_here = by_list.get(pi.path, {})
        out: list[dict] = []
        for key, it in ai_items.items():
            o = ovs_here.get(key)
            if o is None:
                out.append(it)
                continue
            ai_now = cls.content(it)
            if o.status == "deleted":
                deleted.append({"path": pi.path, "item_key": key, "item": it})
                review[f"{pi.path}|{key}"] = _review(o, ai_now)
                continue
            merged = {**it, **(o.value or {}), "item_key": key}
            out.append(merged)
            review[f"{pi.path}|{key}"] = _review(o, ai_now)
        for key, o in ovs_here.items():
            if key in ai_items:
                continue
            if o.status in ("added", "edited"):
                # added by a user, or the AI no longer finds an item the user edited: keep the user's
                out.append({**(o.value or {}), "item_key": key, "citations": (o.value or {}).get("citations") or [],
                            "confidence": "medium", "superseded_by_document_id": None, "alternatives": []})
                r = _review(o, None)
                if o.status != "added":
                    r["ai_changed"], r["ai_value"] = True, None     # "AI no longer finds this"
                review[f"{pi.path}|{key}"] = r
        _set(eff, pi.path, out)
    model.model_validate(eff)    # effective data must still match the schema
    return eff, review, deleted


def groups_state(user: User, section: str) -> list[dict[str, Any]]:
    return [{"name": g, "can_edit": user.can(group_permission(section, g))} for g in SECTION_GROUPS[section]]


def run_state(session: Session, proposal_id: uuid.UUID, section: str) -> dict[str, Any]:
    job = session.scalar(select(Job).where(Job.target_id == proposal_id, Job.step == SECTION_STEP[section])
                         .order_by(Job.created_at.desc()).limit(1))
    ex = current(session, proposal_id, section)
    return {"status": job.status if job else ("done" if ex else "not_run"), "progress": job.progress if job else 0,
            "message": job.message if job else None, "error": job.error if job else None,
            "extracted_at": ex.created_at if ex else None, "model_id": ex.model_id if ex else None}


# ------------------------------------------------------------------ writing


def _require(user: User, section: str, group: str) -> None:
    perm = group_permission(section, group)
    if not user.can(perm):
        raise Forbidden(f"Your role can't edit this part of {section}.", perm.value)


def _upsert(session: Session, proposal_id: uuid.UUID, section: str, item_key: str, field: str, *, value: Any,
            status: str, ai_value: Any, user: User) -> FieldOverride:
    o = session.scalar(select(FieldOverride).where(
        FieldOverride.proposal_id == proposal_id, FieldOverride.section == section,
        FieldOverride.item_key == item_key, FieldOverride.field == field))
    if o is None:
        o = FieldOverride(proposal_id=proposal_id, section=section, item_key=item_key, field=field,
                          value=value, status=status, ai_value_at_edit=ai_value, edited_by=user.id)
        session.add(o)
    else:
        o.value, o.status, o.ai_value_at_edit, o.edited_by = value, status, ai_value, user.id
        o.updated_at = utcnow()
    session.flush()
    return o


def _validate_value(pi: PathInfo, value: Any) -> Any:
    from pydantic import TypeAdapter, ValidationError
    tp = pi.annotation.model_fields["value"].annotation if pi.kind == "cited" else pi.annotation
    try:
        return TypeAdapter(tp).dump_python(TypeAdapter(tp).validate_python(value), mode="json")
    except ValidationError as exc:
        raise ApiError(422, "invalid_value", f"That value isn't valid here: {exc.errors()[0]['msg']}") from exc


def set_field(session: Session, proposal_id: uuid.UUID, section: str, path: str, value: Any, user: User) -> None:
    pi = path_info(section, path)
    if pi.kind == "items":
        raise ApiError(422, "use_items", "This is a list; edit its items instead.")
    _require(user, section, group_of(section, path))
    value = _validate_value(pi, value)
    data = ai_data(session, proposal_id, section)
    ai_now = (_get(data, path) or {}).get("value") if pi.kind == "cited" else _get(data, path)
    _upsert(session, proposal_id, section, SINGLE, path, value=value, status="edited", ai_value=ai_now, user=user)


def _item_content(cls: type[ItemBase], item: dict[str, Any]) -> dict[str, Any]:
    from pydantic import ValidationError
    try:
        validated = cls.model_validate({**item, "item_key": "x"})
    except ValidationError as exc:
        e = exc.errors()[0]
        raise ApiError(422, "invalid_item", f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}") from exc
    return cls.content(validated.model_dump(mode="json"))


def save_item(session: Session, proposal_id: uuid.UUID, section: str, path: str, item_key: str | None,
              item: dict[str, Any], user: User) -> str:
    """Edit an item (item_key given) or add one (item_key None). Returns the item's key."""
    pi = path_info(section, path)
    if pi.kind != "items" or pi.item_cls is None:
        raise ApiError(422, "not_a_list", f"'{path}' is not a list")
    _require(user, section, group_of(section, path))
    content = _item_content(pi.item_cls, item)
    ai_items = {it["item_key"]: it for it in (_get(ai_data(session, proposal_id, section), path) or [])}
    if item_key is None:
        item_key = pi.item_cls.key_of(content)
        existing = session.scalar(select(FieldOverride).where(
            FieldOverride.proposal_id == proposal_id, FieldOverride.section == section,
            FieldOverride.item_key == item_key, FieldOverride.field == path))
        if item_key in ai_items or (existing is not None and existing.status != "deleted"):
            raise ApiError(409, "duplicate_item", "An item with the same key fields already exists; edit it instead.")
    ai_item = ai_items.get(item_key)
    status = "edited" if ai_item is not None else "added"
    _upsert(session, proposal_id, section, item_key, path, value=content, status=status,
            ai_value=pi.item_cls.content(ai_item) if ai_item else None, user=user)
    return item_key


def delete_item(session: Session, proposal_id: uuid.UUID, section: str, path: str, item_key: str, user: User) -> None:
    pi = path_info(section, path)
    if pi.kind != "items" or pi.item_cls is None:
        raise ApiError(422, "not_a_list", f"'{path}' is not a list")
    _require(user, section, group_of(section, path))
    ai_items = {it["item_key"]: it for it in (_get(ai_data(session, proposal_id, section), path) or [])}
    if item_key in ai_items:
        _upsert(session, proposal_id, section, item_key, path, value=None, status="deleted",
                ai_value=pi.item_cls.content(ai_items[item_key]), user=user)
    else:
        n = session.execute(delete(FieldOverride).where(
            FieldOverride.proposal_id == proposal_id, FieldOverride.section == section,
            FieldOverride.item_key == item_key, FieldOverride.field == path)).rowcount
        if not n:
            raise NotFound("Item")


def revert(session: Session, proposal_id: uuid.UUID, section: str, key: str, user: User) -> None:
    """Drop the user's override so the current AI value applies ("Use AI value" / restore a deleted item)."""
    if key.startswith("field:"):
        item_key, field = SINGLE, key[len("field:"):]
    elif "|" in key:
        field, item_key = key.split("|", 1)
    else:
        raise ApiError(422, "invalid_key", "Unknown review key")
    _require(user, section, group_of(section, field))
    session.execute(delete(FieldOverride).where(
        FieldOverride.proposal_id == proposal_id, FieldOverride.section == section,
        FieldOverride.item_key == item_key, FieldOverride.field == field))


# ------------------------------------------------------------------ computed values (code, not the model)


def payment_totals(eff_pricing: dict[str, Any]) -> dict[str, float]:
    """Per-phase total of payment milestone percentages (FR-16)."""
    out: dict[str, float] = {}
    for m in eff_pricing.get("payment_milestones") or []:
        if m.get("percentage") is not None:
            out[m.get("phase") or "other"] = round(out.get(m.get("phase") or "other", 0.0) + float(m["percentage"]), 2)
    return out
