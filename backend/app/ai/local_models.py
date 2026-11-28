"""Helpers for in-process models (sentence-transformers): cache-first loading and dtype choice."""

from typing import Any

from app.logs import get_logger

log = get_logger(__name__)


def torch_dtype(configured: str | None, device: str) -> Any:
    """float32 on CPU by default (bf16 matmuls are slow on most CPUs); the model's own dtype on GPU/MPS."""
    import torch

    if configured:
        return getattr(torch, configured)
    return torch.float32 if device == "cpu" else "auto"


def load_cached(cls: Any, model_id: str, **kwargs: Any) -> Any:
    """Load from the local HF cache without network checks; download only if it isn't cached yet.
    Keeps laptops working offline and avoids hanging on slow Hub requests at every worker start."""
    try:
        return cls(model_id, local_files_only=True, **kwargs)
    except (OSError, ValueError) as exc:
        log.info("ai.model_download", model=model_id, reason=str(exc)[:120])
        return cls(model_id, **kwargs)
