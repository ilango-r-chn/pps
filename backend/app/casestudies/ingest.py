"""Case study pipeline (spec §5.3): unpack a zip batch, process each file, build the card, chunk and index.
No FastAPI or Celery imports; tasks_case_studies.py moves job state and chains the steps.

Files: duplicate (same content as an active or in-review case study, or as an earlier file in the batch), version
conflict (same filename, different content — Practice replaces or keeps both), skipped (unsupported, temp files,
nested zips), failed (conversion error, no extractable text, card error) or ready.
"""

import hashlib
import io
import re
import uuid
import zipfile
from pathlib import PurePosixPath

from sqlalchemy import delete, func, select

from app.db.models import CaseStudy, CaseStudyBatch, CaseStudyFile, Chunk, DocumentPage
from app.db.session import session_scope
from app.documents.chunk import chunk_document, tokens
from app.documents.convert import convert_to_pdf
from app.documents.parse import load_parsed, parse_pdf, save_parsed
from app.documents.storage import get_store
from app.schemas.extraction.case_study import CaseStudyCard
from app.search import outbox

ALLOWED = {".pdf", ".pptx", ".ppt", ".docx", ".doc"}
SLIDES = {".pptx", ".ppt"}
MAX_ZIP_BYTES = 1024 ** 3          # 1 GB
MAX_FILES = 500
MAX_FILE_BYTES = 100 * 1024 ** 2   # 100 MB
FINAL = ("ready", "duplicate", "version_conflict", "failed", "skipped")


class FileFailed(Exception):
    """A file can't become a case study; the message is shown on the batch screen."""


def batch_key(batch_id: uuid.UUID) -> str:
    return f"casestudies/batches/{batch_id}/upload.zip"


def _file_dir(file_id: uuid.UUID) -> str:
    return f"casestudies/files/{file_id}"


def _skip_reason(name: str) -> str | None:
    parts = PurePosixPath(name).parts
    base = parts[-1] if parts else name
    if any(p == "__MACOSX" for p in parts):
        return "macOS metadata folder"
    if base.startswith(".") or any(p.startswith(".") for p in parts[:-1]):
        return "hidden file"
    if base.startswith("~$"):
        return "Office temporary file"
    ext = PurePosixPath(base).suffix.lower()
    if ext == ".zip":
        return "Nested zip files aren't unpacked; upload it separately"
    if ext not in ALLOWED:
        return f"Unsupported file type ({ext or 'no extension'}); allowed: PDF, PPTX, PPT, DOCX, DOC"
    return None


def unpack(batch_id: uuid.UUID) -> list[uuid.UUID]:
    """Validate and extract the zip into per-file storage; classify each entry. Returns the files to process."""
    store = get_store()
    with session_scope() as s:
        b = s.get(CaseStudyBatch, batch_id)
        b.status = "unpacking"
        zkey = b.storage_key
    path = store.local_path(zkey)
    if path.stat().st_size > MAX_ZIP_BYTES:
        raise ValueError("The zip is larger than 1 GB.")
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ValueError("This isn't a readable zip file.") from exc
    entries = [i for i in zf.infolist() if not i.is_dir()]
    if len(entries) > MAX_FILES:
        raise ValueError(f"The zip has {len(entries)} files; the limit is {MAX_FILES}.")
    to_process: list[uuid.UUID] = []
    seen_hashes: dict[str, str] = {}                 # content hash → path of the first file with it
    with session_scope() as s:
        for info in entries:
            name = info.filename.replace("\\", "/")
            pp = PurePosixPath(name)
            filename = pp.name
            ext = pp.suffix.lower()
            row = CaseStudyFile(batch_id=batch_id, path_in_zip=name[:1000], filename=filename[:500], ext=ext[:10] or "-",
                                status="queued")
            s.add(row)
            s.flush()
            # Zip-slip: absolute paths and parent references are refused outright.
            if name.startswith("/") or ".." in pp.parts or re.match(r"^[A-Za-z]:", name):
                row.status, row.error = "skipped", "Unsafe path in the zip (absolute or '..')"
                continue
            if (reason := _skip_reason(name)) is not None:
                row.status, row.error = "skipped", reason
                continue
            if info.file_size > MAX_FILE_BYTES:
                row.status, row.error = "skipped", "Larger than 100 MB"
                continue
            data = zf.read(info)
            digest = hashlib.sha256(data).hexdigest()
            row.sha256 = digest
            row.storage_key = f"{_file_dir(row.id)}/original{ext}"
            store.put(row.storage_key, io.BytesIO(data))
            same = s.scalar(select(CaseStudy).where(CaseStudy.sha256 == digest, CaseStudy.status.in_(("active", "review"))))
            if same is not None:
                row.status, row.case_study_id, row.error = "duplicate", same.id, f"Same content as “{same.title}”"
                continue
            if digest in seen_hashes:
                row.status, row.error = "duplicate", f"Same content as “{seen_hashes[digest]}” in this zip"
                continue
            seen_hashes[digest] = name
            namesake = s.scalar(select(CaseStudy).where(func.lower(CaseStudy.filename) == filename.lower(),
                                                        CaseStudy.status.in_(("active", "review"))))
            if namesake is not None:
                row.status, row.conflict_case_study_id = "version_conflict", namesake.id
                row.error = f"A case study with this filename exists (“{namesake.title}”) with different content"
                continue
            to_process.append(row.id)
        b = s.get(CaseStudyBatch, batch_id)
        b.total_files = len(entries)
        b.status = "processing"
    refresh_batch(batch_id)
    return to_process


