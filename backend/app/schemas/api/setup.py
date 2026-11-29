import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.auth.permissions import Role
from app.schemas.api.common import Timestamps

DepartmentType = Literal["practice", "delivery"]
EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"   # a plain shape check; delivery is not verified


class DepartmentOut(Timestamps):
    name: str
    type: DepartmentType
    active: bool
    sort_order: int


class DepartmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    type: DepartmentType


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    active: bool | None = None


class UserAdminOut(BaseModel):
    """A user as Setup › Users shows it (spec §12.6)."""

    id: str
    name: str
    email: str
    department_id: uuid.UUID | None
    role: Role
    active: bool


class UserIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: str = Field(pattern=EMAIL, max_length=320)
    department_id: uuid.UUID | None = None
    role: Role


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    email: str | None = Field(default=None, pattern=EMAIL, max_length=320)
    department_id: uuid.UUID | None = None
    role: Role | None = None
    active: bool | None = None


class CommonQuestionOut(Timestamps):
    text: str
    category: str
    owner_role: Role
    guidance: str | None
    sort_order: int
    active: bool
    created_by: str
