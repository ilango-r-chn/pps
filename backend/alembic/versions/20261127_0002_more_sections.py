"""extraction sections: eligibility, penalties, slas

Allows the new proposal screens (spec §4.7–4.9) in extractions, field_overrides and section_reviews.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-27
"""
from collections.abc import Sequence

from alembic import op

revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("extractions", "field_overrides", "section_reviews")
OLD = "section IN ('overview', 'pricing', 'requirements')"
NEW = "section IN ('overview', 'pricing', 'requirements', 'eligibility', 'penalties', 'slas')"


def _swap(condition: str) -> None:
    for t in TABLES:
        op.drop_constraint(op.f(f"ck_{t}_section_valid"), t, type_="check")
        op.create_check_constraint(op.f(f"ck_{t}_section_valid"), t, condition)


def upgrade() -> None:
    _swap(NEW)


def downgrade() -> None:
    op.execute("DELETE FROM section_reviews WHERE section IN ('eligibility', 'penalties', 'slas')")
    op.execute("DELETE FROM field_overrides WHERE section IN ('eligibility', 'penalties', 'slas')")
    op.execute("DELETE FROM extractions WHERE section IN ('eligibility', 'penalties', 'slas')")
    _swap(OLD)
