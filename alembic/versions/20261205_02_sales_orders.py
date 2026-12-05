"""수주(EDI Material Release) 릴리즈·라인·변경이력 테이블을 추가한다.

Revision ID: 20261205_02
Revises: 20261205_01
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261205_02"
down_revision: str | None = "20261205_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sales_order_releases",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("doc_no", sa.String(20), nullable=False, unique=True),
        sa.Column("release_number", sa.String(40), nullable=False, server_default=""),
        sa.Column("release_date", sa.String(20), nullable=False, server_default=""),
        sa.Column("horizon_from", sa.String(20), nullable=False, server_default=""),
        sa.Column("horizon_to", sa.String(20), nullable=False, server_default=""),
        sa.Column("ship_from_code", sa.String(40), nullable=False, server_default=""),
        sa.Column("ship_from_name", sa.String(120), nullable=False, server_default=""),
        sa.Column("ship_to_code", sa.String(40), nullable=False, server_default=""),
        sa.Column("ship_to_address", sa.String(200), nullable=False, server_default=""),
        sa.Column(
            "company_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            sa.ForeignKey("companies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("original_name", sa.String(200), nullable=False, server_default=""),
        sa.Column("stored_name", sa.String(240), nullable=False, unique=True),
        sa.Column("note", sa.String(200), nullable=False, server_default=""),
        sa.Column("created_by", sa.String(100), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_table(
        "sales_order_lines",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column(
            "release_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            sa.ForeignKey("sales_order_releases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("part_number", sa.String(40), nullable=False),
        sa.Column("part_name", sa.String(120), nullable=False, server_default=""),
        sa.Column("po_number", sa.String(40), nullable=False, server_default=""),
        sa.Column("week_start", sa.String(20), nullable=False),
        sa.Column("forecast_type", sa.String(20), nullable=False, server_default="Planning"),
        sa.Column("qty", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "sales_order_changes",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column(
            "from_release_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            sa.ForeignKey("sales_order_releases.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "to_release_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            sa.ForeignKey("sales_order_releases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("part_number", sa.String(40), nullable=False, server_default=""),
        sa.Column("ship_to_code", sa.String(40), nullable=False, server_default=""),
        sa.Column("week_start", sa.String(20), nullable=False, server_default=""),
        sa.Column("change_type", sa.String(20), nullable=False),
        sa.Column("before_qty", sa.Integer(), nullable=True),
        sa.Column("after_qty", sa.Integer(), nullable=True),
        sa.Column("before_forecast", sa.String(20), nullable=False, server_default=""),
        sa.Column("after_forecast", sa.String(20), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("sales_order_changes")
    op.drop_table("sales_order_lines")
    op.drop_table("sales_order_releases")
