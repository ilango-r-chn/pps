"""Search index presence checks (used by /health)."""

from app.search.client import get_client
from app.settings import get_settings


def index_status() -> dict[str, bool]:
    s = get_settings()
    client = get_client()
    out: dict[str, bool] = {}
    try:
        for kind in ("chunks", "questions"):
            out[f"alias:{s.alias(kind)}"] = bool(client.indices.exists_alias(name=s.alias(kind)))
        client.transport.perform_request("GET", f"/_search/pipeline/{s.search_pipeline}")
        out[f"pipeline:{s.search_pipeline}"] = True
    except Exception:
        out.setdefault(f"pipeline:{s.search_pipeline}", False)
    return out
