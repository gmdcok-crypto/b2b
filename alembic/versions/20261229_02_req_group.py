"""구매 계정 그룹에 구매청구를 추가한다.

Revision ID: 20261229_02
Revises: 20261229_01
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261229_02"
down_revision: str | None = "20261229_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_CHECK = "dept_group IN ('ADMIN', '영업', '회계', '생산', 'SMD', '구매', '구매청구')"
OLD_CHECK = "dept_group IN ('ADMIN', '영업', '회계', '생산', 'SMD', '구매')"


def _group_check(bind) -> str | None:
    inspector = sa.inspect(bind)
    if not inspector.has_table("buyer_accounts"):
        return None
    for item in inspector.get_check_constraints("buyer_accounts"):
        if item.get("name") == "ck_buyer_accounts_dept_group":
            return str(item.get("sqltext") or "")
    return None


def upgrade() -> None:
    bind = op.get_bind()
    current = _group_check(bind)
    if current and "구매청구" in current:
        return
    with op.batch_alter_table("buyer_accounts") as batch:
        if current is not None:
            batch.drop_constraint("ck_buyer_accounts_dept_group", type_="check")
        batch.create_check_constraint("ck_buyer_accounts_dept_group", NEW_CHECK)


def downgrade() -> None:
    bind = op.get_bind()
    current = _group_check(bind)
    if current is None or "구매청구" not in current:
        return
    op.execute(sa.text("UPDATE buyer_accounts SET dept_group = '생산' WHERE dept_group = '구매청구'"))
    with op.batch_alter_table("buyer_accounts") as batch:
        batch.drop_constraint("ck_buyer_accounts_dept_group", type_="check")
        batch.create_check_constraint("ck_buyer_accounts_dept_group", OLD_CHECK)
