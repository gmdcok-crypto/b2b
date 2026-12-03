"""제품 BOM·BOM 라인 테이블을 추가한다.

Revision ID: 20261203_04
Revises: 20261203_03
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261203_04"
down_revision: str | None = "20261203_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "boms",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("product_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("note", sa.String(200), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_table(
        "bom_lines",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("bom_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), sa.ForeignKey("boms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("component_item_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), sa.ForeignKey("items.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("qty_per", sa.Float(), nullable=False, server_default="1"),
        sa.Column("note", sa.String(200), nullable=False, server_default=""),
        sa.UniqueConstraint("bom_id", "component_item_id", name="uq_bom_lines_component"),
    )


def downgrade() -> None:
    op.drop_table("bom_lines")
    op.drop_table("boms")
