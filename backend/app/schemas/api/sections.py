"""Extracted-section API types (spec §3.3, §11). Section data types come from schemas/extraction (single source)."""

import uuid
from datetime import datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ReviewOut(BaseModel):
    """Review state of one value. Keys in SectionView.review: 'field:<path>' or '<list path>|<item_key>'."""

    status: Literal["edited", "added", "deleted"]
    ai_changed: bool                     # a later AI run reads differently from when the user acted (FR-11)
    ai_value: Any | None = None          # what the AI reads now (when ai_changed)
    edited_by: str
    edited_at: datetime


class GroupStateOut(BaseModel):
    name: str
    can_edit: bool


class RunStateOut(BaseModel):
    status: Literal["not_run", "queued", "running", "done", "failed", "skipped", "cancelled"]
    progress: int
    message: str | None
    error: str | None
    extracted_at: datetime | None
    model_id: str | None


class DocRefOut(BaseModel):
    label: str
    filename: str


class DeletedItemOut(BaseModel):
    path: str
    item_key: str
    item: dict[str, Any]


class SectionView(BaseModel, Generic[T]):
    section: str
    data: T                              # effective values (override, else AI)
    review: dict[str, ReviewOut]         # only values a user touched; absent = extracted value
    deleted: list[DeletedItemOut]        # AI items a user deleted (restorable)
    groups: list[GroupStateOut]
    run: RunStateOut
    documents: dict[uuid.UUID, DocRefOut]
    computed: dict[str, float] = {}      # e.g. payment_total:implementation (pricing)


class FieldUpdate(BaseModel):
    value: Any


class ItemSave(BaseModel):
    path: str                            # list path, e.g. key_dates, evaluation.criteria
    item: dict[str, Any]


class ItemSaved(BaseModel):
    item_key: str


class RevertRequest(BaseModel):
    key: str                             # a SectionView.review key


class PqMet(BaseModel):
    """Eligibility criteria marked met by the team, keyed by the criterion's item_key."""

    met: dict[str, bool]


class ScoreEstimates(BaseModel):
    """Estimated marks per technical evaluation criterion, keyed by the criterion's item_key."""

    estimates: dict[str, float | None]
