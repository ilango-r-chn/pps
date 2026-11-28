"""Merge, addenda precedence and citation verification over stored-shape section data (spec §7.2, §7.4, §7.5).

Values are compared on their content. When two values for the same field (or item key) differ:
- if one comes from an `addendum` document with a higher sequence than the other's document, the addendum
  value wins and the other is kept as superseded (Cited.superseded / item.superseded_by_document_id);
- otherwise the stronger value wins (verified citation, then confidence, then more citations) and the other is
  kept as a conflict (Cited.conflicts / item.alternatives) for a person to decide.
Equal values are merged: citations unioned, highest confidence kept.
"""

import uuid
from typing import Any, get_args, get_origin

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.extraction import citations as cit
from app.extraction.context import DocMeta
from app.extraction.schema import is_cited, is_submodel, item_class
from app.schemas.extraction.common import Citation, ItemBase

_CONF = {"low": 0, "medium": 1, "high": 2}


def _norm(v: Any) -> Any:
    if isinstance(v, str):
        return " ".join(v.casefold().split())
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, list):
        return [_norm(x) for x in v]
    if isinstance(v, dict):
        return {k: _norm(x) for k, x in v.items()}
    return v


PROSE_CHARS = 80


def _is_prose(v: Any) -> bool:
    return isinstance(v, str) and len(v) > PROSE_CHARS


def _strength(v: dict[str, Any]) -> tuple[int, int, int]:
    cites = v.get("citations") or []
    return (int(any(c.get("verified") for c in cites)), _CONF.get(v.get("confidence") or "medium", 1), len(cites))


def _source(v: dict[str, Any], docs: dict[uuid.UUID, DocMeta]) -> DocMeta | None:
    for c in v.get("citations") or []:
        d = docs.get(uuid.UUID(str(c["document_id"])))
        if d is not None:
            return d
    return None


def _union_cites(a: list[dict], b: list[dict]) -> list[dict]:
    seen, out = set(), []
    for c in [*a, *b]:
        k = (str(c["document_id"]), c["page"], c["quote"])
        if k not in seen:
            seen.add(k)
            out.append(c)
    return out


def _pick(a: dict, b: dict, docs: dict[uuid.UUID, DocMeta]) -> tuple[dict, dict, bool]:
    """(winner, loser, superseded?) for two differing values."""
    da, db = _source(a, docs), _source(b, docs)
    if da and db and da.id != db.id:
        if db.kind == "addendum" and db.sequence > da.sequence:
            return b, a, True
        if da.kind == "addendum" and da.sequence > db.sequence:
            return a, b, True
    return (a, b, False) if _strength(a) >= _strength(b) else (b, a, False)


def merge_cited(a: dict | None, b: dict | None, docs: dict[uuid.UUID, DocMeta]) -> dict | None:
    # (placeholders and uncited values are already None here: see schema.to_stored)
    if not a or a.get("value") is None:
        return b if b and b.get("value") is not None else (a or b)
    if not b or b.get("value") is None:
        return a
    if _norm(a["value"]) == _norm(b["value"]):
        out = dict(a)
        out["citations"] = _union_cites(a.get("citations") or [], b.get("citations") or [])
        out["confidence"] = max(a.get("confidence") or "medium", b.get("confidence") or "medium", key=_CONF.get)
        out["superseded"] = [*(a.get("superseded") or []), *(b.get("superseded") or [])]
        out["conflicts"] = [*(a.get("conflicts") or []), *(b.get("conflicts") or [])]
        return out
    win, lose, superseded = _pick(a, b, docs)
    out = dict(win)
    if not superseded and _is_prose(a["value"]) and _is_prose(b["value"]):
        return out          # two wordings of a summary aren't a conflict: keep the better-supported one
    loser = {k: lose.get(k) for k in ("value", "citations", "confidence")} | {"superseded": [], "conflicts": []}
    key = "superseded" if superseded else "conflicts"
    out[key] = [*(win.get(key) or []), loser, *(lose.get("superseded") or [] if superseded else [])]
    return out


def merge_items(items: list[dict], cls: type[ItemBase], docs: dict[uuid.UUID, DocMeta]) -> list[dict]:
    by_key: dict[str, dict] = {}
    order: list[str] = []
    for it in items:
        k = it.get("item_key") or cls.key_of(it)
        it["item_key"] = k
        if k not in by_key:
            by_key[k] = it
            order.append(k)
            continue
        cur = by_key[k]
        if _norm(cls.content(cur)) == _norm(cls.content(it)):
            cur["citations"] = _union_cites(cur.get("citations") or [], it.get("citations") or [])
            continue
        win, lose, superseded = _pick(cur, it, docs)
        win = dict(win)
        if superseded:
            src = _source(win, docs)
            # the replaced value is kept on the record: shown struck through as "superseded"
            win["alternatives"] = [*(win.get("alternatives") or []),
                                   {**cls.content(lose), "citations": lose.get("citations") or [],
                                    "superseded_by_document_id": str(src.id) if src else None}]
        else:
            win["alternatives"] = [*(win.get("alternatives") or []),
                                   {**cls.content(lose), "citations": lose.get("citations") or []}]
        by_key[k] = win
    return [by_key[k] for k in order]


