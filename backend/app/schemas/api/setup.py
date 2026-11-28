import uuid

from app.auth.permissions import Role
from app.schemas.api.common import Timestamps


class ServiceCategoryOut(Timestamps):
    name: str
    parent_id: uuid.UUID | None
    description: str | None
    active: bool
    sort_order: int


class CommonQuestionOut(Timestamps):
    text: str
    category: str
    owner_role: Role
    guidance: str | None
    sort_order: int
    active: bool
    created_by: str
