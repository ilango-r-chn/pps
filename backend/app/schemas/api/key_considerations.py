"""Key Considerations API types (spec §3.5, §9.2, FR-36 to FR-38)."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.api.common import Timestamps
from app.schemas.api.search import CitationOut

KcCategory = Literal["commercial", "delivery", "technical", "compliance", "timeline", "staffing", "risk", "other"]


class CitationIn(BaseModel):
    document_id: uuid.UUID
    page: int
    quote: str = Field(max_length=1000)


class KeyConsiderationCreate(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    query: str | None = Field(default=None, max_length=500)
    answer: str | None = Field(default=None, max_length=20000)
    citations: list[CitationIn] = []               # re-verified on save; `verified` is never taken from clients
    category: KcCategory = "other"
    note: str | None = Field(default=None, max_length=5000)
    source: Literal["search", "manual"] = "search"


class KeyConsiderationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    category: KcCategory | None = None
    note: str | None = Field(default=None, max_length=5000)


class KeyConsiderationOut(Timestamps):
    proposal_id: uuid.UUID
    title: str
    query: str | None
    answer: str | None
    citations: list[CitationOut]
    category: KcCategory
    note: str | None
    source: Literal["search", "manual"]
    created_by: str
    created_by_name: str
    can_edit: bool                                 # author, or Bid Team (kc.manage_any)


class CategorySuggestRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


class CategorySuggestOut(BaseModel):
    category: KcCategory
