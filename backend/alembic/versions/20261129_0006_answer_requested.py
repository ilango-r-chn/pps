"""proposal_questions.answer_requested_at

Set when a question needs (re)answering — added, synced from common questions, accepted from a suggestion or
regenerated — and cleared by the answering task. The current answer stays visible meanwhile (spec §8.1).

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0006'
down_revision: str | None = '0005'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('proposal_questions', sa.Column('answer_requested_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f('ix_proposal_questions_answer_requested_at'), 'proposal_questions', ['answer_requested_at'])


def downgrade() -> None:
    op.drop_index(op.f('ix_proposal_questions_answer_requested_at'), table_name='proposal_questions')
    op.drop_column('proposal_questions', 'answer_requested_at')
