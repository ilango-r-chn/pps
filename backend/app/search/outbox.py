"""Transactional outbox (spec §3.2, design.md §6).

Services call `enqueue(...)` inside their own database transaction. Nothing is written to
OpenSearch here: the `embed` worker drains these rows and does the indexing.
"""

import uuid
from collections.abc import Iterable
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import SearchOutbox
from app.search.spaces import building_space

Op = Literal["upsert", "delete", "update_status"]
EntityType = Literal["chunk", "question", "case_study"]


def enqueue(session: Session, op: Op, entity_type: EntityType, entity_ids: Iterable[uuid.UUID]) -> int:
    """Write outbox rows in the caller's transaction. While a new space is building, target both."""
    target = "both" if building_space(session) is not None else "active"
    rows = [SearchOutbox(op=op, entity_type=entity_type, entity_id=eid, target=target) for eid in entity_ids]
    session.add_all(rows)
    return len(rows)


def pending_count(session: Session, entity_ids: Iterable[uuid.UUID] | None = None) -> int:
    q = select(func.count()).select_from(SearchOutbox).where(SearchOutbox.processed_at.is_(None))
    if entity_ids is not None:
        ids = list(entity_ids)
        if not ids:
            return 0
        q = q.where(SearchOutbox.entity_id.in_(ids))
    return int(session.scalar(q) or 0)


def status(session: Session) -> dict:
    """Summary for Setup → AI models."""
    pending = pending_count(session)
    failing = session.scalar(
        select(func.count()).select_from(SearchOutbox)
        .where(SearchOutbox.processed_at.is_(None), SearchOutbox.last_error.is_not(None))
    ) or 0
    last = session.execute(
        select(SearchOutbox.last_error, SearchOutbox.updated_at)
        .where(SearchOutbox.processed_at.is_(None), SearchOutbox.last_error.is_not(None))
        .order_by(SearchOutbox.updated_at.desc()).limit(1)
    ).first()
    return {
        "pending": pending,
        "failing": int(failing),
        "last_error": last[0] if last else None,
        "last_error_at": last[1].isoformat() if last else None,
    }
