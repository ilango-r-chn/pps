"""Identity resolution. Dev mode: X-User-Id header + the users table (spec §2.1), managed in Setup › Users.

config/users.yaml only seeds the first users (`python -m app.seed`). SSO (next phase) replaces only
`resolve_user`; everything else uses `User` and `require()`.
"""

import uuid

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.permissions import Permission, Role, has_permission, permissions_for, qa_answer_owner_roles


class User(BaseModel):
    id: str
    name: str
    email: str | None = None
    roles: list[Role]                      # one role per user (Setup › Users); a list so permissions stay role-set based
    department_id: uuid.UUID | None = None

    def can(self, perm: Permission) -> bool:
        return has_permission(self.roles, perm)

    @property
    def permissions(self) -> set[Permission]:
        return permissions_for(self.roles)

    @property
    def qa_answer_roles(self) -> set[Role]:
        return qa_answer_owner_roles(self.roles)


def _to_user(row) -> User:
    return User(id=row.id, name=row.name, email=row.email, roles=[Role(row.role)], department_id=row.department_id)


def resolve_user(session: Session, user_id: str | None) -> User | None:
    """The active user with this id, or None."""
    from app.db.models import AppUser
    if not user_id:
        return None
    row = session.get(AppUser, user_id)
    return _to_user(row) if row is not None and row.active else None


def user_names(session: Session) -> dict[str, str]:
    """id → name for every user (active or not), to show authors and assignees."""
    from app.db.models import AppUser
    return dict(session.execute(select(AppUser.id, AppUser.name)).all())


def active_users(session: Session) -> list[User]:
    from app.db.models import AppUser
    rows = session.scalars(select(AppUser).where(AppUser.active.is_(True)).order_by(AppUser.name))
    return [_to_user(r) for r in rows]
