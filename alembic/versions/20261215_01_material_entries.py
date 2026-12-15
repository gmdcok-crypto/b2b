"""프로젝트별 소재 입출고 테이블을 추가한다.

Revision ID: 20261215_01
Revises: 20261211_01
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261215_01"
down_revision: str | None = "20261211_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "material_product_meta",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("project", sa.String(100), nullable=False),
        sa.Column("product_code", sa.String(20), nullable=False),
        sa.Column("pack_qty", sa.Float(), nullable=False, server_default="0"),
        sa.Column("note", sa.String(200), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project", "product_code", name="uq_material_product_meta"),
    )
    op.create_table(
        "material_entries",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("project", sa.String(100), nullable=False),
        sa.Column("product_code", sa.String(20), nullable=False),
        sa.Column("row_key", sa.String(40), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("qty", sa.Float(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project", "product_code", "row_key", "day", name="uq_material_entries_cell"),
    )
    op.create_index("ix_material_entries_project_day", "material_entries", ["project", "day"])
    op.create_index("ix_material_entries_product", "material_entries", ["product_code"])


def downgrade() -> None:
    op.drop_index("ix_material_entries_product", table_name="material_entries")
    op.drop_index("ix_material_entries_project_day", table_name="material_entries")
    op.drop_table("material_entries")
    op.drop_table("material_product_meta")
