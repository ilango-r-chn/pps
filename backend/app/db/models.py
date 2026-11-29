"""SQLAlchemy models for every table in spec §3.

PostgreSQL is the source of truth. Enumerations are stored as text with CHECK constraints
(easier to evolve through Alembic than native enum types).
"""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _check(column: str, values: tuple[str, ...]) -> CheckConstraint:
    allowed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=f"{column}_valid")


ROLES = ("bid_team", "delivery", "practice")

# ---------------------------------------------------------------- 3.1 Proposals and documents

PROPOSAL_STATUS = ("draft", "processing", "ready", "attention", "archived")
DOC_KIND = ("main", "annexure", "pricing", "contract", "addendum", "other")


class Proposal(Base):
    __tablename__ = "proposals"
    __table_args__ = (_check("status", PROPOSAL_STATUS),)

    name: Mapped[str] = mapped_column(String(300))
    client_name: Mapped[str | None] = mapped_column(String(300))
    submission_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    created_by: Mapped[str] = mapped_column(String(100))
    # The team's estimated marks per technical evaluation criterion: {criterion item_key: marks} (spec §3.1)
    score_estimates: Mapped[dict[str, float]] = mapped_column(JSONB, default=dict, server_default="{}")
    # Eligibility / pre-qualification criteria the team marks as met, by hand: {criterion item_key: true}
    pq_met: Mapped[dict[str, bool]] = mapped_column(JSONB, default=dict, server_default="{}")


class ProposalDocument(Base):
    __tablename__ = "proposal_documents"
    __table_args__ = (
        _check("kind", DOC_KIND),
        _check("kind_source", ("ai", "user")),
        _check("text_status", ("ok", "low_text", "no_text")),
        _check("parse_status", ("pending", "done", "failed")),
        UniqueConstraint("proposal_id", "sha256", name="uq_proposal_documents_proposal_sha"),
    )

    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(500))
    kind: Mapped[str] = mapped_column(String(20), default="other")
    kind_source: Mapped[str] = mapped_column(String(10), default="ai")
    sequence: Mapped[int] = mapped_column(Integer)
    original_key: Mapped[str] = mapped_column(String(500))
    pdf_key: Mapped[str | None] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int | None] = mapped_column(Integer)
    text_status: Mapped[str | None] = mapped_column(String(10))
    parse_status: Mapped[str] = mapped_column(String(10), default="pending")
    parse_error: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[str] = mapped_column(String(100))


class DocumentPage(Base):
    """Page text for documents (proposal documents and case studies share this table via document_id)."""

    __tablename__ = "document_pages"
    __table_args__ = (UniqueConstraint("document_id", "page_no", name="uq_document_pages_doc_page"),)

    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    page_no: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text, default="")


# ---------------------------------------------------------------- 3.2 Chunks and search index


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        _check("owner_type", ("proposal_document", "case_study")),
        _check("element_type", ("text", "table", "list", "slide", "card")),
        Index("ix_chunks_owner", "owner_type", "owner_id"),
    )

    owner_type: Mapped[str] = mapped_column(String(30))
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    ordinal: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    heading_path: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    page_start: Mapped[int | None] = mapped_column(Integer)
    page_end: Mapped[int | None] = mapped_column(Integer)
    element_type: Mapped[str] = mapped_column(String(10), default="text")
    token_count: Mapped[int] = mapped_column(Integer, default=0)
    table_cells: Mapped[Any | None] = mapped_column(JSONB)
    content_hash: Mapped[str] = mapped_column(String(64))


class EmbeddingSpace(Base):
    __tablename__ = "embedding_spaces"
    __table_args__ = (
        _check("status", ("building", "active", "retired")),
        UniqueConstraint("name", "version", name="uq_embedding_spaces_name_version"),
        # Exactly one active space.
        Index("uq_embedding_spaces_one_active", "status", unique=True,
              postgresql_where="status = 'active'"),
    )

    name: Mapped[str] = mapped_column(String(100))
    provider: Mapped[str] = mapped_column(String(50))
    model: Mapped[str] = mapped_column(String(200))
    dim: Mapped[int] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer, default=1)
    chunks_index: Mapped[str] = mapped_column(String(200))
    questions_index: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(10), default="building")
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    progress: Mapped[int] = mapped_column(Integer, default=0)


class SearchOutbox(Base):
    __tablename__ = "search_outbox"
    __table_args__ = (
        _check("op", ("upsert", "delete", "update_status")),
        _check("entity_type", ("chunk", "question", "case_study")),
        _check("target", ("active", "building", "both")),
        Index("ix_search_outbox_pending", "created_at", postgresql_where="processed_at IS NULL"),
        Index("ix_search_outbox_entity", "entity_type", "entity_id"),
    )

    op: Mapped[str] = mapped_column(String(15))
    entity_type: Mapped[str] = mapped_column(String(15))
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    target: Mapped[str] = mapped_column(String(10), default="active")
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------- 3.3 Extracted sections

