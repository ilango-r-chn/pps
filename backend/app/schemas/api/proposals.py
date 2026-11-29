import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.api.common import Timestamps

ProposalStatus = Literal["draft", "processing", "ready", "attention", "archived"]


class ProposalCreate(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    client_name: str | None = Field(default=None, max_length=300)
    submission_date: date | None = None


class ProposalUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=300)
    client_name: str | None = Field(default=None, max_length=300)
    submission_date: date | None = None


class ProposalOut(Timestamps):
    name: str
    client_name: str | None
    submission_date: date | None
    status: ProposalStatus
    created_by: str
    departments: list["ProposalDepartmentOut"] = []


class PersonRef(BaseModel):
    id: str
    name: str


class ProposalDepartmentOut(BaseModel):
    """A department assigned to the proposal, with the people from it (informational)."""

    department_id: uuid.UUID
    name: str
    type: Literal["practice", "delivery"]
    users: list[PersonRef] = []


class ProposalDepartmentIn(BaseModel):
    department_id: uuid.UUID
    user_ids: list[str] = []


class ProposalDepartmentsIn(BaseModel):
    departments: list[ProposalDepartmentIn]


ProposalOut.model_rebuild()
