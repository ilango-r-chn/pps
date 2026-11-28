"""Shared extraction types (spec §4.1, §4.5).

Two shapes for citations:
- `LLMCitation` is what the model returns: `doc_ref` is the short label used in the prompt (D1, D2…).
- `Citation` is what we store and serve: code maps `doc_ref` → `document_id`, and `verified` is set by
  citation verification (spec §7.4), never by the model.
"""

import re
import unicodedata
import uuid
from typing import Any, ClassVar, Generic, Literal, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")
Confidence = Literal["high", "medium", "low"]


class LLMCitation(BaseModel):
    doc_ref: str = Field(description="The `doc` attribute of the chunk the quote comes from, e.g. D1")
    page: int = Field(description="Page number of the quote, within the chunk's `pages` attribute")
    quote: str = Field(description="Short verbatim quote copied exactly from the chunk (about 10–20 words)",
                       json_schema_extra={"maxLength": 150})


class Citation(BaseModel):
    document_id: uuid.UUID
    page: int
    quote: str
    verified: bool = False


AnswerStatus = Literal["answered", "partial", "not_found"]


class AnswerLLM(BaseModel):
    """Model output for an answer from retrieved chunks (Ask mode; Q&A in phase 7)."""

    status: AnswerStatus = Field(description=(
        "answered = the chunks fully answer the question; partial = they answer part of it; "
        "not_found = the chunks don't contain the answer"))
    answer: str = Field(description=(
        "The answer in plain sentences or '- ' bullet lines, using only facts from the chunks. "
        "Empty string when status is not_found."))
    citations: list[LLMCitation] = Field(description="At least one citation per claim; empty when not_found")


class Answer(BaseModel):
    status: AnswerStatus
    answer: str
    citations: list[Citation] = []


# ---------------------------------------------------------------- stored section values (spec §4.1)


class Cited(BaseModel, Generic[T]):
    """A single extracted value. value None = "Not found in RFP"."""

    value: T | None = None
    citations: list[Citation] = []
    confidence: Confidence = "medium"
    superseded: list["Cited[T]"] = []      # earlier values replaced by an addendum (spec §7.5)
    conflicts: list["Cited[T]"] = []       # other values found with no addendum to decide (spec §13)


def slug(*parts: Any, limit: int = 120) -> str:
    """Deterministic key fragment: lower-case words joined by '-' (NFKC, accents kept as letters)."""
    text = " ".join(str(p) for p in parts if p not in (None, ""))
    words = re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold())
    return "-".join(words)[:limit] or "x"


class ItemBase(BaseModel):
    """A list item with its own citations and a stable key, computed by code (never by the model)."""

    KEY_PREFIX: ClassVar[str] = "item"
    KEY_FIELDS: ClassVar[tuple[str, ...]] = ()
    META_FIELDS: ClassVar[frozenset[str]] = frozenset(
        {"item_key", "citations", "confidence", "superseded_by_document_id", "alternatives"})

    item_key: str = ""
    citations: list[Citation] = []
    confidence: Confidence = "medium"
    superseded_by_document_id: uuid.UUID | None = None
    alternatives: list[dict[str, Any]] = []   # same key, different content, no addendum to decide (conflict)

    @classmethod
    def key_of(cls, data: dict[str, Any]) -> str:
        return f"{cls.KEY_PREFIX}:" + ":".join(slug(data.get(f)) for f in cls.KEY_FIELDS)

    @classmethod
    def content(cls, data: dict[str, Any]) -> dict[str, Any]:
        """The user-meaningful fields (no citations/keys) — what edits replace and what changes compare."""
        return {k: v for k, v in data.items() if k not in cls.META_FIELDS}
