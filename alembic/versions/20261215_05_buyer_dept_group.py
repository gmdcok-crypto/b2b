"""구매 계정에 조직 그룹(dept_group) 컬럼을 추가한다.

Revision ID: 20261215_05
Revises: 20261215_04
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261215_05"
down_revision: str | None = "20261215_04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "buyer_accounts",
        sa.Column("dept_group", sa.String(20), nullable=False, server_default="구매"),
    )
    # 기존 계정은 구매 그룹으로 둔다
    op.execute(sa.text("UPDATE buyer_accounts SET dept_group = '구매' WHERE dept_group IS NULL OR dept_group = ''"))


def downgrade() -> None:
    op.drop_column("buyer_accounts", "dept_group")
