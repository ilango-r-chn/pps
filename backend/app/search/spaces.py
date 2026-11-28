"""Embedding spaces (ai-models.md §9.2): PostgreSQL rows naming the physical OpenSearch indexes.

Switching the embedding model to a different space:
1. `sync_configured_space()` sees models.yaml's embedder space ≠ the active space and creates a
   `building` space with new physical indexes (search keeps using the aliases → old indexes).
2. While building, outbox rows target `both`, so new content lands in old and new indexes.
3. The embed worker re-indexes everything into the new indexes (`search.reindex.build_space`),
   then swaps both aliases in one request: new space `active`, old one `retired`.
4. Retired indexes are deleted after RETIRED_KEEP_DAYS (until then, rollback = swap aliases back).
"""

import re
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.registry import get_registry
from app.db.base import utcnow
from app.db.models import EmbeddingSpace
from app.settings import get_settings

RETIRED_KEEP_DAYS = 7


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")


def index_names(space: str, version: int) -> tuple[str, str]:
    prefix = get_settings().opensearch_index_prefix
    s = _slug(space)
    return f"{prefix}-chunks-{s}-v{version}", f"{prefix}-questions-{s}-v{version}"


def configured_embedder() -> tuple[str, str, str, int]:
    """(space, provider, model, dim) of the embedder configured for the `embed` purpose."""
    m = get_registry().resolve("embed")
    dim = int(m.entry.get("dim") or get_settings().embedding_dim)
    return str(m.entry["space"]), m.provider_name, m.model_id, dim


def active_space(session: Session) -> EmbeddingSpace | None:
    return session.scalar(select(EmbeddingSpace).where(EmbeddingSpace.status == "active"))


def building_space(session: Session) -> EmbeddingSpace | None:
    return session.scalar(
        select(EmbeddingSpace).where(EmbeddingSpace.status == "building").order_by(EmbeddingSpace.created_at.desc())
    )


def _new_space(session: Session, status: str) -> EmbeddingSpace:
    name, provider, model, dim = configured_embedder()
    version = int(session.scalar(select(func.max(EmbeddingSpace.version)).where(EmbeddingSpace.name == name)) or 0) + 1
    chunks_index, questions_index = index_names(name, version)
    space = EmbeddingSpace(name=name, provider=provider, model=model, dim=dim, version=version,
                           chunks_index=chunks_index, questions_index=questions_index, status=status,
                           activated_at=utcnow() if status == "active" else None,
                           progress=100 if status == "active" else 0)
    session.add(space)
    session.flush()
    return space


def ensure_active_space(session: Session) -> EmbeddingSpace:
    """Create the first space from models.yaml if none exists."""
    return active_space(session) or _new_space(session, "active")


def sync_configured_space(session: Session) -> EmbeddingSpace | None:
    """If models.yaml's embedder declares a space other than the active one, return the building space
    for it (created if needed). Returns None when no re-index is needed. A building space for an
    older choice is abandoned (retired) if the configuration changed again."""
    active = ensure_active_space(session)
    name = configured_embedder()[0]
    building = building_space(session)
    if name == active.name:
        if building is not None:      # configuration switched back: drop the half-built space
            building.status, building.retired_at = "retired", utcnow()
        return None
    if building is not None and building.name == name:
        return building
    if building is not None:
        building.status, building.retired_at = "retired", utcnow()
        session.flush()
    return _new_space(session, "building")


def activate(session: Session, space: EmbeddingSpace) -> EmbeddingSpace | None:
    """Mark `space` active and the previous active space retired. Aliases are swapped by the caller."""
    old = active_space(session)
    if old is not None and old.id != space.id:
        old.status, old.retired_at = "retired", utcnow()
        session.flush()   # partial unique index: only one active space
    space.status, space.activated_at, space.progress = "active", utcnow(), 100
    return old


def expired_retired(session: Session) -> list[EmbeddingSpace]:
    cutoff = utcnow() - timedelta(days=RETIRED_KEEP_DAYS)
    return list(session.scalars(select(EmbeddingSpace).where(
        EmbeddingSpace.status == "retired", EmbeddingSpace.retired_at < cutoff)))
