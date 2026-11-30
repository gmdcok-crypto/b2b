"""품목 분류 테이블(item_groups)을 만들고 기본 분류를 일반구매·치공구로 둔다.

기존 분류(원자재, 기자재 등)는 일반구매로 옮긴다. 치공구 품목은 품목 화면에서 다시 지정한다.

Revision ID: 20261130_01
Revises: 20261124_02
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261130_01"
down_revision: str | None = "20261124_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "item_groups",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer, "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(20), nullable=False, unique=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.execute(
        "INSERT INTO item_groups (name, sort_order) VALUES ('일반구매', 1), ('치공구', 2)"
    )
    op.execute(
        "UPDATE items SET group_name = '일반구매' "
        "WHERE group_name NOT IN ('일반구매', '치공구')"
    )


def downgrade() -> None:
    op.drop_table("item_groups")
