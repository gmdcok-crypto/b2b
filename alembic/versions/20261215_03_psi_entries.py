"""프로젝트별 PSI 자재·일별 기입 테이블을 추가한다.

Revision ID: 20261215_03
Revises: 20261215_02
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261215_03"
down_revision: str | None = "20261215_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "psi_items",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("project", sa.String(100), nullable=False),
        sa.Column("part_no", sa.String(40), nullable=False),
        sa.Column("vendor_name", sa.String(100), nullable=False, server_default=""),
        sa.Column("spec", sa.String(120), nullable=False, server_default=""),
        sa.Column("opening_stock", sa.Float(), nullable=False, server_default="0"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("note", sa.String(200), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project", "part_no", name="uq_psi_items_part"),
    )
    op.create_index("ix_psi_items_project", "psi_items", ["project"])
    op.create_table(
        "psi_entries",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("project", sa.String(100), nullable=False),
        sa.Column("part_no", sa.String(40), nullable=False),
        sa.Column("row_key", sa.String(40), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("qty", sa.Float(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project", "part_no", "row_key", "day", name="uq_psi_entries_cell"),
    )
    op.create_index("ix_psi_entries_project_day", "psi_entries", ["project", "day"])
    op.create_index("ix_psi_entries_part", "psi_entries", ["part_no"])
    op.create_table(
        "psi_item_usages",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("project", sa.String(100), nullable=False),
        sa.Column("part_no", sa.String(40), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("ref_key", sa.String(40), nullable=False),
        sa.Column("qty_per", sa.Float(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project", "part_no", "kind", "ref_key", name="uq_psi_item_usages"),
    )
    op.create_index("ix_psi_item_usages_project_part", "psi_item_usages", ["project", "part_no"])


def downgrade() -> None:
    op.drop_index("ix_psi_item_usages_project_part", table_name="psi_item_usages")
    op.drop_table("psi_item_usages")
    op.drop_index("ix_psi_entries_part", table_name="psi_entries")
    op.drop_index("ix_psi_entries_project_day", table_name="psi_entries")
    op.drop_table("psi_entries")
    op.drop_index("ix_psi_items_project", table_name="psi_items")
    op.drop_table("psi_items")
