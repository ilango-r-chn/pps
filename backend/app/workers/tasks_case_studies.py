"""Case study tasks (spec §5.3). Thin: the work is in casestudies/ingest.py and casestudies/card.py.

ingest.unpack_case_study_batch → ingest.process_case_study_file (convert + parse, per file) →
llm.case_study_card (card, then chunk + index from the saved parse) → embed.drain_outbox.
"""

import uuid

from app.ai.errors import AIUnavailable, StructuredOutputError
from app.casestudies import ingest
from app.casestudies.card import build_card, department_ids
from app.db.models import CaseStudy, CaseStudyBatch, CaseStudyFile
from app.db.session import session_scope
from app.logs import get_logger
from app.workers.celery_app import celery_app

log = get_logger(__name__)


@celery_app.task(name="ingest.unpack_case_study_batch")
def unpack_case_study_batch(batch_id: str) -> None:
    bid = uuid.UUID(batch_id)
    try:
        files = ingest.unpack(bid)
    except Exception as exc:
        log.warning("casestudy.unpack_failed", batch_id=batch_id, error=str(exc)[:300])
        with session_scope() as s:
            b = s.get(CaseStudyBatch, bid)
            b.status, b.error = "failed", str(exc)[:1000]
        return
    for fid in files:
        celery_app.send_task("ingest.process_case_study_file", args=[str(fid)])


@celery_app.task(name="ingest.process_case_study_file")
def process_case_study_file(file_id: str) -> None:
    fid = uuid.UUID(file_id)
    try:
        ingest.start_file(fid)
    except ingest.FileFailed as exc:
        return ingest.fail_file(fid, str(exc))
    except Exception as exc:
        log.exception("casestudy.file_failed", file_id=file_id)
        return ingest.fail_file(fid, f"{type(exc).__name__}: {str(exc)[:300]}")
    celery_app.send_task("llm.case_study_card", args=[file_id])


@celery_app.task(name="llm.case_study_card")
def case_study_card(file_id: str) -> None:
    fid = uuid.UUID(file_id)
    with session_scope() as s:
        f = s.get(CaseStudyFile, fid)
        cs_id = f.case_study_id if f else None
        rebuilding = cs_id is not None and (cs := s.get(CaseStudy, cs_id)) is not None and cs.card is not None
    if cs_id is None:
        return
    # A first build that fails removes the half-made case study (Retry starts again); a rebuild keeps the old card.
    fail = ingest.rebuild_failed if rebuilding else ingest.fail_file
    try:
        card = build_card(cs_id)
    except (AIUnavailable, StructuredOutputError) as exc:
        return fail(fid, f"The card couldn't be built ({str(exc)[:200]}). Check the model, then retry.")
    try:
        with session_scope() as s:
            ids = department_ids(s, card.practice_departments)
        ingest.apply_card(cs_id, card, ids)
        ingest.index(cs_id)
    except Exception as exc:
        log.exception("casestudy.index_failed", file_id=file_id)
        return fail(fid, f"{type(exc).__name__}: {str(exc)[:300]}")
    celery_app.send_task("embed.drain_outbox")