# requirements = the Scope screen (spec §4.4); eligibility/penalties/slas added in migration 0002.
SECTIONS = ("overview", "pricing", "requirements", "eligibility", "penalties", "slas")


class Extraction(Base):
    __tablename__ = "extractions"
    __table_args__ = (
        _check("section", SECTIONS),
        Index("ix_extractions_current", "proposal_id", "section", postgresql_where="is_current"),
    )

    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), index=True)
    section: Mapped[str] = mapped_column(String(20))
    schema_version: Mapped[str] = mapped_column(String(20))
    data: Mapped[Any] = mapped_column(JSONB)
    model_purpose: Mapped[str] = mapped_column(String(20))
    model_id: Mapped[str] = mapped_column(String(200))
    prompt_version: Mapped[str | None] = mapped_column(String(50))
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)


class FieldOverride(Base):
    __tablename__ = "field_overrides"
    __table_args__ = (
        _check("section", SECTIONS),
        _check("status", ("edited", "deleted", "added")),
        UniqueConstraint("proposal_id", "section", "item_key", "field", name="uq_field_overrides_target"),
    )

    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), index=True)
    section: Mapped[str] = mapped_column(String(20))
    item_key: Mapped[str] = mapped_column(String(300))
    field: Mapped[str] = mapped_column(String(100))
    value: Mapped[Any | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(10))
    ai_value_at_edit: Mapped[Any | None] = mapped_column(JSONB)
    edited_by: Mapped[str] = mapped_column(String(100))


# ---------------------------------------------------------------- 3.4 Q&A


class CommonQuestion(Base):
    __tablename__ = "common_questions"
    __table_args__ = (_check("owner_role", ROLES),)

    text: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(100))
    owner_role: Mapped[str] = mapped_column(String(20))
    guidance: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str] = mapped_column(String(100))


class ProposalQuestion(Base):
    __tablename__ = "proposal_questions"
    __table_args__ = (
        _check("source", ("common", "manual", "ai_suggested")),
        _check("owner_role", ROLES),
        _check("answer_status", ("pending", "answered", "partial", "not_found", "failed")),
    )

    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(15))
    common_question_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("common_questions.id"))
    text: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(100))
    owner_role: Mapped[str] = mapped_column(String(20))
    guidance: Mapped[str | None] = mapped_column(Text)
    answer_status: Mapped[str] = mapped_column(String(10), default="pending")
    answer_text: Mapped[str | None] = mapped_column(Text)
    citations: Mapped[Any] = mapped_column(JSONB, default=list)
    answer_model_id: Mapped[str | None] = mapped_column(String(200))
    answer_edited: Mapped[bool] = mapped_column(Boolean, default=False)
    pending_answer: Mapped[Any | None] = mapped_column(JSONB)  # spec §8.1 step 4: alternative for edited answers
    answer_error: Mapped[str | None] = mapped_column(Text)
    # Set when an answer is wanted (added, synced, regenerated); the answering task clears it (spec §8.1).
    answer_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(100))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str] = mapped_column(String(100))


class QuestionSuggestion(Base):
    __tablename__ = "question_suggestions"
    __table_args__ = (
        _check("status", ("suggested", "accepted", "rejected", "auto_duplicate")),
        _check("owner_role", ROLES),
    )

    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(100))
    owner_role: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(15), default="suggested")
    duplicate_of_ref: Mapped[str | None] = mapped_column(String(100))
    duplicate_of_text: Mapped[str | None] = mapped_column(Text)
    similarity: Mapped[float | None] = mapped_column(Float)
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))


# ---------------------------------------------------------------- 3.5 Key Considerations

KC_CATEGORY = ("commercial", "delivery", "technical", "compliance", "timeline", "staffing", "risk", "other")


class KeyConsideration(Base):
    __tablename__ = "key_considerations"
    __table_args__ = (_check("category", KC_CATEGORY), _check("source", ("search", "manual")))

    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(500))
    query: Mapped[str | None] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    citations: Mapped[Any] = mapped_column(JSONB, default=list)
    category: Mapped[str] = mapped_column(String(20), default="other")
    note: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(10), default="search")
    created_by: Mapped[str] = mapped_column(String(100))


# ---------------------------------------------------------------- 3.6 Case studies


