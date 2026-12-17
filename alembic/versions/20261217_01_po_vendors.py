"""발주업체를 따로 두고 발주품목의 업체명으로 채운다.

Revision ID: 20261217_01
Revises: 20261216_06
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261217_01"
down_revision: str | None = "20261216_06"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "po_vendors",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name", name="uq_po_vendors_name"),
    )
    op.execute(
        """
        INSERT INTO po_vendors (name, sort_order)
        SELECT vendor, MIN(sort_order)
        FROM po_sheet_lines
        WHERE vendor IS NOT NULL AND vendor <> ''
        GROUP BY vendor
        """
    )


def downgrade() -> None:
    op.drop_table("po_vendors")
