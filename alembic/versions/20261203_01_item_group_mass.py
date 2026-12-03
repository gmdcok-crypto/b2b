"""품목 분류에 양산품을 추가한다.

Revision ID: 20261203_01
Revises: 20261130_02
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261203_01"
down_revision: str | None = "20261130_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    conn = op.get_bind()
    exists = conn.execute(sa.text("SELECT 1 FROM item_groups WHERE name = '양산품'")).first()
    if exists:
        return
    max_order = conn.execute(sa.text("SELECT COALESCE(MAX(sort_order), 0) FROM item_groups")).scalar() or 0
    conn.execute(
        sa.text("INSERT INTO item_groups (name, sort_order) VALUES ('양산품', :sort_order)"),
        {"sort_order": int(max_order) + 1},
    )


def downgrade() -> None:
    op.execute("DELETE FROM item_groups WHERE name = '양산품'")
