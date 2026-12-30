"""가공 청구부서를 생산으로 통일한다.

Revision ID: 20261230_01
Revises: 20261229_02
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261230_01"
down_revision: str | None = "20261229_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_DEPARTMENTS = ("가공1_HIGH", "가공2_LOW", "가공3_BEV(GMS)")


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    params = {f"dept_{index}": name for index, name in enumerate(OLD_DEPARTMENTS)}
    placeholders = ", ".join(f":dept_{index}" for index in range(len(OLD_DEPARTMENTS)))
    if "buyer_accounts" in tables and "req_dept" in {column["name"] for column in inspector.get_columns("buyer_accounts")}:
        bind.execute(
            sa.text(f"UPDATE buyer_accounts SET req_dept = '생산' WHERE req_dept IN ({placeholders})"),
            params,
        )
    if "purchase_requests" in tables:
        bind.execute(
            sa.text(f"UPDATE purchase_requests SET department = '생산' WHERE department IN ({placeholders})"),
            params,
        )


def downgrade() -> None:
    return
