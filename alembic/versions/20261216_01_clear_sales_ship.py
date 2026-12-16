"""영업팀 출하에 남아 있던 EDI 자동 입력 값을 비운다.

Revision ID: 20261216_01
Revises: 20261215_05
Create Date: 2026-12-16

영업팀 출하(sales_ship)는 실제 출하를 직접 입력하는 행이다.
이전에 주차별 수주가 이 행에 들어가 있던 값을 모두 지운다.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261216_01"
down_revision: str | None = "20261215_05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(sa.text("DELETE FROM material_entries WHERE row_key = 'sales_ship'"))


def downgrade() -> None:
    # 지운 수량은 복원하지 않는다.
    pass
