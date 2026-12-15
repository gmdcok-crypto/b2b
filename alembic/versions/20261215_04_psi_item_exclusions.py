"""PSI에서 삭제한 부자재 제외 목록을 추가한다.

Revision ID: 20261215_04
Revises: 20261215_03
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261215_04"
down_revision: str | None = "20261215_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "psi_item_exclusions",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("project", sa.String(100), nullable=False),
        sa.Column("part_no", sa.String(40), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project", "part_no", name="uq_psi_item_exclusions"),
    )
    op.create_index("ix_psi_item_exclusions_project", "psi_item_exclusions", ["project"])


def downgrade() -> None:
    op.drop_index("ix_psi_item_exclusions_project", table_name="psi_item_exclusions")
    op.drop_table("psi_item_exclusions")
