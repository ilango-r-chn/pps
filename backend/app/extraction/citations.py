"""Citation mapping and verification (spec §7.4). Shared by Ask, Q&A answers and extraction.

A quote is verified when it fuzzy-matches the cited page's text (`rapidfuzz.fuzz.partial_ratio` ≥
CITATION_MATCH_MIN). If it isn't on the cited page, pages ±1 are tried and the page is corrected.
Text is compared on letters and digits only (case-folded, NFKC): parsers and PDF text layers differ in
whitespace, table pipes and hyphenation, which says nothing about whether the quote is real.
"""

import re
import unicodedata
import uuid
from collections.abc import Iterable

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import DocumentPage
from app.schemas.extraction.common import Citation, LLMCitation
from app.settings import get_settings

_NON_ALNUM = re.compile(r"[\W_]+", re.UNICODE)
MIN_QUOTE_CHARS = 8      # shorter quotes match almost anywhere; they stay unverified


def normalise(text: str) -> str:
    return _NON_ALNUM.sub("", unicodedata.normalize("NFKC", text).casefold())


def map_llm_citations(raw: Iterable[LLMCitation], refs: dict[str, uuid.UUID]) -> list[Citation]:
    """doc_ref (D1…) → document_id. Citations to unknown refs are dropped (the model made them up)."""
    out, seen = [], set()
    for c in raw:
        doc_id = refs.get(c.doc_ref.strip().upper())
        quote = " ".join(c.quote.split())
        if doc_id is None or not quote:
            continue
        key = (doc_id, c.page, quote)
        if key not in seen:
            seen.add(key)
            out.append(Citation(document_id=doc_id, page=c.page, quote=quote))
    return out


def verify(session: Session, citations: list[Citation]) -> list[Citation]:
    """Set `verified` (and correct an off-by-one page) for each citation. Returns new objects."""
    if not citations:
        return []
    threshold = get_settings().citation_match_min
    wanted = {(c.document_id, p) for c in citations for p in (c.page - 1, c.page, c.page + 1)}
    doc_ids = {d for d, _ in wanted}
    rows = session.execute(select(DocumentPage.document_id, DocumentPage.page_no, DocumentPage.text)
                           .where(DocumentPage.document_id.in_(doc_ids))).all()
    pages = {(d, n): normalise(t or "") for d, n, t in rows if (d, n) in wanted}

    out = []
    for c in citations:
        q = normalise(c.quote)
        found_page = None
        if len(q) >= MIN_QUOTE_CHARS:
            for p in (c.page, c.page - 1, c.page + 1):
                text = pages.get((c.document_id, p))
                if text and fuzz.partial_ratio(q, text) >= threshold:
                    found_page = p
                    break
        out.append(c.model_copy(update={"page": found_page or c.page, "verified": found_page is not None}))
    return out
