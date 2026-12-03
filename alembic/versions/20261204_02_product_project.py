"""제품에 프로젝트(project) 컬럼을 추가한다.

Revision ID: 20261204_02
Revises: 20261204_01
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261204_02"
down_revision: str | None = "20261204_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("project", sa.String(100), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("products", "project")
