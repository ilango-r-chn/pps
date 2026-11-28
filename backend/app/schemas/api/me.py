from pydantic import BaseModel

from app.auth.permissions import Permission, Role


class UserOut(BaseModel):
    id: str
    name: str
    email: str | None = None
    roles: list[Role]


class MeOut(UserOut):
    permissions: list[Permission]
    qa_answer_owner_roles: list[Role]   # owner roles whose answers this user may edit (spec §2.2)
    auth_mode: str
