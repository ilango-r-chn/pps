"""OpenAI-compatible /v1/embeddings endpoint (vLLM, TEI) for the cloud-gpu profile."""

import httpx
import numpy as np

from app.ai.embedders import fit_dim
from app.ai.registry import ResolvedModel
from app.settings import get_settings


class OpenAIHttpEmbedder:
    def __init__(self, m: ResolvedModel):
        self.space_name = str(m.entry["space"])
        self.dim = int(m.entry.get("dim") or get_settings().embedding_dim)
        self.model_id = str(m.entry["model"])
        self.batch_size = int(m.entry.get("batch_size", 32))
        self.query_prompt = m.entry.get("query_prompt") or ""
        self.document_prompt = m.entry.get("document_prompt") or ""
        base = str(m.provider["base_url"]).rstrip("/")
        self.url = base + ("/embeddings" if base.endswith("/v1") else "/v1/embeddings")
        headers = {"Authorization": f"Bearer {m.provider['api_key']}"} if m.provider.get("api_key") else {}
        self.client = httpx.Client(timeout=m.timeout_s, headers=headers)

    def _encode(self, texts: list[str], prefix: str) -> np.ndarray:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            batch = [prefix + t for t in texts[i:i + self.batch_size]]
            r = self.client.post(self.url, json={"model": self.model_id, "input": batch})
            r.raise_for_status()
            data = sorted(r.json()["data"], key=lambda d: d["index"])
            out.extend(d["embedding"] for d in data)
        return fit_dim(np.array(out), self.dim) if out else np.zeros((0, self.dim), dtype=np.float32)

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return self._encode(texts, self.document_prompt)

    def embed_queries(self, texts: list[str]) -> np.ndarray:
        return self._encode(texts, self.query_prompt)