def start_file(file_id: uuid.UUID) -> uuid.UUID:
    """Create the case study row for a queued file and convert + parse it (ingest worker). Returns its id."""
    store = get_store()
    with session_scope() as s:
        f = s.get(CaseStudyFile, file_id)
        f.status, f.error = "processing", None
        if f.case_study_id and (old := s.get(CaseStudy, f.case_study_id)) is not None and old.source_file_id == f.id:
            _drop_case_study(s, old)                      # a retry starts clean
        cs = CaseStudy(title=PurePosixPath(f.filename).stem[:500], filename=f.filename, source_file_id=f.id,
                       original_key=f.storage_key, pdf_key=f"{_file_dir(f.id)}/canonical.pdf", sha256=f.sha256 or "",
                       status="review", review_reason="processing", card_overrides={})
        s.add(cs)
        s.flush()
        f.case_study_id = cs.id
        cs_id, src, pdf = cs.id, f.storage_key, cs.pdf_key
    try:
        convert_to_pdf(store.local_path(src), store.local_path(pdf))
    except Exception as exc:
        raise FileFailed(f"Couldn't convert to PDF: {str(exc)[:300]}") from exc
    try:
        parsed = parse_pdf(store.local_path(pdf))
    except Exception as exc:
        raise FileFailed(f"Couldn't read the file: {str(exc)[:300]}") from exc
    if parsed.text_status == "no_text":
        raise FileFailed("No extractable text; scanned files aren't supported.")
    save_parsed(parsed, store.local_path(pdf).with_name("parsed.json"))
    with session_scope() as s:
        s.execute(delete(DocumentPage).where(DocumentPage.document_id == cs_id))
        s.add_all(DocumentPage(document_id=cs_id, page_no=i + 1, text=t) for i, t in enumerate(parsed.pages))
        s.get(CaseStudy, cs_id).page_count = parsed.page_count
    return cs_id


def fail_file(file_id: uuid.UUID, message: str) -> None:
    with session_scope() as s:
        f = s.get(CaseStudyFile, file_id)
        if f is None:
            return
        if f.case_study_id and (cs := s.get(CaseStudy, f.case_study_id)) is not None and cs.source_file_id == f.id:
            _drop_case_study(s, cs)
            f.case_study_id = None
        f.status, f.error = "failed", message[:1000]
        batch_id = f.batch_id
    refresh_batch(batch_id)


def rebuild_failed(file_id: uuid.UUID, message: str) -> None:
    """A rebuild that fails keeps the existing case study and card; the file shows the error."""
    with session_scope() as s:
        f = s.get(CaseStudyFile, file_id)
        if f is None:
            return
        f.status, f.error = "ready", message[:1000]
        batch_id = f.batch_id
    refresh_batch(batch_id)


def _drop_case_study(s, cs: CaseStudy) -> None:
    ids = list(s.scalars(select(Chunk.id).where(Chunk.owner_type == "case_study", Chunk.owner_id == cs.id)))
    s.execute(delete(Chunk).where(Chunk.id.in_(ids)))
    s.execute(delete(DocumentPage).where(DocumentPage.document_id == cs.id))
    outbox.enqueue(s, "delete", "case_study", [cs.id])
    s.delete(cs)


def apply_card(case_study_id: uuid.UUID, card: CaseStudyCard, department_ids: list[uuid.UUID]) -> None:
    """Store the AI card; a file with several case studies goes to review (FR-43)."""
    with session_scope() as s:
        cs = s.get(CaseStudy, case_study_id)
        cs.card = card.model_dump(mode="json")
        eff = {**cs.card, **(cs.card_overrides or {})}
        cs.title = (eff.get("title") or cs.title)[:500]
        cs.year = eff.get("year")
        if not cs.departments_edited:
            cs.department_ids = department_ids
        if cs.status == "archived":
            return                                        # a rebuilt card doesn't bring an archived case study back
        if card.multiple_case_studies_detected:
            cs.status, cs.review_reason = "review", "multiple_case_studies"
        else:
            cs.status, cs.review_reason = "active", None


