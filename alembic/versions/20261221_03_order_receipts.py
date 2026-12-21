"""모바일 QR 입고확인 기록을 저장하는 order_receipts 테이블을 만든다.

Revision ID: 20261221_03
Revises: 20261221_02
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.exc import OperationalError

revision: str = "20261221_03"
down_revision: str | None = "20261221_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("order_receipts"):
        return
    try:
        op.create_table(
            "order_receipts",
            sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
            sa.Column("order_id", sa.BigInteger(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("received_date", sa.Date(), nullable=False),
            sa.Column("received_by", sa.String(100), nullable=False, server_default=""),
            sa.Column("psi_applied", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("received_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        )
    except OperationalError as exc:
        if "1050" not in str(exc) and "already exists" not in str(exc).lower():
            raise
        bind.rollback()


def downgrade() -> None:
    bind = op.get_bind()
    if sa.inspect(bind).has_table("order_receipts"):
        op.drop_table("order_receipts")
