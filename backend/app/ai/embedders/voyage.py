"""Voyage API embedder (cloud-api profile). Document and query models share one space (ai-models.md §9.3)."""

import numpy as np

from app.ai.embedders import fit_dim
from app.ai.registry import ResolvedModel
from app.settings import get_settings


class VoyageEmbedder:
    def __init__(self, m: ResolvedModel):
        import voyageai

        self.space_name = str(m.entry["space"])
        self.dim = int(m.entry.get("dim") or get_settings().embedding_dim)
        self.document_model = str(m.entry.get("document_model") or m.entry.get("model"))
        self.query_model = str(m.entry.get("query_model") or self.document_model)
        self.model_id = f"{self.document_model} / {self.query_model}"
        self.batch_size = int(m.entry.get("batch_size", 64))
        self.client = voyageai.Client(api_key=m.provider["api_key"], timeout=m.timeout_s, max_retries=3)

    def _encode(self, texts: list[str], model: str, input_type: str) -> np.ndarray:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            res = self.client.embed(texts[i:i + self.batch_size], model=model, input_type=input_type,
                                    output_dimension=self.dim)
            out.extend(res.embeddings)
        return fit_dim(np.array(out), self.dim) if out else np.zeros((0, self.dim), dtype=np.float32)

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return self._encode(texts, self.document_model, "document")

    def embed_queries(self, texts: list[str]) -> np.ndarray:
        return self._encode(texts, self.query_model, "query")
