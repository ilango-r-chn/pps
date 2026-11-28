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
    service_categories: list[str] = []
