"""pre-qualification criteria met (marked by hand)

proposals.pq_met: {eligibility criterion item_key: true} for the criteria the team says the bidder meets.
Shown as "x of y mandatory met / x of y met" on the Overview score card. No automatic matching yet.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0004'
down_revision: str | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('proposals', sa.Column('pq_met', postgresql.JSONB(astext_type=sa.Text()), server_default='{}',
                                         nullable=False))


def downgrade() -> None:
    op.drop_column('proposals', 'pq_met')
