"""Identity resolution. Dev mode: X-User-Id header + config/users.yaml (spec §2.1).

SSO (next phase) replaces only `resolve_user`; everything else uses `User` and `require()`.
"""

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel

from app.auth.permissions import Permission, Role, has_permission, permissions_for, qa_answer_owner_roles
from app.settings import get_settings


class User(BaseModel):
    id: str
    name: str
    email: str | None = None
    roles: list[Role]

    def can(self, perm: Permission) -> bool:
        return has_permission(self.roles, perm)

    @property
    def permissions(self) -> set[Permission]:
        return permissions_for(self.roles)

    @property
    def qa_answer_roles(self) -> set[Role]:
        return qa_answer_owner_roles(self.roles)


@lru_cache
def load_users() -> dict[str, User]:
    path = Path(get_settings().users_file)
    raw = yaml.safe_load(path.read_text()) or {}
    users = [User(**u) for u in raw.get("users", [])]
    return {u.id: u for u in users}


def resolve_user(user_id: str | None) -> User | None:
    if not user_id:
        return None
    return load_users().get(user_id)
