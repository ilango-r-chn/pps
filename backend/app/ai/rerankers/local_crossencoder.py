"""In-process cross-encoder (laptop profile): bge-reranker-v2-m3. Scores = sigmoid(logit) in 0–1."""

import time

import numpy as np

from app.ai.local_models import load_cached, torch_dtype
from app.ai.registry import ResolvedModel
from app.logs import get_logger

log = get_logger(__name__)


class LocalCrossEncoderReranker:
    def __init__(self, m: ResolvedModel):
        import torch
        from sentence_transformers import CrossEncoder

        self.model_id = str(m.entry["model"])
        self.batch_size = int(m.entry.get("batch_size", 16))
        self.max_candidates = int(m.entry.get("max_candidates", 30))   # ai-models.md §10
        started = time.monotonic()
        device = m.provider.get("device") or "cpu"
        self.model = load_cached(CrossEncoder, self.model_id, device=device,
                                 max_length=int(m.entry.get("max_length", 512)),
                                 model_kwargs={"dtype": torch_dtype(m.entry.get("dtype"), device)})
        self._identity = torch.nn.Identity()
        log.info("ai.reranker_loaded", model=self.model_id, seconds=round(time.monotonic() - started, 1))

    def rerank(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        if len(passages) > self.max_candidates:
            log.warning("ai.rerank_truncated", given=len(passages), max=self.max_candidates)
        head = passages[: self.max_candidates]
        logits = self.model.predict([(query, p) for p in head], batch_size=self.batch_size,
                                    activation_fn=self._identity, convert_to_numpy=True, show_progress_bar=False)
        scores = 1.0 / (1.0 + np.exp(-np.asarray(logits, dtype=np.float64).reshape(-1)))
        return [float(s) for s in scores] + [0.0] * (len(passages) - len(head))
