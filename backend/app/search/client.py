"""OpenSearch client. Only app/search/ imports opensearch-py (CLAUDE.md)."""

from functools import lru_cache

from opensearchpy import OpenSearch

from app.settings import get_settings


@lru_cache
def get_client() -> OpenSearch:
    return OpenSearch(
        hosts=[get_settings().opensearch_url],
        timeout=30,
        max_retries=2,
        retry_on_timeout=True,
        http_compress=True,
    )


def is_available() -> bool:
    try:
        return bool(get_client().ping())
    except Exception:
        return False
