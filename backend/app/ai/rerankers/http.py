"""HTTP reranker (cloud-gpu): TEI `/rerank` or vLLM/Jina-style `/v1/rerank`. Scores normalised to 0–1."""

import math

import httpx

from app.ai.registry import ResolvedModel


class HttpReranker:
    def __init__(self, m: ResolvedModel):
        self.model_id = str(m.entry["model"])
        self.base = str(m.provider["base_url"]).rstrip("/")
        headers = {"Authorization": f"Bearer {m.provider['api_key']}"} if m.provider.get("api_key") else {}
        self.client = httpx.Client(timeout=m.timeout_s, headers=headers)

    def rerank(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        r = self.client.post(f"{self.base}/v1/rerank", json={"model": self.model_id, "query": query, "documents": passages})
        if r.status_code == 404:  # TEI
            r = self.client.post(f"{self.base}/rerank", json={"query": query, "texts": passages, "raw_scores": False})
        r.raise_for_status()
        body = r.json()
        items = body["results"] if isinstance(body, dict) else body
        scores = [0.0] * len(passages)
        for it in items:
            s = float(it.get("relevance_score", it.get("score", 0.0)))
            scores[int(it["index"])] = s if 0.0 <= s <= 1.0 else 1.0 / (1.0 + math.exp(-s))
        return scores
