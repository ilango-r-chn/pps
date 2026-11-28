"""score estimates; remove group confirmation

- proposals.score_estimates: the team's estimated marks per technical evaluation criterion (Evaluation screen).
- Group confirmation is gone (a value is either in the RFP or not; user edits are kept). Confirmations that only
  froze the AI's value are deleted, so those values follow the AI again; confirmations of a user's own value
  become edits. section_reviews is dropped. Auditing of who changed what is a later, separate feature.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SECTIONS = "section IN ('overview', 'pricing', 'requirements', 'eligibility', 'penalties', 'slas')"


def upgrade() -> None:
    op.add_column('proposals', sa.Column('score_estimates', postgresql.JSONB(astext_type=sa.Text()),
                                         server_default='{}', nullable=False))
    op.execute("DELETE FROM field_overrides WHERE status = 'confirmed' "
               "AND value IS NOT DISTINCT FROM ai_value_at_edit")
    op.execute("UPDATE field_overrides SET status = 'edited' WHERE status = 'confirmed'")
    op.drop_constraint(op.f('ck_field_overrides_status_valid'), 'field_overrides', type_='check')
    op.create_check_constraint(op.f('ck_field_overrides_status_valid'), 'field_overrides',
                               "status IN ('edited', 'deleted', 'added')")
    op.drop_index(op.f('ix_section_reviews_proposal_id'), table_name='section_reviews')
    op.drop_table('section_reviews')


def downgrade() -> None:
    op.create_table(
        'section_reviews',
        sa.Column('proposal_id', sa.UUID(), nullable=False),
        sa.Column('section', sa.String(length=20), nullable=False),
        sa.Column('group', sa.String(length=50), nullable=False),
        sa.Column('confirmed_by', sa.String(length=100), nullable=False),
        sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint(SECTIONS, name=op.f('ck_section_reviews_section_valid')),
        sa.ForeignKeyConstraint(['proposal_id'], ['proposals.id'], name=op.f('fk_section_reviews_proposal_id_proposals'),
                                ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_section_reviews')),
        sa.UniqueConstraint('proposal_id', 'section', 'group', name='uq_section_reviews_group'),
    )
    op.create_index(op.f('ix_section_reviews_proposal_id'), 'section_reviews', ['proposal_id'], unique=False)
    op.drop_constraint(op.f('ck_field_overrides_status_valid'), 'field_overrides', type_='check')
    op.create_check_constraint(op.f('ck_field_overrides_status_valid'), 'field_overrides',
                               "status IN ('edited', 'confirmed', 'deleted', 'added')")
    op.drop_column('proposals', 'score_estimates')