class CaseStudyBatch(Base):
    __tablename__ = "case_study_batches"
    __table_args__ = (_check("status", ("uploaded", "unpacking", "processing", "done", "failed")),)

    filename: Mapped[str] = mapped_column(String(500))
    storage_key: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(15), default="uploaded")
    total_files: Mapped[int] = mapped_column(Integer, default=0)
    ready: Mapped[int] = mapped_column(Integer, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[str] = mapped_column(String(100))


class CaseStudyFile(Base):
    __tablename__ = "case_study_files"
    __table_args__ = (
        _check("status", ("queued", "processing", "ready", "duplicate", "version_conflict", "failed", "skipped")),
    )

    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("case_study_batches.id", ondelete="CASCADE"), index=True)
    path_in_zip: Mapped[str] = mapped_column(String(1000))
    filename: Mapped[str] = mapped_column(String(500))
    ext: Mapped[str] = mapped_column(String(10))
    sha256: Mapped[str | None] = mapped_column(String(64))
    storage_key: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    error: Mapped[str | None] = mapped_column(Text)
    case_study_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    conflict_case_study_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class CaseStudy(Base):
    __tablename__ = "case_studies"
    __table_args__ = (_check("status", ("active", "archived", "review")),)

    title: Mapped[str] = mapped_column(String(500))
    filename: Mapped[str] = mapped_column(String(500))
    source_file_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("case_study_files.id"))
    original_key: Mapped[str] = mapped_column(String(500))
    pdf_key: Mapped[str | None] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    page_count: Mapped[int | None] = mapped_column(Integer)
    card: Mapped[Any | None] = mapped_column(JSONB)
    card_overrides: Mapped[Any] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(10), default="active")
    review_reason: Mapped[str | None] = mapped_column(String(100))
    year: Mapped[int | None] = mapped_column(Integer)
    # Practice departments the case study belongs to (library filter; not used in matching). Pre-filled by the AI
    # card; once a Practice user edits them, re-running the card never changes them.
    department_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    departments_edited: Mapped[bool] = mapped_column(Boolean, default=False)


# ---------------------------------------------------------------- 3.7 Requirements and matching


class MatchRun(Base):
    __tablename__ = "match_runs"
    __table_args__ = (_check("status", ("queued", "running", "done", "failed")),)

    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), index=True)
    space_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("embedding_spaces.id"))
    params: Mapped[Any] = mapped_column(JSONB, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(10), default="queued")


class CaseStudyMatch(Base):
    __tablename__ = "case_study_matches"
    __table_args__ = (
        _check("status", ("suggested", "mapped", "dismissed")),
        Index("ix_case_study_matches_pair", "proposal_id", "case_study_id"),
    )

    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), index=True)
    case_study_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("case_studies.id", ondelete="CASCADE"))
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("match_runs.id", ondelete="CASCADE"))
    score: Mapped[float] = mapped_column(Float)
    coverage: Mapped[float] = mapped_column(Float)
    strength: Mapped[float] = mapped_column(Float)
    metadata_boost: Mapped[float] = mapped_column(Float)
    per_requirement: Mapped[Any] = mapped_column(JSONB, default=list)
    rationale: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="suggested")
    mapped_requirement_keys: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    status_by: Mapped[str | None] = mapped_column(String(100))
    is_new: Mapped[bool] = mapped_column(Boolean, default=False)


# ---------------------------------------------------------------- 3.8 Setup and jobs


DEPARTMENT_TYPES = ("practice", "delivery")


class Department(Base):
    """Practice departments (Pre-Sales, Cloud…) and delivery departments (India, APAC…). Set up by hand (spec §3.8)."""

    __tablename__ = "departments"
    __table_args__ = (_check("type", DEPARTMENT_TYPES), UniqueConstraint("type", "name", name="uq_departments_type_name"))

    name: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class AppUser(Base):
    """People who use the app (spec §2.1, §3.8): name, email, one department, one role. Ids are readable slugs
    (u-asha) because edits, Key Considerations and jobs store them."""

    __tablename__ = "users"
    __table_args__ = (_check("role", ROLES),)

    id: Mapped[str] = mapped_column(String(100), primary_key=True)  # type: ignore[assignment]
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), unique=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    role: Mapped[str] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ProposalDepartment(Base):
    """A department assigned to a proposal by the Bid Team, with the people from it (informational, spec §12.2)."""

    __tablename__ = "proposal_departments"
    __table_args__ = (UniqueConstraint("proposal_id", "department_id", name="uq_proposal_departments_dept"),)

    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), index=True)
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"))
    user_ids: Mapped[list[str]] = mapped_column(ARRAY(String(100)), default=list)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


JOB_STATUS = ("queued", "running", "done", "failed", "skipped", "cancelled")


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        _check("status", JOB_STATUS),
        Index("ix_jobs_target", "target_type", "target_id"),
    )

    type: Mapped[str] = mapped_column(String(50))
    target_type: Mapped[str | None] = mapped_column(String(30))
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    step: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(10), default="queued")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    celery_task_id: Mapped[str | None] = mapped_column(String(100))
    created_by: Mapped[str | None] = mapped_column(String(100))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
