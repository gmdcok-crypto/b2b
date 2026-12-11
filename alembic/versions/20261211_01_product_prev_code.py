"""제품에 설변 직전 코드(prev_code) 컬럼을 추가한다.

Revision ID: 20261211_01
Revises: 20261205_02
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261211_01"
down_revision: str | None = "20261205_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("prev_code", sa.String(20), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("products", "prev_code")
