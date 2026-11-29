"""case_studies.department_ids / departments_edited

Case studies are tagged with practice departments (library filter, owning practice). Matching doesn't use them
(decided 2026-11-29; service categories were removed in 0005).

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0007'
down_revision: str | None = '0006'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('case_studies', sa.Column('department_ids', postgresql.ARRAY(sa.UUID()), nullable=False, server_default='{}'))
    op.add_column('case_studies', sa.Column('departments_edited', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column('case_studies', 'departments_edited')
    op.drop_column('case_studies', 'department_ids')
