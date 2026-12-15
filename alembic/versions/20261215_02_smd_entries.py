"""SMD 양품관리 일별 기입 테이블을 추가한다.

Revision ID: 20261215_02
Revises: 20261215_01
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261215_02"
down_revision: str | None = "20261215_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "smd_entries",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("project", sa.String(100), nullable=False),
        sa.Column("stage", sa.Integer(), nullable=False),
        sa.Column("product_code", sa.String(40), nullable=False),
        sa.Column("row_key", sa.String(40), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("qty", sa.Float(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project", "stage", "product_code", "row_key", "day", name="uq_smd_entries_cell"),
    )
    op.create_index("ix_smd_entries_project_day", "smd_entries", ["project", "stage", "day"])


def downgrade() -> None:
    op.drop_index("ix_smd_entries_project_day", table_name="smd_entries")
    op.drop_table("smd_entries")
