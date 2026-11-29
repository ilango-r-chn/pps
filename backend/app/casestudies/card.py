"""Case study card extraction (spec §5.3 step 5). No FastAPI or Celery imports.

Input: page/slide titles + the first ~6,000 tokens of text + any page that mentions results, benefits or outcomes,
as <chunk> blocks. Output: CaseStudyCard. Practice department names are mapped to ids by code.
"""

import datetime as dt
import re
import uuid

from sqlalchemy import select

from app.ai.gateway import gateway
from app.ai.prompts import ChunkRef, render
from app.db.models import CaseStudy, Department, DocumentPage
from app.db.session import session_scope
from app.documents.chunk import tokens
from app.schemas.extraction.case_study import CaseStudyCard

FIRST_TOKENS = 6000
# Practices the AI never picks (it tags almost everything with them); Practice users can still add them by hand.
NOT_FOR_AI = {"pre-sales", "presales", "pre sales"}
OUTCOME_WORDS = re.compile(r"\b(result|outcome|benefit|impact|achiev|saving|reduc|improv)", re.IGNORECASE)


def _title(text: str) -> str:
    for line in text.splitlines():
        line = line.strip(" #*-\t")
        if len(line) >= 3:
            return line[:120]
    return ""


def build_card(case_study_id: uuid.UUID) -> CaseStudyCard:
    with session_scope() as s:
        cs = s.get(CaseStudy, case_study_id)
        if cs is None:
            raise RuntimeError("Case study not found")
        filename = cs.filename
        pages = [(p.page_no, p.text) for p in s.scalars(select(DocumentPage).where(DocumentPage.document_id == case_study_id)
                                                        .order_by(DocumentPage.page_no))]
        departments = [n for n in s.scalars(select(Department.name).where(Department.type == "practice", Department.active.is_(True))
                                            .order_by(Department.sort_order)) if n.casefold() not in NOT_FOR_AI]
    budget = min(gateway.budget("extract") or 8000, FIRST_TOKENS + 2500)
    titles = [f"{n}: {_title(t)}" for n, t in pages if _title(t)]
    chunks = [ChunkRef(doc_ref="CS1", text="\n".join(titles), heading="Page and slide titles")] if titles else []
    used, taken = tokens(chunks[0].text) if chunks else 0, set()
    for n, t in pages:                                    # the first ~6,000 tokens
        cost = tokens(t)
        if used + cost > FIRST_TOKENS and taken:
            break
        chunks.append(ChunkRef(doc_ref="CS1", text=t, page_start=n))
        used += cost
        taken.add(n)
    for n, t in pages:                                    # outcome pages beyond that, while the budget allows
        if n in taken or not OUTCOME_WORDS.search(t):
            continue
        cost = tokens(t)
        if used + cost > budget:
            break
        chunks.append(ChunkRef(doc_ref="CS1", text=t, page_start=n))
        used += cost
    prompt = render("case_study_card.md.j2", filename=filename, departments=departments, chunks=chunks).text
    card = gateway.complete_structured("extract", prompt, CaseStudyCard)
    if card.year and _only_render_date(card.year, "\n".join(t for _, t in pages)):
        card.year = None
    return card


def _only_render_date(year: int, text: str) -> bool:
    """True when the year appears only inside today's date — an automatic date field (slide footer) that the
    PDF conversion filled in with the conversion day, not the engagement year."""
    today = dt.date.today()
    if year != today.year:
        return False
    stamps = [today.strftime(f) for f in ("%B %d, %Y", "%B %-d, %Y", "%d %B %Y", "%-d %B %Y", "%d/%m/%Y", "%m/%d/%Y",
                                          "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y", "%b %d, %Y", "%d %b %Y")]
    rest = text
    for st in stamps:
        rest = rest.replace(st, "")
    return str(year) not in rest and len(rest) < len(text)


def department_ids(session, names: list[str]) -> list[uuid.UUID]:
    """Card department names → ids of active practice departments (case-insensitive); unknown names are dropped."""
    by_name = {n.casefold(): i for i, n in session.execute(select(Department.id, Department.name).where(
        Department.type == "practice", Department.active.is_(True))).all()}
    return list(dict.fromkeys(by_name[n.casefold()] for n in names if n and n.casefold() in by_name))
