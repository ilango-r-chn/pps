"""Rerankers (ai-models.md §10): one 0–1 score per passage, same order as the input."""

import threading
from typing import Protocol

from app.ai.registry import ResolvedModel, get_registry


class Reranker(Protocol):
    model_id: str

    def rerank(self, query: str, passages: list[str]) -> list[float]: ...


_lock = threading.Lock()
_cache: dict[str, Reranker] = {}


def _build(m: ResolvedModel) -> Reranker:
    kind = m.provider_kind
    if kind == "sentence_transformers":
        from app.ai.rerankers.local_crossencoder import LocalCrossEncoderReranker
        return LocalCrossEncoderReranker(m)
    if kind == "http_rerank":
        from app.ai.rerankers.http import HttpReranker
        return HttpReranker(m)
    if kind == "voyage":
        from app.ai.rerankers.voyage import VoyageReranker
        return VoyageReranker(m)
    raise ValueError(f"Unsupported reranker provider kind '{kind}'")


def get_reranker() -> Reranker:
    m = get_registry().resolve("rerank")
    key = f"{m.key}|{m.provider.get('base_url', '')}"
    with _lock:
        if key not in _cache:
            _cache[key] = _build(m)
        return _cache[key]


def unload_all() -> None:
    with _lock:
        _cache.clear()
