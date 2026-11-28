"""Search API types (spec §9.2, §11)."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.api.documents import DocKind
from app.schemas.extraction.common import AnswerStatus

SearchMode = Literal["passages", "ask"]


class SearchFilters(BaseModel):
    document_kinds: list[DocKind] = []


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    scope: Literal["proposal", "all"] = "proposal"
    proposal_id: uuid.UUID | None = None          # required when scope = proposal
    mode: SearchMode = "passages"
    filters: SearchFilters = SearchFilters()
    top_k: int | None = Field(default=None, ge=1, le=30)


class CitationOut(BaseModel):
    """A citation resolved for display: label and filename come from PostgreSQL."""

    document_id: uuid.UUID
    document_label: str                            # D1… within its proposal
    filename: str
    proposal_id: uuid.UUID
    page: int
    quote: str
    verified: bool


class PassageOut(BaseModel):
    chunk_id: uuid.UUID
    proposal_id: uuid.UUID
    proposal_name: str
    document_id: uuid.UUID
    document_label: str
    filename: str
    document_kind: DocKind
    page_start: int | None
    page_end: int | None
    heading: str
    text: str                                      # passage text (truncated for display)
    highlights: list[str]                          # fragments; matched terms between \u0002 and \u0003
    score: float                                   # rerank score 0–1


class AnswerOut(BaseModel):
    status: AnswerStatus
    answer: str
    citations: list[CitationOut]
    model_id: str


class SearchResponse(BaseModel):
    query: str
    scope: Literal["proposal", "all"]
    mode: SearchMode
    passages: list[PassageOut]
    answer: AnswerOut | None = None
    took_ms: int
