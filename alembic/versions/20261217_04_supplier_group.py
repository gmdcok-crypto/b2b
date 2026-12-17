"""협력사에 분류를 둔다.

Revision ID: 20261217_04
Revises: 20261217_03
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.exc import OperationalError

revision: str = "20261217_04"
down_revision: str | None = "20261217_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("suppliers")}
    if "group_name" in columns:
        return
    try:
        op.add_column("suppliers", sa.Column("group_name", sa.String(20), nullable=False, server_default=""))
    except OperationalError as exc:
        message = str(getattr(exc, "orig", exc))
        if "1060" not in message and "Duplicate column" not in message:
            raise
        bind.rollback()


def downgrade() -> None:
    op.drop_column("suppliers", "group_name")
