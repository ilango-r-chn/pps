"""Object storage (design.md §5). Originals and canonical PDFs are kept so everything can be re-processed (NFR-8)."""

import shutil
from functools import lru_cache
from pathlib import Path
from typing import BinaryIO, Protocol

from app.settings import get_settings


class ObjectStore(Protocol):
    def put(self, key: str, data: BinaryIO) -> None: ...
    def get(self, key: str) -> BinaryIO: ...
    def delete(self, key: str) -> None: ...
    def local_path(self, key: str) -> Path: ...   # a readable local file (downloaded first for remote stores)


class LocalDirStore:
    def __init__(self, root: str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if not str(p).startswith(str(self.root.resolve())):
            raise ValueError("invalid storage key")
        return p

    def put(self, key: str, data: BinaryIO) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".part")
        with tmp.open("wb") as f:
            shutil.copyfileobj(data, f, length=1024 * 1024)
        tmp.replace(p)

    def get(self, key: str) -> BinaryIO:
        return self._path(key).open("rb")

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def delete_prefix(self, prefix: str) -> None:
        shutil.rmtree(self._path(prefix), ignore_errors=True)

    def local_path(self, key: str) -> Path:
        return self._path(key)


@lru_cache
def get_store() -> LocalDirStore:
    # S3Store (optional `s3` extra) plugs in here for the pilot.
    return LocalDirStore(get_settings().storage_dir)
