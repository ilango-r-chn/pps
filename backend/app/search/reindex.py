"""Background re-index into a new embedding space, then atomic alias swap (ai-models.md §9.2, FR-53).

Runs on the `embed` queue. Progress is written to the space row and to a `jobs` row
(type `search.reindex`), both shown in Setup → AI models.
"""

from collections.abc import Callable

from opensearchpy import helpers
from sqlalchemy import select

from app.db.models import Chunk, CommonQuestion, EmbeddingSpace, ProposalQuestion, QuestionSuggestion
from app.db.session import session_scope
from app.logs import get_logger
from app.search.client import get_client
from app.search.indexer import chunk_docs, embed_text, question_docs
from app.search.setup import ensure_space_indexes
from app.search.spaces import activate, expired_retired, sync_configured_space
from app.ai.embedders import get_embedder
from app.settings import get_settings

log = get_logger(__name__)
BATCH = 64


def pending_build() -> str | None:
    """Create/return the building space id if models.yaml asks for a different space."""
    with session_scope() as s:
        space = sync_configured_space(s)
        if space is None:
            return None
        ensure_space_indexes(get_client(), space)
        return str(space.id)


def build_space(space_id: str, progress: Callable[[int, str], None] | None = None) -> str:
    client = get_client()
    with session_scope() as s:
        space = s.get(EmbeddingSpace, space_id)
        if space is None or space.status != "building":
            return "nothing to build"
        name, chunks_index, questions_index = space.name, space.chunks_index, space.questions_index
        chunk_ids = list(s.scalars(select(Chunk.id).order_by(Chunk.id)))
        q_ids = [*s.scalars(select(CommonQuestion.id)), *s.scalars(select(ProposalQuestion.id)),
                 *s.scalars(select(QuestionSuggestion.id))]
    embedder = get_embedder(name)
    total = max(1, len(chunk_ids) + len(q_ids))
    done = 0

    def report(msg: str) -> None:
        pct = min(99, int(done * 100 / total))
        with session_scope() as s2:
            sp = s2.get(EmbeddingSpace, space_id)
            if sp is not None:
                sp.progress = pct
        if progress:
            progress(pct, msg)

    for etype, ids, index, loader in (("chunk", chunk_ids, chunks_index, chunk_docs),
                                      ("question", q_ids, questions_index, question_docs)):
        for i in range(0, len(ids), BATCH):
            with session_scope() as s:
                docs = loader(s, set(ids[i:i + BATCH]))
            keys = list(docs)
            vecs = embedder.embed_documents([embed_text(etype, docs[k]) for k in keys]) if keys else []
            actions = [{"_op_type": "index", "_index": index, "_id": str(k),
                        "_source": {**{f: v for f, v in docs[k].items() if v is not None},
                                    "embedding": [float(x) for x in vec]}}
                       for k, vec in zip(keys, vecs, strict=True)]
            if actions:
                helpers.bulk(client, actions, refresh=False)
            done += len(ids[i:i + BATCH])
            report(f"Re-indexed {done} of {total} items into {name}")

    client.indices.refresh(index=f"{chunks_index},{questions_index}")
    with session_scope() as s:
        space = s.get(EmbeddingSpace, space_id)
        if space is None or space.status != "building":     # config changed again while building
            return "abandoned"
        old = activate(s, space)
        settings = get_settings()
        actions = []
        for kind, new_index, old_index in (("chunks", space.chunks_index, old.chunks_index if old else None),
                                           ("questions", space.questions_index, old.questions_index if old else None)):
            alias = settings.alias(kind)  # type: ignore[arg-type]
            if old_index:
                actions.append({"remove": {"index": old_index, "alias": alias}})
            actions.append({"add": {"index": new_index, "alias": alias}})
        client.indices.update_aliases(body={"actions": actions})   # one request: both aliases switch together
        log.info("search.space_activated", space=f"{space.name} v{space.version}",
                 retired=f"{old.name} v{old.version}" if old else None)
        return f"Activated {space.name} v{space.version} ({total} items)"


def delete_expired_spaces() -> int:
    client = get_client()
    n = 0
    with session_scope() as s:
        for sp in expired_retired(s):
            if sp.chunks_index.endswith("(deleted)"):
                continue
            for index in (sp.chunks_index, sp.questions_index):
                client.indices.delete(index=index, ignore=[404])
            sp.chunks_index = sp.chunks_index + " (deleted)"
            sp.questions_index = sp.questions_index + " (deleted)"
            n += 1
    return n