def merge(a: dict[str, Any], b: dict[str, Any], model: type[BaseModel], docs: dict[uuid.UUID, DocMeta]) -> dict:
    """Merge two partial results of the same section (only keys present in either are touched)."""
    out = dict(a)
    for name, f in model.model_fields.items():
        if name not in b:
            continue
        tp, va, vb = f.annotation, a.get(name), b.get(name)
        if name not in a or va is None:
            out[name] = vb
        elif is_cited(tp):
            out[name] = merge_cited(va, vb, docs)
        elif (ic := item_class(tp)) is not None:
            out[name] = merge_items([*va, *vb], ic, docs)
        elif is_submodel(tp):
            out[name] = merge(va, vb, tp, docs)
        elif get_origin(tp) is list:
            seen, merged = set(), []
            for x in [*va, *(vb or [])]:
                k = repr(_norm(x))
                if k not in seen:
                    seen.add(k)
                    merged.append(x)
            out[name] = merged
        else:
            out[name] = va if va not in (None, "", []) else vb
    return out


def dedupe(data: dict[str, Any], model: type[BaseModel], docs: dict[uuid.UUID, DocMeta]) -> dict[str, Any]:
    """Merge duplicates inside one result (same item key twice, e.g. a date and its addendum change)."""
    for name, f in model.model_fields.items():
        v = data.get(name)
        if v is None:
            continue
        if (ic := item_class(f.annotation)) is not None:
            data[name] = merge_items(list(v), ic, docs)
        elif is_submodel(f.annotation):
            data[name] = dedupe(v, f.annotation, docs)
    return data


# ------------------------------------------------------------------ citation verification over a result


def _citation_lists(node: Any, out: list[list[dict]]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "citations" and isinstance(v, list):
                out.append(v)
            else:
                _citation_lists(v, out)
    elif isinstance(node, list):
        for x in node:
            _citation_lists(x, out)


def verify_all(session: Session, data: dict[str, Any]) -> None:
    """Verify every citation in place (spec §7.4); values left without a verified citation get confidence low."""
    lists: list[list[dict]] = []
    _citation_lists(data, lists)
    flat = [Citation.model_validate(c) for lst in lists for c in lst]
    checked = iter(cit.verify(session, flat))
    for lst in lists:
        for i in range(len(lst)):
            lst[i] = next(checked).model_dump(mode="json")
    _lower_unverified(data)


def _lower_unverified(node: Any) -> None:
    if isinstance(node, dict):
        if "citations" in node and "confidence" in node and not any(c.get("verified") for c in node["citations"]):
            has_value = node.get("value") is not None if "value" in node else True
            if has_value:
                node["confidence"] = "low"
        for k, v in node.items():
            if k != "citations":
                _lower_unverified(v)
    elif isinstance(node, list):
        for x in node:
            _lower_unverified(x)


__all__ = ["dedupe", "get_args", "merge", "merge_cited", "merge_items", "verify_all"]


# ------------------------------------------------------------------ addenda across runs (spec §7.5)


def _carry_value(prev: dict | None, new: dict | None, docs: dict[uuid.UUID, DocMeta]) -> None:
    """If `new` comes from an addendum later than prev's source and differs, keep prev as superseded."""
    if not prev or not new or prev.get("value") is None or new.get("value") is None:
        return
    if _norm(prev["value"]) == _norm(new["value"]):
        if prev.get("superseded") and not new.get("superseded"):
            new["superseded"] = prev["superseded"]          # history survives later runs
        return
    dp, dn = _source(prev, docs), _source(new, docs)
    if dp and dn and dn.kind == "addendum" and dn.sequence > dp.sequence:
        old = {k: prev.get(k) for k in ("value", "citations", "confidence")} | {"superseded": [], "conflicts": []}
        if all(_norm(s.get("value")) != _norm(prev["value"]) for s in new.get("superseded") or []):
            new["superseded"] = [*(new.get("superseded") or []), old, *(prev.get("superseded") or [])]
        new["conflicts"] = [c for c in new.get("conflicts") or [] if _norm(c.get("value")) != _norm(prev["value"])]


def _carry_items(prev: list[dict], new: list[dict], cls: type[ItemBase], docs: dict[uuid.UUID, DocMeta]) -> None:
    old = {it.get("item_key"): it for it in prev or []}
    for it in new:
        p = old.get(it.get("item_key"))
        if p is None:
            continue
        if _norm(cls.content(p)) == _norm(cls.content(it)):
            kept = [a for a in p.get("alternatives") or [] if a.get("superseded_by_document_id")]
            have = {repr(_norm(a)) for a in it.get("alternatives") or []}
            it["alternatives"] = [*(it.get("alternatives") or []), *(a for a in kept if repr(_norm(a)) not in have)]
            continue
        dp, dn = _source(p, docs), _source(it, docs)
        if dp and dn and dn.kind == "addendum" and dn.sequence > dp.sequence:
            if any(_norm({k: a.get(k) for k in cls.content(p)}) == _norm(cls.content(p)) for a in it.get("alternatives") or []):
                continue
            it["alternatives"] = [*(it.get("alternatives") or []),
                                  {**cls.content(p), "citations": p.get("citations") or [],
                                   "superseded_by_document_id": str(dn.id)}]


def carry_superseded(prev: dict[str, Any], new: dict[str, Any], model: type[BaseModel],
                     docs: dict[uuid.UUID, DocMeta]) -> dict[str, Any]:
    """Addenda precedence across runs: the model often returns only the amended value; the value it replaced
    (from the previous run, sourced from an earlier document) is kept as superseded (FR-13)."""
    for name, f in model.model_fields.items():
        tp, pv, nv = f.annotation, prev.get(name), new.get(name)
        if pv is None or nv is None:
            continue
        if is_cited(tp):
            _carry_value(pv, nv, docs)
        elif (ic := item_class(tp)) is not None:
            _carry_items(pv, nv, ic, docs)
        elif is_submodel(tp):
            carry_superseded(pv, nv, tp, docs)
    return new
