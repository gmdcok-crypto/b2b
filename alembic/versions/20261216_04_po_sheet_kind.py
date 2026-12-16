"""발주서 수량에 발주·입고 구분을 둔다.

Revision ID: 20261216_04
Revises: 20261216_03
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261216_04"
down_revision: str | None = "20261216_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "po_sheet_entries",
        sa.Column("kind", sa.String(10), nullable=False, server_default="발주"),
    )
    op.drop_constraint("uq_po_sheet_entries_cell", "po_sheet_entries", type_="unique")
    op.create_unique_constraint("uq_po_sheet_entries_cell", "po_sheet_entries", ["item_code", "kind", "day"])


def downgrade() -> None:
    op.drop_constraint("uq_po_sheet_entries_cell", "po_sheet_entries", type_="unique")
    op.drop_column("po_sheet_entries", "kind")
    op.create_unique_constraint("uq_po_sheet_entries_cell", "po_sheet_entries", ["item_code", "day"])
