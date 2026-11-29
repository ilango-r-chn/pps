"""Case study library API types (spec §3.6, §4.6, §11)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.extraction.case_study import CaseStudyCard

FileStatus = Literal["queued", "processing", "ready", "duplicate", "version_conflict", "failed", "skipped"]


class BatchOut(BaseModel):
    id: uuid.UUID
    filename: str
    status: Literal["uploaded", "unpacking", "processing", "done", "failed"]
    total_files: int
    ready: int
    duplicates: int
    failed: int
    counts: dict[str, int] = {}          # files per status
    error: str | None
    uploaded_by: str
    uploaded_by_name: str | None = None
    created_at: datetime


class BatchFileOut(BaseModel):
    id: uuid.UUID
    path_in_zip: str
    filename: str
    ext: str
    status: FileStatus
    error: str | None
    case_study_id: uuid.UUID | None
    case_study_title: str | None = None
    conflict_case_study_id: uuid.UUID | None
    conflict_title: str | None = None


class BatchDetailOut(BatchOut):
    files: list[BatchFileOut]


class DeptRef(BaseModel):
    id: uuid.UUID
    name: str


class CaseStudyItem(BaseModel):
    id: uuid.UUID
    title: str
    filename: str
    client_display_name: str | None
    client_confidential: bool
    industry: str | None
    region: str | None
    country: str | None
    year: int | None
    technologies: list[str] = []
    departments: list[DeptRef] = []
    status: Literal["active", "archived", "review"]
    review_reason: str | None
    page_count: int | None
    updated_at: datetime


class CaseStudyFacets(BaseModel):
    industries: list[str] = []
    countries: list[str] = []
    technologies: list[str] = []
    years: list[int] = []


class CaseStudyList(BaseModel):
    items: list[CaseStudyItem]
    facets: CaseStudyFacets


class CaseStudyOut(CaseStudyItem):
    card: CaseStudyCard | None              # effective card (AI card with Practice edits over it)
    edited_fields: list[str] = []           # card fields a Practice user changed
    departments_edited: bool
    source_file_id: uuid.UUID | None
    batch_id: uuid.UUID | None = None


class CardUpdate(BaseModel):
    """Practice edits (FR-41). Only the fields sent change; department_ids replaces the departments."""

    title: str | None = Field(default=None, max_length=300)
    client_display_name: str | None = None
    client_confidential: bool | None = None
    industry: str | None = None
    region: str | None = None
    country: str | None = None
    technologies: list[str] | None = None
    scope_summary: str | None = Field(default=None, max_length=2000)
    scale: dict[str, str] | None = None
    team_size: int | None = None
    duration_months: int | None = None
    year: int | None = Field(default=None, ge=1990, le=2100)
    outcomes: list[str] | None = None
    department_ids: list[uuid.UUID] | None = None


class ResolveIn(BaseModel):
    action: Literal["replace", "keep_both"]


class PageOut(BaseModel):
    page_no: int
    text: str
