"""Setup → AI models (FR-31): active profile, purpose → model, embedding spaces, search outbox status.
Reads configuration through the registry only; no model SDK is imported here."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.registry import PURPOSE_DESCRIPTIONS, PURPOSES, RegistryError, get_registry
from app.db.models import EmbeddingSpace, Job
from app.search import outbox
from app.search.spaces import configured_embedder


def overview(session: Session) -> dict:
    reg = get_registry()
    purposes = []
    for p in PURPOSES:
        try:
            m = reg.resolve(p)
        except RegistryError as exc:
            purposes.append({"purpose": p, "description": PURPOSE_DESCRIPTIONS[p], "error": str(exc)})
            continue
        purposes.append({
            "purpose": p, "description": PURPOSE_DESCRIPTIONS[p], "model_key": m.key, "model_id": m.model_id,
            "provider": m.provider_name, "provider_kind": m.provider_kind, "external": m.external,
            "overridden": m.overridden, "context_window": m.entry.get("context_window"),
            "input_budget": m.input_budget(), "max_concurrency": m.max_concurrency if m.kind == "llm" else None,
            "dim": m.entry.get("dim"), "space": m.entry.get("space"), "error": None,
        })
    spaces = session.scalars(select(EmbeddingSpace).order_by(EmbeddingSpace.created_at.desc()).limit(6)).all()
    try:
        configured_space = configured_embedder()[0]
    except RegistryError:
        configured_space = None
    reindex_job = session.scalar(select(Job).where(Job.type == "search.reindex").order_by(Job.created_at.desc()).limit(1))
    return {
        "active_profile": reg.active_profile,
        "overrides": reg.overrides,
        "data_leaves_network": any(x.get("external") for x in purposes),
        "problems": reg.validate(),
        "purposes": purposes,
        "configured_space": configured_space,
        "spaces": spaces,
        "reindex_job": reindex_job,
        "outbox": outbox.status(session),
    }