def card_text(cs: CaseStudy, dept_names: list[str]) -> str:
    """The card as one searchable chunk (element_type card) so matching can retrieve on it (spec §3.6)."""
    c = {**(cs.card or {}), **(cs.card_overrides or {})}
    lines = [f"Case study: {c.get('title') or cs.title}"]
    if c.get("client_display_name"):
        lines.append(f"Client: {c['client_display_name']}")
    lines.append(" · ".join(x for x in (c.get("industry"), c.get("region"), c.get("country")) if x))
    if dept_names:
        lines.append("Practices: " + ", ".join(dept_names))
    if c.get("technologies"):
        lines.append("Technologies: " + ", ".join(c["technologies"]))
    if c.get("scope_summary"):
        lines.append(c["scope_summary"])
    if c.get("scale"):
        lines.append("Scale: " + "; ".join(f"{k}: {v}" for k, v in c["scale"].items()))
    if c.get("outcomes"):
        lines.append("Outcomes: " + "; ".join(c["outcomes"]))
    return "\n".join(x for x in lines if x)


def index(case_study_id: uuid.UUID) -> int:
    """Chunk the case study (slides one per chunk) plus its card chunk; queue indexing. Returns the chunk count."""
    from app.db.models import Department
    store = get_store()
    with session_scope() as s:
        cs = s.get(CaseStudy, case_study_id)
        f = s.get(CaseStudyFile, cs.source_file_id) if cs.source_file_id else None
        slides = bool(f and f.ext in SLIDES)
        pdf = store.local_path(cs.pdf_key)
        pages = [p.text for p in s.scalars(select(DocumentPage).where(DocumentPage.document_id == cs.id).order_by(DocumentPage.page_no))]
        dept_names = list(s.scalars(select(Department.name).where(Department.id.in_(cs.department_ids or []))))
    parsed = load_parsed(pdf.with_name("parsed.json"), pages)
    drafts = chunk_document(parsed, mode="slides" if slides else "document")
    with session_scope() as s:
        cs = s.get(CaseStudy, case_study_id)
        old = list(s.scalars(select(Chunk.id).where(Chunk.owner_type == "case_study", Chunk.owner_id == cs.id)))
        if old:
            s.execute(delete(Chunk).where(Chunk.id.in_(old)))
            outbox.enqueue(s, "delete", "chunk", old)
        rows = [Chunk(owner_type="case_study", owner_id=cs.id, ordinal=c.ordinal, text=c.text, heading_path=c.heading_path,
                      page_start=c.page_start, page_end=c.page_end, element_type=c.element_type, token_count=c.token_count,
                      table_cells=c.table_cells, content_hash=c.content_hash) for c in drafts]
        text = card_text(cs, dept_names)
        rows.append(Chunk(owner_type="case_study", owner_id=cs.id, ordinal=len(drafts), text=text, heading_path=["Case study card"],
                          page_start=None, page_end=None, element_type="card", token_count=tokens(text),
                          content_hash=hashlib.sha256(text.encode()).hexdigest()))
        s.add_all(rows)
        s.flush()
        outbox.enqueue(s, "upsert", "chunk", [r.id for r in rows])
        f = s.get(CaseStudyFile, cs.source_file_id) if cs.source_file_id else None
        if f is not None:
            f.status, f.error = "ready", None
            batch_id = f.batch_id
        else:
            batch_id = None
    if batch_id:
        refresh_batch(batch_id)
    return len(rows)


def reindex_card(case_study_id: uuid.UUID) -> None:
    """After a card edit: replace the card chunk and refresh the case study's metadata on all its chunks."""
    from app.db.models import Department
    with session_scope() as s:
        cs = s.get(CaseStudy, case_study_id)
        dept_names = list(s.scalars(select(Department.name).where(Department.id.in_(cs.department_ids or []))))
        old = list(s.scalars(select(Chunk.id).where(Chunk.owner_type == "case_study", Chunk.owner_id == cs.id,
                                                   Chunk.element_type == "card")))
        if old:
            s.execute(delete(Chunk).where(Chunk.id.in_(old)))
            outbox.enqueue(s, "delete", "chunk", old)
        n = s.scalar(select(func.max(Chunk.ordinal)).where(Chunk.owner_type == "case_study", Chunk.owner_id == cs.id)) or 0
        text = card_text(cs, dept_names)
        row = Chunk(owner_type="case_study", owner_id=cs.id, ordinal=n + 1, text=text, heading_path=["Case study card"],
                    element_type="card", token_count=tokens(text), content_hash=hashlib.sha256(text.encode()).hexdigest())
        s.add(row)
        s.flush()
        outbox.enqueue(s, "upsert", "chunk", [row.id])
        outbox.enqueue(s, "update_status", "case_study", [cs.id])


def refresh_batch(batch_id: uuid.UUID) -> None:
    """Recount the batch from its files; done when every file is final."""
    with session_scope() as s:
        b = s.get(CaseStudyBatch, batch_id)
        if b is None:
            return
        counts = dict(s.execute(select(CaseStudyFile.status, func.count()).where(CaseStudyFile.batch_id == batch_id)
                                .group_by(CaseStudyFile.status)).all())
        b.ready, b.duplicates, b.failed = counts.get("ready", 0), counts.get("duplicate", 0), counts.get("failed", 0)
        total = sum(counts.values())
        if b.status in ("processing", "unpacking") and total and all(st in FINAL for st in counts):
            b.status = "done"
