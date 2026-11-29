"""Matching API types (spec §3.7, §11)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.api.case_studies import DeptRef


class EvidenceOut(BaseModel):
    chunk_id: uuid.UUID
    page: int | None
    element_type: str | None = None
    snippet: str


class RequirementMatchOut(BaseModel):
    requirement_key: str
    requirement_text: str
    score: float
    covered: bool
    evidence: list[EvidenceOut] = []


class MatchOut(BaseModel):
    id: uuid.UUID
    case_study_id: uuid.UUID
    title: str
    filename: str
    client_display_name: str | None
    client_confidential: bool
    industry: str | None
    country: str | None
    region: str | None
    year: int | None
    technologies: list[str] = []
    departments: list[DeptRef] = []
    score: float
    coverage: float
    strength: float
    metadata_boost: float
    requirements: list[RequirementMatchOut]
    rationale: str | None
    status: Literal["suggested", "mapped", "dismissed"]
    mapped_requirement_keys: list[str]
    status_by: str | None
    status_by_name: str | None = None
    is_new: bool


class RequirementOut(BaseModel):
    key: str
    text: str
    must_have: bool
    covering: int              # case studies covering it (score ≥ threshold) among the listed matches
    best: float                # best score among them


class RunOut(BaseModel):
    id: uuid.UUID
    status: Literal["queued", "running", "done", "failed"]
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None = None
    progress: int = 0
    message: str | None = None


class MatchesOut(BaseModel):
    run: RunOut | None              # the latest run (any status)
    matched_at: datetime | None     # when the listed matches were computed
    threshold: float
    requirements: list[RequirementOut]
    matches: list[MatchOut]
    library_size: int               # active case studies


class MatchUpdate(BaseModel):
    status: Literal["suggested", "mapped", "dismissed"] | None = None
    mapped_requirement_keys: list[str] | None = None
