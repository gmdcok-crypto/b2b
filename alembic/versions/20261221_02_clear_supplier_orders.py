"""테스트 초기화를 위해 발송된 협력사 발주 데이터를 비운다.

Revision ID: 20261221_02
Revises: 20261221_01
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261221_02"
down_revision: str | None = "20261221_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for table in ("order_pdfs", "order_lines", "orders", "po_numbers"):
        if inspector.has_table(table):
            op.execute(sa.text(f"DELETE FROM {table}"))


def downgrade() -> None:
    # 지운 테스트 발주 데이터는 복원하지 않는다.
    pass
