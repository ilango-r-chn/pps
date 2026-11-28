"""Run extraction for one section of a proposal (spec §5.1 extract_*, §7). No Celery/FastAPI here.

For each group of the section: assemble context (batches), call the `extract` purpose once per batch,
convert to the stored shape, verify citations, merge (map-merge + addenda precedence + conflicts). The result
is validated against the section schema and stored as the current `extractions` row; earlier runs are kept
with is_current = false. User overrides live in field_overrides and are never touched here (spec §3.3).
"""

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field, create_model
from sqlalchemy import select, update

from app.ai.errors import StructuredOutputError
from app.ai.gateway import gateway
from app.ai.prompts import ChunkRef, render, version_of
from app.db.base import utcnow
from app.db.models import Chunk, Extraction, Proposal, ServiceCategory
from app.db.session import session_scope
from app.extraction import context as ctx
from app.extraction.groups import GROUP_LABELS, GROUPS_BY_SECTION, SECTION_MODELS, Group
from app.extraction.merge import carry_superseded, dedupe, merge, verify_all
from app.extraction.schema import group_output_model, to_stored
from app.logs import get_logger
from app.schemas.extraction.common import Cited, Confidence, LLMCitation
from app.schemas.extraction.sections import PricingTemplate

log = get_logger(__name__)
SCHEMA_VERSION = "1"
MAX_CATEGORIES = 4
Progress = Callable[[int, str], None]


@dataclass
class RunResult:
    run_id: uuid.UUID
    message: str
    failed_groups: list[str] = field(default_factory=list)


def _categories(session) -> list[str]:
    return list(session.scalars(select(ServiceCategory.name).where(ServiceCategory.active.is_(True))
                                .order_by(ServiceCategory.sort_order)))


_NOT_PAYMENT = re.compile(r"performance (security|bank guarantee)|\bbank guarantee\b|\bpbg\b|earnest money|\bemd\b|"
                          r"security deposit|penalt|liquidated", re.IGNORECASE)


def _clean_payments(data: dict[str, Any]) -> None:
    """Guarantees, deposits and penalties are never payments to the bidder (the small model mixes them in)."""
    if isinstance(data.get("payment_milestones"), list):
        data["payment_milestones"] = [m for m in data["payment_milestones"]
                                      if not _NOT_PAYMENT.search(f"{m.get('name', '')} {m.get('trigger') or ''}")]


def _clean_categories(data: dict[str, Any], allowed: list[str]) -> None:
    by_lower = {c.casefold(): c for c in allowed}
    if isinstance(data.get("service_categories"), list):
        data["service_categories"] = list(dict.fromkeys(
            by_lower[c.casefold()] for c in data["service_categories"] if isinstance(c, str) and c.casefold() in by_lower
        ))[:MAX_CATEGORIES]   # the model lists the best fits first; more than 4 tags stops being informative
    for it in data.get("items") or []:
        if isinstance(it, dict) and it.get("service_category"):
            it["service_category"] = by_lower.get(str(it["service_category"]).casefold())


def _run_group(g: Group, proposal_id: uuid.UUID, model: type[BaseModel], docs: dict, categories: list[str],
               data: dict[str, Any]) -> tuple[dict[str, Any], int]:
    with session_scope() as s:
        ranked = ctx.rank(g, ctx.candidates(s, proposal_id, g, docs), docs)
        batch_refs = [ctx.chunk_refs(b, docs) for b in ctx.batches(ranked, docs)]
    out_model = group_output_model(g.id, model, g.fields)
    refs = {d.label: d.id for d in docs.values()}
    use_categories = "service_categories" in g.fields or "items" in g.fields and g.section == "requirements"
    calls = 0
    for chunks in batch_refs:
        prompt = render("extract.md.j2", task=g.task, notes=list(g.notes),
                        categories=categories if use_categories else [], chunks=chunks).text
        out = gateway.complete_structured("extract", prompt, out_model)
        calls += 1
        part = {f: to_stored(getattr(out, f), model.model_fields[f].annotation, refs) for f in g.fields}
        part = dedupe(part, model, docs)
        with session_scope() as s:
            verify_all(s, part)
        data = merge(data, part, model, docs)
    return data, calls


# ------------------------------------------------------------------ pricing templates (P3)

TEMPLATE_GROUP = Group(
    "P3", "pricing", ("pricing_templates",), "pricing templates",
    ("commercial bid price bid format to be filled by the bidder", "priced bill of quantity BoQ format",
     "rate card format unit rates"),
    ("commercial bid", "price bid", "financial bid", "boq", "bill of quantity", "format", "form", "proforma",
     "annexure", "appendix", "schedule", "attachment", "exhibit"),
    tables_only=True, boost_kinds=("pricing", "annexure"))

TemplateOut = create_model(
    "TemplateOut",
    title=(str, Field(description="Template title as written")),
    table_refs=(list[str], Field(description="`table` ids of the template's parts, e.g. ['T3', 'T4']")),
    instructions=(str | None, Field(default=None, description="Filling instructions written near the table")),
    citations=(list[LLMCitation], Field(default_factory=list)),
    confidence=(Confidence, "medium"),
)
TemplatesOut = create_model("TemplatesOut", templates=(list[TemplateOut], Field(default_factory=list)))


