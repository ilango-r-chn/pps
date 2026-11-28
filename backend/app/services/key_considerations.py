"""Key Considerations (spec §3.5, §9.2; FR-36 to FR-38). No FastAPI or Celery imports.

- Any role adds (kc.add). Authors edit/delete their own; Bid Team (kc.manage_any) edits/deletes any.
- Citations sent by the client are re-verified against page text on save: `verified` is never trusted.
- The category default is suggested by the `fast` purpose; it falls back to "other" if the model is down.
"""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.errors import AIError
from app.ai.gateway import gateway
from app.ai.prompts import render
from app.auth.identity import User, load_users
from app.auth.permissions import Permission
from app.db.models import KC_CATEGORY, KeyConsideration, Proposal, ProposalDocument
from app.errors import ApiError, Forbidden, NotFound
from app.extraction import citations as cit
from app.logs import get_logger
from app.schemas.api.key_considerations import KeyConsiderationCreate, KeyConsiderationOut, KeyConsiderationUpdate
from app.schemas.extraction.common import Citation
from app.services.search import citation_out, doc_infos

log = get_logger(__name__)


def can_edit(kc: KeyConsideration, user: User) -> bool:
    return kc.created_by == user.id or user.can(Permission.KC_MANAGE_ANY)


def _get(session: Session, kc_id: uuid.UUID) -> KeyConsideration:
    kc = session.get(KeyConsideration, kc_id)
    if kc is None:
        raise NotFound("Key Consideration")
    return kc


def list_for_proposal(session: Session, proposal_id: uuid.UUID) -> Sequence[KeyConsideration]:
    if session.get(Proposal, proposal_id) is None:
        raise NotFound("Proposal")
    return session.scalars(select(KeyConsideration).where(KeyConsideration.proposal_id == proposal_id)
                           .order_by(KeyConsideration.created_at.desc())).all()


def create(session: Session, proposal_id: uuid.UUID, data: KeyConsiderationCreate, user: User) -> KeyConsideration:
    p = session.get(Proposal, proposal_id)
    if p is None:
        raise NotFound("Proposal")
    if p.status == "archived":
        raise ApiError(409, "proposal_archived", "This proposal is archived; Key Considerations can't be added.")
    # Only citations into this proposal's documents are kept.
    own_docs = set(session.scalars(select(ProposalDocument.id).where(ProposalDocument.proposal_id == proposal_id)))
    raw = [Citation(document_id=c.document_id, page=c.page, quote=" ".join(c.quote.split()))
           for c in data.citations if c.document_id in own_docs]
    if data.citations and not raw:
        raise ApiError(422, "citations_other_proposal",
                       "The citations belong to another proposal's documents. Save it to that proposal instead.")
    kc = KeyConsideration(proposal_id=proposal_id, title=data.title.strip(), query=data.query, answer=data.answer,
                          citations=[c.model_dump(mode="json") for c in cit.verify(session, raw)],
                          category=data.category, note=data.note, source=data.source, created_by=user.id)
    session.add(kc)
    session.flush()
    return kc


def update(session: Session, kc_id: uuid.UUID, data: KeyConsiderationUpdate, user: User) -> KeyConsideration:
    kc = _get(session, kc_id)
    if not can_edit(kc, user):
        raise Forbidden("Only the author or the Bid Team can edit this Key Consideration.", Permission.KC_MANAGE_ANY)
    for field, value in data.model_dump(exclude_unset=True).items():
        if value is not None or field == "note":
            setattr(kc, field, value.strip() if isinstance(value, str) and field == "title" else value)
    session.flush()
    return kc


def delete(session: Session, kc_id: uuid.UUID, user: User) -> None:
    kc = _get(session, kc_id)
    if not can_edit(kc, user):
        raise Forbidden("Only the author or the Bid Team can delete this Key Consideration.", Permission.KC_MANAGE_ANY)
    session.delete(kc)


def to_out(session: Session, kcs: Sequence[KeyConsideration], user: User) -> list[KeyConsiderationOut]:
    stored = {kc.id: [Citation.model_validate(c) for c in (kc.citations or [])] for kc in kcs}
    docs = doc_infos(session, {c.document_id for cs in stored.values() for c in cs})
    users = load_users()
    out = []
    for kc in kcs:
        cites = [c for c in (citation_out(c, docs) for c in stored[kc.id]) if c is not None]
        author = users.get(kc.created_by)
        out.append(KeyConsiderationOut(
            id=kc.id, created_at=kc.created_at, updated_at=kc.updated_at, proposal_id=kc.proposal_id, title=kc.title,
            query=kc.query, answer=kc.answer, citations=cites, category=kc.category, note=kc.note, source=kc.source,
            created_by=kc.created_by, created_by_name=author.name if author else kc.created_by,
            can_edit=can_edit(kc, user)))
    return out


def suggest_category(text: str) -> str:
    """One word from KC_CATEGORY via the `fast` purpose; "other" when unsure or unavailable."""
    safe = text.replace("</note>", "[/note]")[:4000]
    try:
        reply = gateway.complete_text("fast", render("kc_category.md.j2", text=safe).text +
                                      "\n\nReply with the category name only.")
    except AIError as exc:
        log.warning("kc.category_unavailable", error=str(exc)[:200])
        return "other"
    word = reply.strip().split()[0].strip(".,:;*\"'`").lower() if reply.strip() else ""
    return word if word in KC_CATEGORY else "other"
