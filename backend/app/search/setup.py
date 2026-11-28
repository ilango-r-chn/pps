"""Idempotent search setup: index templates, physical indexes, aliases, RRF pipeline (spec §3.2, §9.1).

Run with `python -m app.search.setup`; also runs on API start.
"""

import json
from pathlib import Path

from opensearchpy import OpenSearch

from app.db.models import EmbeddingSpace
from app.db.session import session_scope
from app.logs import get_logger
from app.search.client import get_client
from app.search.spaces import building_space, ensure_active_space
from app.settings import get_settings

log = get_logger(__name__)
TEMPLATES = Path(__file__).parent / "templates"


def load_template(kind: str) -> dict:
    prefix = get_settings().opensearch_index_prefix
    return json.loads((TEMPLATES / f"{kind}.json").read_text().replace("{prefix}", prefix))


def ensure_templates(client: OpenSearch) -> None:
    prefix = get_settings().opensearch_index_prefix
    for kind in ("chunks", "questions"):
        client.indices.put_index_template(name=f"{prefix}-{kind}", body=load_template(kind))


def ensure_index(client: OpenSearch, name: str, dim: int) -> bool:
    """Create a physical index (template applies). Returns True if created."""
    if client.indices.exists(index=name):
        return False
    body = {"mappings": {"properties": {"embedding": {
        "type": "knn_vector", "dimension": dim, "space_type": "innerproduct",
        "method": {"name": "hnsw", "engine": "faiss"}}}}}
    client.indices.create(index=name, body=body)
    log.info("search.index_created", index=name, dim=dim)
    return True


def ensure_space_indexes(client: OpenSearch, space: EmbeddingSpace) -> None:
    ensure_index(client, space.chunks_index, space.dim)
    ensure_index(client, space.questions_index, space.dim)


def ensure_aliases(client: OpenSearch, space: EmbeddingSpace) -> None:
    """Point rfpw-chunks / rfpw-questions at the active space, atomically."""
    settings = get_settings()
    actions = []
    for kind, index in (("chunks", space.chunks_index), ("questions", space.questions_index)):
        alias = settings.alias(kind)  # type: ignore[arg-type]
        current = client.indices.get_alias(name=alias, ignore=[404])
        current_indexes = [k for k in current.keys()] if isinstance(current, dict) and "error" not in current else []
        if current_indexes == [index]:
            continue
        actions += [{"remove": {"index": i, "alias": alias}} for i in current_indexes]
        actions.append({"add": {"index": index, "alias": alias}})
    if actions:
        client.indices.update_aliases(body={"actions": actions})
        log.info("search.aliases_updated", actions=actions)


def ensure_pipeline(client: OpenSearch) -> None:
    settings = get_settings()
    body = {
        "description": "Hybrid BM25 + k-NN fusion with Reciprocal Rank Fusion",
        "phase_results_processors": [
            {"score-ranker-processor": {"combination": {"technique": "rrf", "rank_constant": settings.rrf_k}}}
        ],
    }
    client.transport.perform_request("PUT", f"/_search/pipeline/{settings.search_pipeline}", body=body)


def run_setup() -> dict:
    client = get_client()
    ensure_templates(client)
    with session_scope() as session:
        space = ensure_active_space(session)
        ensure_space_indexes(client, space)
        ensure_aliases(client, space)
        building = building_space(session)
        if building is not None:
            ensure_space_indexes(client, building)
        result = {"active_space": f"{space.name} v{space.version}", "chunks_index": space.chunks_index,
                  "questions_index": space.questions_index}
    ensure_pipeline(client)
    log.info("search.setup_done", **result)
    return result


if __name__ == "__main__":
    print(json.dumps(run_setup(), indent=2))