def _run_templates(proposal_id: uuid.UUID, docs: dict) -> tuple[list[dict], int]:
    with session_scope() as s:
        ranked = ctx.rank(TEMPLATE_GROUP, ctx.candidates(s, proposal_id, TEMPLATE_GROUP, docs), docs)
        batches = ctx.batches(ranked, docs)
        table_ids: dict[str, uuid.UUID] = {}
        prompts = []
        for b in batches:
            chunks = []
            for cand in b:
                tid = f"T{len(table_ids) + 1}"
                table_ids[tid] = cand.chunk.id
                d = docs[cand.chunk.document_id]
                chunks.append(ChunkRef(doc_ref=d.label, text=f"[table {tid}]\n{cand.text}", page_start=cand.chunk.page_start,
                                       page_end=cand.chunk.page_end, doc_kind=d.kind,
                                       heading=" > ".join(cand.chunk.heading_path or []) or None))
            prompts.append(render("extract_templates.md.j2", chunks=chunks).text)
    refs = {d.label: d.id for d in docs.values()}
    found: list[dict] = []
    for p in prompts:
        out = gateway.complete_structured("extract", p, TemplatesOut)
        with session_scope() as s:
            for t in out.templates:
                ids = [table_ids[r.strip().upper()] for r in t.table_refs if r.strip().upper() in table_ids]
                if not ids:
                    continue
                parts = s.scalars(select(Chunk).where(Chunk.id.in_(ids))).all()
                parts = sorted(parts, key=lambda c: (c.page_start or 0, c.ordinal))
                item = {"title": t.title.strip(), "document_id": str(parts[0].document_id),
                        "page_start": parts[0].page_start, "page_end": parts[-1].page_end,
                        "table_chunk_ids": [str(c.id) for c in parts], "instructions": t.instructions,
                        "citations": [], "confidence": t.confidence}
                cites = to_stored({"value": "x", "citations": [c.model_dump() for c in t.citations]},
                                  Cited[str], refs)["citations"]
                item["citations"] = cites or [{"document_id": str(parts[0].document_id), "page": parts[0].page_start or 1,
                                               "quote": " ".join(parts[0].text.split()[:20]), "verified": False}]
                item["item_key"] = PricingTemplate.key_of(item)
                found.append(item)
    return found, len(prompts)


# ------------------------------------------------------------------ section run


def run_section(proposal_id: uuid.UUID, section: str, progress: Progress) -> RunResult:
    model = SECTION_MODELS[section]
    groups = GROUPS_BY_SECTION[section]
    run_id = uuid.uuid4()
    with session_scope() as s:
        docs = ctx.documents(s, proposal_id)
        categories = _categories(s)
    if not docs:
        raise RuntimeError("The proposal has no documents")
    data: dict[str, Any] = {}
    failed: list[str] = []
    calls = 0
    steps = len(groups) + (1 if section == "pricing" else 0)
    for i, g in enumerate(groups):
        progress(int(i * 100 / steps), f"Step {i + 1} of {steps}: {GROUP_LABELS[g.id]}")
        try:
            data, n = _run_group(g, proposal_id, model, docs, categories, data)
            calls += n
        except StructuredOutputError as exc:
            log.warning("extract.group_failed", section=section, group=g.id, error=exc.error[:300])
            failed.append(g.id)
    if section == "pricing":
        progress(int(len(groups) * 100 / steps), f"Step {steps} of {steps}: {GROUP_LABELS['P3']}")
        try:
            templates, n = _run_templates(proposal_id, docs)
            calls += n
            with session_scope() as s:
                verify_all(s, {"pricing_templates": templates})
            data = merge(data, {"pricing_templates": templates}, model, docs)
        except StructuredOutputError as exc:
            log.warning("extract.group_failed", section=section, group="P3", error=exc.error[:300])
            failed.append("P3")
    _clean_categories(data, categories)
    _clean_payments(data)
    stored = model.model_validate(data).model_dump(mode="json")

    with session_scope() as s:
        prev = s.scalar(select(Extraction.data).where(Extraction.proposal_id == proposal_id,
                                                      Extraction.section == section, Extraction.is_current.is_(True)))
        if prev:
            stored = carry_superseded(model.model_validate(prev).model_dump(mode="json"), stored, model, docs)
        s.execute(update(Extraction).where(Extraction.proposal_id == proposal_id, Extraction.section == section,
                                           Extraction.is_current.is_(True)).values(is_current=False))
        s.add(Extraction(proposal_id=proposal_id, section=section, schema_version=SCHEMA_VERSION, data=stored,
                         model_purpose="extract", model_id=gateway.info("extract").model_id,
                         prompt_version=version_of("extract.md.j2"), run_id=run_id, is_current=True))
        if section == "overview":
            _fill_proposal(s, proposal_id, stored)
    msg = f"{calls} model call{'s' if calls != 1 else ''}"
    if failed:
        msg += f"; groups {', '.join(failed)} returned unusable output twice"
    return RunResult(run_id, msg, failed)


def _fill_proposal(s, proposal_id: uuid.UUID, overview: dict[str, Any]) -> None:
    """FR-1: client name and submission date are filled from the Overview when the user left them empty."""
    p = s.get(Proposal, proposal_id)
    if p is None:
        return
    name = (overview.get("client") or {}).get("name", {}).get("value")
    if not p.client_name and name:
        p.client_name = str(name)[:300]
    if not p.submission_date:
        for kd in overview.get("key_dates") or []:
            if kd.get("type") == "submission_deadline" and kd.get("date"):
                try:
                    from datetime import date
                    p.submission_date = date.fromisoformat(str(kd["date"])[:10])
                except ValueError:
                    pass
                break
    p.updated_at = utcnow()
