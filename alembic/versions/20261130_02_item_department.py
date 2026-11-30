"""품목 테이블(items)에 부서(department) 컬럼을 추가한다.

Revision ID: 20261130_02
Revises: 20261130_01
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261130_02"
down_revision: str | None = "20261130_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "items",
        sa.Column("department", sa.String(40), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("items", "department")
