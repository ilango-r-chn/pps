"""DOC/DOCX/PPT/PPTX → PDF with LibreOffice headless (spec §5.1 convert). PDFs are copied.

Word files have no fixed pages; converting once gives stable page numbers for citations and the viewer.
Each call uses its own LibreOffice profile directory so parallel conversions don't collide, macros are
disabled, and a timeout stops a hung conversion (design.md §10).
"""

import shutil
import subprocess
import tempfile
from pathlib import Path

from app.settings import get_settings

CONVERTIBLE = {".doc", ".docx", ".ppt", ".pptx"}


class ConversionError(Exception):
    pass


def convert_to_pdf(src: Path, out_pdf: Path) -> None:
    ext = src.suffix.lower()
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    if ext == ".pdf":
        shutil.copyfile(src, out_pdf)
        return
    if ext not in CONVERTIBLE:
        raise ConversionError(f"Unsupported file type {ext}")
    with tempfile.TemporaryDirectory(prefix="lo-") as tmp:
        tmpdir = Path(tmp)
        work = tmpdir / f"input{ext}"
        shutil.copyfile(src, work)
        cmd = ["soffice", f"-env:UserInstallation=file://{tmpdir}/profile", "--headless", "--norestore",
               "--nolockcheck", "--nodefault", "--convert-to", "pdf", "--outdir", str(tmpdir), str(work)]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=get_settings().convert_timeout_s)
        except subprocess.TimeoutExpired as exc:
            raise ConversionError("Conversion to PDF timed out (file may be very large or damaged)") from exc
        produced = tmpdir / "input.pdf"
        if proc.returncode != 0 or not produced.exists():
            raise ConversionError(f"Could not convert the file to PDF: {(proc.stderr or proc.stdout).strip()[:300]}")
        shutil.move(str(produced), out_pdf)
