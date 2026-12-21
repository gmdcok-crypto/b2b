"""발송된 구매발주서 PDF 파일을 저장하는 order_pdfs 테이블을 만든다.

Revision ID: 20261221_01
Revises: 20261217_05
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import MEDIUMBLOB
from sqlalchemy.exc import OperationalError

revision: str = "20261221_01"
down_revision: str | None = "20261217_05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("order_pdfs"):
        return
    try:
        op.create_table(
            "order_pdfs",
            sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
            sa.Column("order_id", sa.BigInteger(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("filename", sa.String(200), nullable=False, server_default=""),
            sa.Column("pdf_data", sa.LargeBinary().with_variant(MEDIUMBLOB(), "mysql"), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        )
    except OperationalError as exc:
        if "1050" not in str(exc) and "already exists" not in str(exc).lower():
            raise
        bind.rollback()


def downgrade() -> None:
    bind = op.get_bind()
    if sa.inspect(bind).has_table("order_pdfs"):
        op.drop_table("order_pdfs")
