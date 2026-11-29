"""Q&A API types (spec §3.4, §11)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.auth.permissions import Role
from app.schemas.api.search import CitationOut

AnswerStatus = Literal["pending", "answered", "partial", "not_found", "failed"]
Source = Literal["common", "manual", "ai_suggested"]


class PendingAnswerOut(BaseModel):
    """A regenerated answer waiting for the user's choice, because the current answer was edited (spec §8.1)."""

    status: Literal["answered", "partial", "not_found"]
    text: str
    citations: list[CitationOut] = []


class QuestionOut(BaseModel):
    id: uuid.UUID
    proposal_id: uuid.UUID
    source: Source
    common_question_id: uuid.UUID | None
    text: str
    category: str
    owner_role: Role
    guidance: str | None
    answer_status: AnswerStatus
    answer_text: str | None
    citations: list[CitationOut] = []
    answer_model_id: str | None
    answer_edited: bool
    pending_answer: PendingAnswerOut | None = None
    answer_error: str | None
    reviewed_by: str | None
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None
    created_by: str
    created_by_name: str | None = None
    in_queue: bool                       # an answer is being (re)generated
    can_answer: bool                     # this user may edit/regenerate/review (owner-role scope, spec §2.2)
    can_delete: bool
    created_at: datetime


class QuestionCreate(BaseModel):
    text: str = Field(min_length=5, max_length=500)
    category: str = Field(min_length=1, max_length=100)
    owner_role: Role | None = None       # default: the adding user's role (FR-25)
    guidance: str | None = Field(default=None, max_length=500)


class QuestionUpdate(BaseModel):
    answer_text: str | None = Field(default=None, max_length=8000)
    reviewed: bool | None = None
    use_pending_answer: bool | None = None
    dismiss_pending_answer: bool | None = None


class DuplicateCheckIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    exclude_id: uuid.UUID | None = None


class DuplicateMatchOut(BaseModel):
    ref: str
    ref_type: Literal["common", "proposal", "suggestion"]
    text: str
    similarity: float


class SuggestionOut(BaseModel):
    id: uuid.UUID
    text: str
    category: str
    owner_role: Role
    reason: str | None
    status: Literal["suggested", "accepted", "rejected", "auto_duplicate"]
    duplicate_of_text: str | None
    similarity: float | None
    run_id: uuid.UUID
    created_at: datetime


class CommonQuestionIn(BaseModel):
    text: str = Field(min_length=5, max_length=500)
    category: str = Field(min_length=1, max_length=100)
    owner_role: Role
    guidance: str | None = Field(default=None, max_length=500)


class CommonQuestionUpdate(BaseModel):
    text: str | None = Field(default=None, min_length=5, max_length=500)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    owner_role: Role | None = None
    guidance: str | None = Field(default=None, max_length=500)
    active: bool | None = None


class ReorderIn(BaseModel):
    ids: list[uuid.UUID]


class QueuedOut(BaseModel):
    queued: int                          # questions now waiting for an answer
    job_id: uuid.UUID | None = None
