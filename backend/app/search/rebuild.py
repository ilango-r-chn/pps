"""`python -m app.search.rebuild`: recreate templates, indexes, aliases and the RRF pipeline,
then re-index everything from PostgreSQL through the outbox (design.md §6).

The embed worker performs the indexing; watch Setup → AI models for progress.
"""

import json

from sqlalchemy import select, update

from app.db.models import Chunk, CommonQuestion, ProposalQuestion, QuestionSuggestion, SearchOutbox
from app.db.base import utcnow
from app.db.session import session_scope
from app.search import outbox
from app.search.client import get_client
from app.search.setup import ensure_aliases, ensure_pipeline, ensure_space_indexes, ensure_templates
from app.search.spaces import ensure_active_space


def rebuild() -> dict:
    client = get_client()
    ensure_templates(client)
    with session_scope() as session:
        space = ensure_active_space(session)
        for index in (space.chunks_index, space.questions_index):
            client.indices.delete(index=index, ignore=[404])
        ensure_space_indexes(client, space)
        ensure_aliases(client, space)
        # Pending rows are superseded by the full re-index below.
        session.execute(update(SearchOutbox).where(SearchOutbox.processed_at.is_(None))
                        .values(processed_at=utcnow(), last_error="superseded by rebuild"))
        chunk_ids = session.scalars(select(Chunk.id)).all()
        q_ids = [*session.scalars(select(CommonQuestion.id)).all(),
                 *session.scalars(select(ProposalQuestion.id)).all(),
                 *session.scalars(select(QuestionSuggestion.id)).all()]
        outbox.enqueue(session, "upsert", "chunk", chunk_ids)
        outbox.enqueue(session, "upsert", "question", q_ids)
        result = {"space": f"{space.name} v{space.version}", "chunks_queued": len(chunk_ids),
                  "questions_queued": len(q_ids)}
    ensure_pipeline(client)
    return result


if __name__ == "__main__":
    print(json.dumps(rebuild(), indent=2))
