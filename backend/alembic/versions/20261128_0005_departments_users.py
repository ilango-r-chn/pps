"""departments, users and proposal departments; service categories removed

- departments: practice (Pre-Sales, Cloud…) and delivery (India, APAC…) departments, set up by hand in Setup.
- users: app users in the database (name, email, one department, one role), replacing config/users.yaml, which now
  only seeds the first users (`python -m app.seed`).
- proposal_departments: departments the Bid Team assigns to a proposal, with people from each (informational).
- Service categories and the AI's category tagging are removed: the service_categories table goes, and saved edits
  of the Overview's service_categories field are deleted (the field no longer exists).

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-28
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)]


def upgrade() -> None:
    op.create_table(
        'departments',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('type', sa.String(length=20), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        *_timestamps(),
        sa.CheckConstraint("type IN ('practice', 'delivery')", name=op.f('ck_departments_type_valid')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_departments')),
        sa.UniqueConstraint('type', 'name', name='uq_departments_type_name'),
    )
    op.create_table(
        'users',
        sa.Column('id', sa.String(length=100), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('email', sa.String(length=320), nullable=False),
        sa.Column('department_id', sa.UUID(), nullable=True),
        sa.Column('role', sa.String(length=20), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.true()),
        *_timestamps(),
        sa.CheckConstraint("role IN ('bid_team', 'delivery', 'practice')", name=op.f('ck_users_role_valid')),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], name=op.f('fk_users_department_id_departments'),
                                ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
        sa.UniqueConstraint('email', name=op.f('uq_users_email')),
    )
    op.create_table(
        'proposal_departments',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('proposal_id', sa.UUID(), nullable=False),
        sa.Column('department_id', sa.UUID(), nullable=False),
        sa.Column('user_ids', postgresql.ARRAY(sa.String(length=100)), nullable=False, server_default='{}'),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        *_timestamps(),
        sa.ForeignKeyConstraint(['proposal_id'], ['proposals.id'], name=op.f('fk_proposal_departments_proposal_id_proposals'),
                                ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'],
                                name=op.f('fk_proposal_departments_department_id_departments'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_proposal_departments')),
        sa.UniqueConstraint('proposal_id', 'department_id', name='uq_proposal_departments_dept'),
    )
    op.create_index(op.f('ix_proposal_departments_proposal_id'), 'proposal_departments', ['proposal_id'], unique=False)
    op.execute("DELETE FROM field_overrides WHERE section = 'overview' AND field = 'service_categories'")
    op.drop_table('service_categories')


def downgrade() -> None:
    op.create_table(
        'service_categories',
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('parent_id', sa.UUID(), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('id', sa.UUID(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(['parent_id'], ['service_categories.id'],
                                name=op.f('fk_service_categories_parent_id_service_categories'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_service_categories')),
    )
    op.drop_index(op.f('ix_proposal_departments_proposal_id'), table_name='proposal_departments')
    op.drop_table('proposal_departments')
    op.drop_table('users')
    op.drop_table('departments')
