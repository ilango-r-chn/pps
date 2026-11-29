"""Q&A export to Word (FR-26): one section per category; each question with status, owner, review, the answer and
its sources (document label, page). No FastAPI imports."""

import io
import uuid
from datetime import date

from docx import Document
from docx.shared import Pt
from sqlalchemy.orm import Session

from app.auth.identity import User
from app.services import proposals as proposal_service
from app.services import qa as qa_service

ROLE = {"bid_team": "Bid Team", "delivery": "Delivery", "practice": "Practice"}
STATUS = {"answered": "Answered", "partial": "Partially answered", "not_found": "Not found in RFP",
          "pending": "Not answered yet", "failed": "Answer failed"}


def qa_document(session: Session, proposal_id: uuid.UUID, user: User) -> bytes:
    p = proposal_service.get(session, proposal_id)
    questions = qa_service.to_out(session, qa_service.list_questions(session, proposal_id), user)
    doc = Document()
    doc.styles["Normal"].font.size = Pt(10.5)
    doc.add_heading(f"Q&A — {p.name}", level=0)
    meta = " · ".join(x for x in (p.client_name, f"Exported {date.today():%d %b %Y}", f"{len(questions)} questions") if x)
    doc.add_paragraph(meta)
    used_docs: dict[str, str] = {}
    category = None
    for q in questions:
        if q.category != category:
            category = q.category
            doc.add_heading(category, level=1)
        doc.add_heading(q.text, level=2)
        bits = [STATUS[q.answer_status], f"Owner: {ROLE[q.owner_role]}",
                {"common": "Common question", "manual": "Added manually", "ai_suggested": "AI-suggested"}[q.source]]
        if q.reviewed_at:
            bits.append(f"Reviewed by {q.reviewed_by_name} on {q.reviewed_at:%d %b %Y}")
        if q.answer_edited:
            bits.append("Edited")
        para = doc.add_paragraph(" · ".join(bits))
        para.runs[0].italic = True
        if q.answer_status == "not_found" or not (q.answer_text or "").strip():
            doc.add_paragraph("Not found in RFP." if q.answer_status == "not_found" else "No answer yet.")
        else:
            for line in (q.answer_text or "").splitlines():
                line = line.rstrip()
                if not line.strip():
                    continue
                stripped = line.lstrip()
                if stripped[:2] in ("- ", "* ", "• "):
                    doc.add_paragraph(stripped[2:].strip(), style="List Bullet")
                else:
                    doc.add_paragraph(stripped)
        if q.citations:
            refs = []
            for c in q.citations:
                used_docs[c.document_label] = c.filename
                refs.append(f"{c.document_label} p. {c.page}" + ("" if c.verified else " (unverified)"))
            src = doc.add_paragraph("Sources: " + "; ".join(dict.fromkeys(refs)))
            src.runs[0].font.size = Pt(9)
    if used_docs:
        doc.add_heading("Documents", level=1)
        for label in sorted(used_docs, key=lambda x: (len(x), x)):
            doc.add_paragraph(f"{label}: {used_docs[label]}")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
