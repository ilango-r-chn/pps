"""Reconciliation: compare chunk counts per owner in PostgreSQL and OpenSearch; enqueue repairs (design.md §6)."""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import func, select

from app.db.models import Chunk
from app.db.session import session_scope
from app.logs import get_logger
from app.search import outbox
from app.search.client import get_client
from app.settings import get_settings

log = get_logger(__name__)


@dataclass
class ReconcileReport:
    owners_checked: int = 0
    repaired_owners: list[str] = field(default_factory=list)
    orphan_owners: list[str] = field(default_factory=list)


def _os_counts() -> dict[str, int]:
    client = get_client()
    alias = get_settings().alias("chunks")
    counts: dict[str, int] = {}
    after = None
    while True:
        comp = {"size": 1000, "sources": [{"owner": {"terms": {"field": "owner_id"}}}]}
        if after:
            comp["after"] = after
        res = client.search(index=alias, body={"size": 0, "aggs": {"owners": {"composite": comp}}})
        agg = res["aggregations"]["owners"]
        for b in agg["buckets"]:
            counts[b["key"]["owner"]] = b["doc_count"]
        after = agg.get("after_key")
        if not agg["buckets"] or not after:
            break
    return counts


def reconcile() -> ReconcileReport:
    report = ReconcileReport()
    os_counts = _os_counts()
    with session_scope() as session:
        pg_counts = {str(o): n for o, n in session.execute(
            select(Chunk.owner_id, func.count()).group_by(Chunk.owner_id)).all()}
        report.owners_checked = len(pg_counts)
        for owner, n in pg_counts.items():
            if os_counts.get(owner) != n:
                ids = session.scalars(select(Chunk.id).where(Chunk.owner_id == uuid.UUID(owner))).all()
                outbox.enqueue(session, "upsert", "chunk", ids)
                report.repaired_owners.append(owner)
        orphans = set(os_counts) - set(pg_counts)
        for owner in orphans:
            get_client().delete_by_query(index=get_settings().alias("chunks"), conflicts="proceed",
                                         body={"query": {"term": {"owner_id": owner}}})
        report.orphan_owners = sorted(orphans)
    log.info("search.reconciled", checked=report.owners_checked, repaired=len(report.repaired_owners),
             orphans=len(report.orphan_owners))
    return report
