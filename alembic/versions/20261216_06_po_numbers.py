"""발주서 발주번호를 년월일과 일련번호로 저장한다.

Revision ID: 20261216_06
Revises: 20261216_05
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261216_06"
down_revision: str | None = "20261216_05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "po_numbers",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("issued_on", sa.Date(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("vendor", sa.String(100), nullable=False, server_default=""),
        sa.Column("period_from", sa.Date(), nullable=False),
        sa.Column("period_to", sa.Date(), nullable=False),
        sa.Column("number", sa.String(11), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("issued_on", "seq", name="uq_po_numbers_day_seq"),
        sa.UniqueConstraint("issued_on", "vendor", "period_from", "period_to", name="uq_po_numbers_doc"),
        sa.UniqueConstraint("number", name="uq_po_numbers_number"),
    )


def downgrade() -> None:
    op.drop_table("po_numbers")
