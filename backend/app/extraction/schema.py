"""Model-facing schemas derived from the stored section schemas (single source: schemas/extraction/).

`llm_type(T)` turns a stored type into what the model fills in:
- `Cited[X]`  → `{value, citations: [LLMCitation], confidence}` (no superseded/conflicts: code sets those)
- `ItemBase`  → item fields + `citations` + `confidence` (no item_key/alternatives/superseded: code sets those)
- other models are rebuilt field by field, keeping descriptions (they are part of the prompt).

`to_stored(value, T, refs)` converts the model's output back: doc_ref → document_id, item keys computed.
"""

import re
import types
import typing
import uuid
from functools import cache
from typing import Any, Literal, Union, get_args, get_origin

from pydantic import BaseModel, Field, create_model
from pydantic.fields import FieldInfo

from app.extraction.citations import map_llm_citations
from app.schemas.extraction.common import Cited, Confidence, ItemBase, LLMCitation

# Placeholders small models write instead of null: treated as "Not found in RFP".
_MISSING = re.compile(r"^(|-+|n/?a|none|null|nil|unknown|not[ _-]?(explicitly |clearly )?"
                      r"(found|stated|specified|mentioned|available|given|provided|defined)"
                      r"( in (the )?(rfp|chunks?|documents?|text))?\.?)$", re.IGNORECASE)
_DROP = {"item_key", "superseded_by_document_id", "alternatives", "superseded", "conflicts", "verified"}


def _cited_inner(tp: type) -> Any:
    return tp.model_fields["value"].annotation          # X | None


def _is_model(tp: Any) -> bool:
    return isinstance(tp, type) and issubclass(tp, BaseModel)


@cache
def llm_type(tp: Any) -> Any:
    origin = get_origin(tp)
    if origin in (Union, types.UnionType):
        return Union[tuple(llm_type(a) for a in get_args(tp))]  # noqa: UP007
    if origin is list:
        return list[llm_type(get_args(tp)[0])]
    if origin is dict or origin is Literal or not _is_model(tp):
        return tp
    # (list size caps are added per field below: they bound output length on small models)
    if issubclass(tp, Cited):
        inner = llm_type(_cited_inner(tp))
        return create_model(f"{_name(inner)}Value",
                            value=(inner, Field(description="null when the RFP doesn't state it")),
                            citations=(list[LLMCitation], Field(default_factory=list,
                                                                json_schema_extra={"maxItems": MAX_CITATIONS})),
                            confidence=(Confidence, "medium"))
    fields: dict[str, Any] = {}
    for name, f in tp.model_fields.items():
        if name in _DROP or (issubclass(tp, ItemBase) and name in ("citations", "confidence")):
            continue
        fields[name] = (llm_type(f.annotation), _field_copy(f))
    if issubclass(tp, ItemBase):
        fields["citations"] = (list[LLMCitation], Field(default_factory=list, description="One citation",
                                                        json_schema_extra={"minItems": 1, "maxItems": MAX_ITEM_CITATIONS}))
        fields["confidence"] = (Confidence, "medium")
    return create_model(f"{tp.__name__}Out", **fields)


def _name(tp: Any) -> str:
    args = [a for a in get_args(tp) if a is not type(None)]
    base = args[0] if args else tp
    return getattr(base, "__name__", "Literal" if get_origin(base) is Literal else "Value").capitalize()


MAX_ITEMS = 30          # items per list in one call (map batches can add more)
MAX_STRINGS = 6         # e.g. deliverables, evidence, technologies
MAX_CITATIONS = 2       # single values
MAX_ITEM_CITATIONS = 1  # list items: one short quote is enough to verify, and output tokens are the bottleneck


def _field_copy(f: FieldInfo) -> FieldInfo:
    kw: dict[str, Any] = {"description": f.description} if f.description else {}
    if get_origin(f.annotation) is list:
        inner = get_args(f.annotation)[0]
        kw["json_schema_extra"] = {"maxItems": MAX_ITEMS if _is_model(inner) else MAX_STRINGS}
    if f.default_factory is not None:
        return Field(default_factory=f.default_factory, **kw)
    if not f.is_required():
        return Field(default=f.default, **kw)
    return Field(**kw)


def group_output_model(name: str, section_cls: type[BaseModel], fields: tuple[str, ...],
                       overrides: dict[str, Any] | None = None) -> type[BaseModel]:
    """Output model for one extraction group: the section's top-level `fields`, model-facing."""
    spec: dict[str, Any] = {}
    for f in fields:
        if overrides and f in overrides:
            spec[f] = overrides[f]
            continue
        fi = section_cls.model_fields[f]
        spec[f] = (llm_type(fi.annotation), _field_copy(fi))
    return create_model(f"{name}Out", **spec)


# ------------------------------------------------------------------ model output → stored shape


def to_stored(value: Any, tp: Any, refs: dict[str, uuid.UUID]) -> Any:
    """Convert model output (already validated against llm_type(tp)) to plain data in the stored shape."""
    if value is None:
        return None
    origin = get_origin(tp)
    if origin in (Union, types.UnionType):
        args = [a for a in get_args(tp) if a is not type(None)]
        return to_stored(value, args[0], refs) if len(args) == 1 else _plain(value)
    if origin is list:
        out = [to_stored(v, get_args(tp)[0], refs) for v in value]
        return [o for o in out if o is not None]
    if not _is_model(tp):
        return _plain(value)
    data = value if isinstance(value, dict) else value.model_dump()
    if issubclass(tp, Cited):
        cites = map_llm_citations([LLMCitation.model_validate(c) for c in data.get("citations") or []], refs)
        v = data.get("value")
        if isinstance(v, str) and _MISSING.match(v.strip()):
            v = None
        if v is not None and not cites:
            v = None          # citations are mandatory (CLAUDE.md): an uncited value is a guess, not a finding
        if v is None:
            cites = []
        return {"value": v, "citations": [c.model_dump(mode="json") for c in cites],
                "confidence": data.get("confidence") or "medium", "superseded": [], "conflicts": []}
    out: dict[str, Any] = {}
    for name, f in tp.model_fields.items():
        if name in data and name not in ("citations",):
            out[name] = to_stored(data[name], f.annotation, refs)
    if issubclass(tp, ItemBase):
        cites = map_llm_citations([LLMCitation.model_validate(c) for c in data.get("citations") or []], refs)
        out["citations"] = [c.model_dump(mode="json") for c in cites]
        out["confidence"] = data.get("confidence") or "medium"
        if not cites:
            return None       # an item the model can't cite is dropped (never guessed)
        out["item_key"] = tp.key_of(out)
        out.setdefault("alternatives", [])
        out.setdefault("superseded_by_document_id", None)
    return out


def _plain(v: Any) -> Any:
    if isinstance(v, BaseModel):
        return v.model_dump(mode="json")
    if isinstance(v, uuid.UUID):
        return str(v)
    return v


def item_class(tp: Any) -> type[ItemBase] | None:
    """The ItemBase class of a `list[Item]` annotation, else None."""
    if get_origin(tp) is list:
        inner = get_args(tp)[0]
        if _is_model(inner) and issubclass(inner, ItemBase):
            return inner
    return None


def is_cited(tp: Any) -> bool:
    return _is_model(tp) and issubclass(tp, Cited)


def is_submodel(tp: Any) -> bool:
    return _is_model(tp) and not issubclass(tp, Cited) and not issubclass(tp, ItemBase)


__all__ = ["group_output_model", "is_cited", "is_submodel", "item_class", "llm_type", "to_stored", "typing"]
