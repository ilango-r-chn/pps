"""In-process sentence-transformers embedder (laptop profile). CPU in Docker; MPS when run natively."""

import time

import numpy as np

from app.ai.embedders import fit_dim
from app.ai.local_models import load_cached, torch_dtype
from app.ai.registry import ResolvedModel
from app.logs import get_logger
from app.settings import get_settings

log = get_logger(__name__)


class LocalSTEmbedder:
    def __init__(self, m: ResolvedModel):
        from sentence_transformers import SentenceTransformer

        self.space_name = str(m.entry["space"])
        self.dim = int(m.entry.get("dim") or get_settings().embedding_dim)
        self.model_id = str(m.entry["model"])
        self.batch_size = int(m.entry.get("batch_size", 16))
        started = time.monotonic()
        device = m.provider.get("device") or "cpu"
        dtype = m.entry.get("dtype")
        if get_settings().embed_role == "query" and m.entry.get("query_dtype"):
            dtype = m.entry["query_dtype"]   # query-only process: smaller weights, same vectors
        self.model = load_cached(SentenceTransformer, self.model_id, device=device,
                                 trust_remote_code=bool(m.entry.get("trust_remote_code", False)),
                                 model_kwargs={"dtype": torch_dtype(dtype, device)})
        # Chunks are ≤ ~800 tokens; a cap keeps CPU memory and latency predictable.
        self.model.max_seq_length = int(m.entry.get("max_seq_length", 1024))
        prompts = getattr(self.model, "prompts", {}) or {}
        # Query/document prompts from the model card (config_sentence_transformers.json) unless overridden.
        self.query_prompt = m.entry.get("query_prompt", prompts.get("query"))
        self.document_prompt = m.entry.get("document_prompt", prompts.get("document"))
        log.info("ai.embedder_loaded", model=self.model_id, space=self.space_name, dim=self.dim,
                 device=str(self.model.device), seconds=round(time.monotonic() - started, 1))

    def _encode(self, texts: list[str], prompt: str | None) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        vecs = self.model.encode(texts, prompt=prompt, batch_size=self.batch_size, convert_to_numpy=True,
                                 normalize_embeddings=False, show_progress_bar=False)
        return fit_dim(vecs, self.dim)

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return self._encode(texts, self.document_prompt)

    def embed_queries(self, texts: list[str]) -> np.ndarray:
        return self._encode(texts, self.query_prompt)
