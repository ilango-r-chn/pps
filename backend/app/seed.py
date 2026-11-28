"""`python -m app.seed`: validate dev users, load service categories and starter common questions.

Idempotent: categories match on (name, parent); common questions match on text.
New common questions are queued for the questions index through the outbox. Questions listed under `retired:`
are deleted (and dropped from the index), or deactivated if a proposal already uses them.
"""

from pathlib import Path

import yaml
from sqlalchemy import func, select

from app.auth.identity import load_users
from app.db.models import CommonQuestion, ProposalQuestion, ServiceCategory
from app.db.session import session_scope
from app.search import outbox
from app.search.spaces import ensure_active_space
from app.settings import get_settings

SEED_USER = "system"


def seed_categories(session, path: Path) -> int:
    data = yaml.safe_load(path.read_text()) or {}
    added = 0
    for i, cat in enumerate(data.get("categories", [])):
        parent = session.scalar(select(ServiceCategory).where(
            ServiceCategory.name == cat["name"], ServiceCategory.parent_id.is_(None)))
        if parent is None:
            parent = ServiceCategory(name=cat["name"], sort_order=i * 100, description=cat.get("description"))
            session.add(parent)
            session.flush()
            added += 1
        for j, child in enumerate(cat.get("children", [])):
            exists = session.scalar(select(ServiceCategory.id).where(
                ServiceCategory.name == child, ServiceCategory.parent_id == parent.id))
            if exists is None:
                session.add(ServiceCategory(name=child, parent_id=parent.id, sort_order=i * 100 + j + 1))
                added += 1
    return added


def seed_common_questions(session, path: Path) -> int:
    data = yaml.safe_load(path.read_text()) or {}
    existing = {t.strip().lower() for t in session.scalars(select(CommonQuestion.text))}
    next_order = len(existing)
    new = []
    for q in data.get("questions", []):
        if q["text"].strip().lower() in existing:
            continue
        cq = CommonQuestion(text=q["text"].strip(), category=q["category"], owner_role=q["owner_role"],
                            guidance=q.get("guidance"), sort_order=next_order, active=True, created_by=SEED_USER)
        next_order += 1
        session.add(cq)
        new.append(cq)
    session.flush()
    outbox.enqueue(session, "upsert", "question", [q.id for q in new])
    return len(new)


def retire_common_questions(session, path: Path) -> tuple[int, int]:
    """Remove common questions listed under `retired:`; returns (deleted, deactivated)."""
    retired = {t.strip().lower() for t in (yaml.safe_load(path.read_text()) or {}).get("retired", [])}
    deleted, deactivated = [], 0
    for cq in session.scalars(select(CommonQuestion)):
        if cq.text.strip().lower() not in retired:
            continue
        used = session.scalar(select(func.count()).select_from(ProposalQuestion)
                              .where(ProposalQuestion.common_question_id == cq.id))
        if used:
            if cq.active:
                cq.active = False
                deactivated += 1
                outbox.enqueue(session, "upsert", "question", [cq.id])  # index carries the active flag
        else:
            deleted.append(cq.id)
            session.delete(cq)
    session.flush()
    outbox.enqueue(session, "delete", "question", deleted)
    remaining = session.scalars(select(CommonQuestion).order_by(CommonQuestion.sort_order))
    for i, cq in enumerate(remaining):  # close the gaps left in the ordering
        cq.sort_order = i
    return len(deleted), deactivated


def main() -> None:
    settings = get_settings()
    users = load_users()
    print(f"users: {len(users)} from {settings.users_file} → " +
          ", ".join(f"{u.id} ({'+'.join(u.roles)})" for u in users.values()))
    seed_dir = Path(settings.seed_dir)
    with session_scope() as session:
        ensure_active_space(session)
        c = seed_categories(session, seed_dir / "service_categories.yaml")
        rd, rx = retire_common_questions(session, seed_dir / "common_questions.yaml")
        q = seed_common_questions(session, seed_dir / "common_questions.yaml")
    print(f"service categories added: {c}")
    print(f"common questions retired: {rd} deleted, {rx} deactivated")
    print(f"common questions added: {q} (queued for indexing)")


if __name__ == "__main__":
    main()
