"""발주서 일별 발주수량 테이블을 추가한다.

Revision ID: 20261216_03
Revises: 20261216_02
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261216_03"
down_revision: str | None = "20261216_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "po_sheet_entries",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("item_code", sa.String(20), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("qty", sa.Float(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("item_code", "day", name="uq_po_sheet_entries_cell"),
    )
    op.create_index("ix_po_sheet_entries_day", "po_sheet_entries", ["day"])


def downgrade() -> None:
    op.drop_index("ix_po_sheet_entries_day", table_name="po_sheet_entries")
    op.drop_table("po_sheet_entries")
