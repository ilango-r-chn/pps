"""Embedders (ai-models.md §9). Only app/ai/ imports sentence-transformers / voyageai / HTTP clients.

`get_embedder(space)` returns the embedder serving an embedding space (default: the `embed`
purpose). Instances are cached per process: loading a local model takes seconds and ~1–2 GB.
Vectors are always truncated to the space dimension and L2-normalised (Matryoshka models only).
"""

import threading
from typing import Protocol

import numpy as np

from app.ai.registry import RegistryError, ResolvedModel, get_registry


class EmbedderUnavailable(Exception):
    """No embedder can serve a space (not configured, missing key/endpoint). Outbox rows wait and retry."""


class Embedder(Protocol):
    space_name: str
    dim: int
    model_id: str

    def embed_documents(self, texts: list[str]) -> np.ndarray: ...  # (n, dim), L2-normalised

    def embed_queries(self, texts: list[str]) -> np.ndarray: ...


def fit_dim(vectors: np.ndarray, dim: int) -> np.ndarray:
    """Truncate to `dim` and re-normalise to unit length (ai-models.md §9.1)."""
    v = np.asarray(vectors, dtype=np.float32)
    if v.ndim == 1:
        v = v[None, :]
    if v.shape[1] < dim:
        raise ValueError(f"Embedding model returned {v.shape[1]} dimensions, space needs {dim}")
    v = v[:, :dim]
    norms = np.linalg.norm(v, axis=1, keepdims=True)
    return v / np.clip(norms, 1e-12, None)


_lock = threading.Lock()
_cache: dict[str, Embedder] = {}


def _build(m: ResolvedModel) -> Embedder:
    kind = m.provider_kind
    if kind == "sentence_transformers":
        from app.ai.embedders.local_st import LocalSTEmbedder
        return LocalSTEmbedder(m)
    if kind == "openai_embeddings":
        from app.ai.embedders.openai_http import OpenAIHttpEmbedder
        return OpenAIHttpEmbedder(m)
    if kind == "voyage":
        from app.ai.embedders.voyage import VoyageEmbedder
        return VoyageEmbedder(m)
    raise EmbedderUnavailable(f"Unsupported embedder provider kind '{kind}'")


def get_embedder(space_name: str | None = None) -> Embedder:
    reg = get_registry()
    try:
        m = reg.resolve("embed") if space_name is None else reg.embedder_for_space(space_name)
    except RegistryError as exc:
        raise EmbedderUnavailable(str(exc)) from exc
    cache_key = f"{m.key}|{m.provider.get('base_url', '')}|{m.entry.get('dim')}"
    with _lock:
        if cache_key not in _cache:
            _cache[cache_key] = _build(m)
        return _cache[cache_key]


def unload_all() -> None:
    """Free loaded models (used by `app.ai.check` to keep memory low)."""
    with _lock:
        _cache.clear()
