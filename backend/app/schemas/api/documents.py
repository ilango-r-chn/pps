import uuid
from typing import Literal

from pydantic import BaseModel

from app.schemas.api.common import Timestamps
from app.schemas.api.jobs import JobOut

DocKind = Literal["main", "annexure", "pricing", "contract", "addendum", "other"]
DocStep = Literal["convert", "parse", "chunk", "index", "classify"]


class DocumentOut(Timestamps):
    proposal_id: uuid.UUID
    label: str                                  # D1, D2… (upload order)
    filename: str
    kind: DocKind
    kind_source: Literal["ai", "user"]
    sequence: int
    page_count: int | None
    text_status: Literal["ok", "low_text", "no_text"] | None
    parse_status: Literal["pending", "done", "failed"]
    parse_error: str | None
    uploaded_by: str
    has_pdf: bool


class UploadErrorOut(BaseModel):
    filename: str
    message: str


class UploadResultOut(BaseModel):
    documents: list[DocumentOut]
    errors: list[UploadErrorOut]


class DocumentUpdate(BaseModel):
    kind: DocKind


class PageTextOut(BaseModel):
    document_id: uuid.UUID
    page_no: int
    text: str


class ReprocessRequest(BaseModel):
    start_step: DocStep = "convert"
    document_ids: list[uuid.UUID] | None = None   # default: all documents of the proposal


class ReprocessOut(BaseModel):
    documents_queued: int


SectionName = Literal["overview", "requirements", "eligibility", "pricing", "penalties", "slas"]


class ExtractRequest(BaseModel):
    sections: list[SectionName] | None = None     # default: all sections


class ExtractOut(BaseModel):
    sections_queued: list[SectionName]


class ProposalJobsOut(BaseModel):
    jobs: list[JobOut]
