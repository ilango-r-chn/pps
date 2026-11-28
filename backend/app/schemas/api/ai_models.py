import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.api.common import ORMModel
from app.schemas.api.jobs import JobOut


class PurposeModelOut(BaseModel):
    purpose: str
    description: str
    model_key: str | None = None
    model_id: str | None = None
    provider: str | None = None
    provider_kind: str | None = None
    external: bool = False
    overridden: bool = False
    context_window: int | None = None
    input_budget: int | None = None
    max_concurrency: int | None = None
    dim: int | None = None
    space: str | None = None
    error: str | None = None


class EmbeddingSpaceOut(ORMModel):
    id: uuid.UUID
    name: str
    provider: str
    model: str
    dim: int
    version: int
    chunks_index: str
    questions_index: str
    status: Literal["building", "active", "retired"]
    progress: int
    activated_at: datetime | None
    retired_at: datetime | None


class OutboxStatusOut(BaseModel):
    pending: int
    failing: int
    last_error: str | None
    last_error_at: str | None


class AiModelsOut(BaseModel):
    active_profile: str
    overrides: dict[str, str]
    data_leaves_network: bool
    problems: list[str]
    purposes: list[PurposeModelOut]
    configured_space: str | None
    spaces: list[EmbeddingSpaceOut]
    reindex_job: JobOut | None
    outbox: OutboxStatusOut
