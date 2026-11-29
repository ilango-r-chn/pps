"""`python -m app.seed`: load starter departments, users and common questions.

Idempotent: departments match on (type, name), users on id (existing ones are never changed), common questions
on text.
New common questions are queued for the questions index through the outbox. Questions listed under `retired:`
are deleted (and dropped from the index), or deactivated if a proposal already uses them.
"""

from pathlib import Path

import yaml
from sqlalchemy import func, select

from app.db.models import AppUser, CommonQuestion, Department, ProposalQuestion
from app.db.session import session_scope
from app.search import outbox
from app.search.spaces import ensure_active_space
from app.settings import get_settings

SEED_USER = "system"


def seed_departments(session, path: Path) -> int:
    """Add starter departments that don't exist yet (matched on type + name)."""
    data = yaml.safe_load(path.read_text()) or {}
    added = 0
    for type_ in ("practice", "delivery"):
        for i, name in enumerate(data.get(type_, [])):
            exists = session.scalar(select(Department.id).where(Department.type == type_, Department.name == name))
            if exists is None:
                session.add(Department(name=name, type=type_, active=True, sort_order=i))
                added += 1
    session.flush()
    return added


def seed_users(session, path: Path) -> list[str]:
    """Add starter users that don't exist yet (matched on id). Existing users are never changed."""
    raw = yaml.safe_load(path.read_text()) or {}
    depts = {d.name.casefold(): d.id for d in session.scalars(select(Department))}
    added = []
    for u in raw.get("users", []):
        if session.get(AppUser, u["id"]) is not None:
            continue
        role = u.get("role") or (u.get("roles") or ["bid_team"])[0]
        dept = depts.get(str(u.get("department") or "").casefold())
        session.add(AppUser(id=u["id"], name=u["name"], email=u.get("email") or f"{u['id']}@example.com",
                            role=role, department_id=dept, active=True))
        added.append(f"{u['id']} ({role})")
    session.flush()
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
    seed_dir = Path(settings.seed_dir)
    with session_scope() as session:
        ensure_active_space(session)
        d = seed_departments(session, seed_dir / "departments.yaml")
        users = seed_users(session, Path(settings.users_file))
        rd, rx = retire_common_questions(session, seed_dir / "common_questions.yaml")
        q = seed_common_questions(session, seed_dir / "common_questions.yaml")
    print(f"departments added: {d}")
    print(f"users added: {', '.join(users) if users else 'none'} (from {settings.users_file})")
    print(f"common questions retired: {rd} deleted, {rx} deactivated")
    print(f"common questions added: {q} (queued for indexing)")


if __name__ == "__main__":
    main()
