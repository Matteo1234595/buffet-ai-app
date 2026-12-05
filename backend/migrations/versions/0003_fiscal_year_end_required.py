"""Remove the implicit 31 December default from entity.fiscal_year_end.

The column stays NOT NULL with its format CHECK; existing rows keep their stored value
(no data is rewritten). From now on every insert must state the fiscal year end
explicitly: a statement period is never derived from an assumed date.

Note: rows created before this migration without an explicit value hold '12-31' from the
old default and cannot be told apart from an explicit choice. On the local development
databases only synthetic FORGE-TEST data exists, so no reconciliation is needed.

Revision ID: 0003
Revises: 0002
"""

from __future__ import annotations

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE entity ALTER COLUMN fiscal_year_end DROP DEFAULT")


def downgrade() -> None:
    op.execute("ALTER TABLE entity ALTER COLUMN fiscal_year_end SET DEFAULT '12-31'")
