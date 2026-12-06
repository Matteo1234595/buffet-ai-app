"""Accept only fiscal year ends that are real calendar dates every year (review R-14).

The previous CHECK accepted impossible dates such as 02-31. Existing rows are not
rewritten: if any row violates the new rule, the migration fails and the row must be
corrected explicitly (only synthetic FORGE-TEST data exists in development).

Revision ID: 0004
Revises: 0003
"""

from __future__ import annotations

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

VALID = (
    r"^((01|03|05|07|08|10|12)-(0[1-9]|[12][0-9]|3[01])"
    r"|(04|06|09|11)-(0[1-9]|[12][0-9]|30)"
    r"|02-(0[1-9]|1[0-9]|2[0-8]))$"
)
PREVIOUS = r"^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$"


def upgrade() -> None:
    op.execute("ALTER TABLE entity DROP CONSTRAINT entity_fiscal_year_end_check")
    op.execute(
        "ALTER TABLE entity ADD CONSTRAINT entity_fiscal_year_end_check "
        f"CHECK (fiscal_year_end ~ '{VALID}')"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE entity DROP CONSTRAINT entity_fiscal_year_end_check")
    op.execute(
        "ALTER TABLE entity ADD CONSTRAINT entity_fiscal_year_end_check "
        f"CHECK (fiscal_year_end ~ '{PREVIOUS}')"
    )
