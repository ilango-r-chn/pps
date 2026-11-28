"""Voyage rerank API (cloud-api). Relevance scores are already 0–1."""

from app.ai.registry import ResolvedModel


class VoyageReranker:
    def __init__(self, m: ResolvedModel):
        import voyageai

        self.model_id = str(m.entry["model"])
        self.client = voyageai.Client(api_key=m.provider["api_key"], timeout=m.timeout_s, max_retries=3)

    def rerank(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        res = self.client.rerank(query, passages, model=self.model_id)
        scores = [0.0] * len(passages)
        for r in res.results:
            scores[r.index] = float(r.relevance_score)
        return scores
