"""품목에 구분(division) 컬럼을 추가한다. 양산품 NO 값을 담는다.

Revision ID: 20261203_02
Revises: 20261203_01
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261203_02"
down_revision: str | None = "20261203_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "items",
        sa.Column("division", sa.String(40), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("items", "division")
