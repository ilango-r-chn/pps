"""Upload checks: extension + magic bytes, size limit (design.md §10)."""

import hashlib
from pathlib import Path
from typing import BinaryIO

RFP_EXTENSIONS = {".pdf", ".docx", ".doc"}
CASE_STUDY_EXTENSIONS = {".pdf", ".pptx", ".ppt", ".docx", ".doc"}

_ZIP = b"PK\x03\x04"
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"   # legacy .doc / .ppt


def sniff_ok(ext: str, head: bytes) -> bool:
    if ext == ".pdf":
        return b"%PDF-" in head[:1024]
    if ext in (".docx", ".pptx"):
        return head.startswith(_ZIP)
    if ext in (".doc", ".ppt"):
        return head.startswith(_OLE)
    return False


def extension(filename: str) -> str:
    return Path(filename).suffix.lower()


def sha256_of(f: BinaryIO) -> str:
    h = hashlib.sha256()
    f.seek(0)
    for block in iter(lambda: f.read(1024 * 1024), b""):
        h.update(block)
    f.seek(0)
    return h.hexdigest()


def size_of(f: BinaryIO) -> int:
    f.seek(0, 2)
    n = f.tell()
    f.seek(0)
    return n
