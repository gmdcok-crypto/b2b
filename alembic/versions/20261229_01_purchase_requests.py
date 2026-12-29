"""구매청구서와 계정 회사·청구부서 컬럼을 추가한다.

Revision ID: 20261229_01
Revises: 20261221_03
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.exc import OperationalError

revision: str = "20261229_01"
down_revision: str | None = "20261221_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(bind, table: str) -> set[str]:
    inspector = sa.inspect(bind)
    if not inspector.has_table(table):
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    account_cols = _columns(bind, "buyer_accounts")
    for name, length in (("req_company", 100), ("req_dept", 40)):
        if name in account_cols:
            continue
        try:
            op.add_column(
                "buyer_accounts",
                sa.Column(name, sa.String(length), nullable=False, server_default=""),
            )
        except OperationalError as exc:
            message = str(getattr(exc, "orig", exc))
            if "1060" not in message and "Duplicate column" not in message:
                raise
            bind.rollback()

    if sa.inspect(bind).has_table("purchase_requests"):
        return
    try:
        op.create_table(
            "purchase_requests",
            sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
            sa.Column("doc_no", sa.String(20), nullable=False, unique=True),
            sa.Column("company", sa.String(100), nullable=False),
            sa.Column("department", sa.String(40), nullable=False),
            sa.Column("request_date", sa.Date(), nullable=False),
            sa.Column("due_date", sa.Date(), nullable=True),
            sa.Column("status", sa.String(10), nullable=False, server_default="작성"),
            sa.Column("writer_username", sa.String(80), nullable=False, server_default=""),
            sa.Column("writer_name", sa.String(100), nullable=False, server_default=""),
            sa.Column("approver_username", sa.String(80), nullable=False, server_default=""),
            sa.Column("approver_name", sa.String(100), nullable=False, server_default=""),
            sa.Column("approved_at", sa.DateTime(), nullable=True),
            sa.Column("reject_note", sa.String(200), nullable=False, server_default=""),
            sa.Column("purchase_note", sa.String(500), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.CheckConstraint("status IN ('작성', '결재중', '부서승인', '반려')", name="ck_purchase_requests_status"),
        )
        op.create_table(
            "purchase_request_lines",
            sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
            sa.Column("request_id", sa.BigInteger(), sa.ForeignKey("purchase_requests.id", ondelete="CASCADE"), nullable=False),
            sa.Column("line_no", sa.Integer(), nullable=False),
            sa.Column("item_name", sa.String(120), nullable=False, server_default=""),
            sa.Column("spec", sa.String(120), nullable=False, server_default=""),
            sa.Column("purpose", sa.String(120), nullable=False, server_default=""),
            sa.Column("qty", sa.Float(), nullable=False, server_default="0"),
            sa.Column("note", sa.String(200), nullable=False, server_default=""),
        )
    except OperationalError as exc:
        if "1050" not in str(exc) and "already exists" not in str(exc).lower():
            raise
        bind.rollback()


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("purchase_request_lines"):
        op.drop_table("purchase_request_lines")
    if inspector.has_table("purchase_requests"):
        op.drop_table("purchase_requests")
    account_cols = _columns(bind, "buyer_accounts")
    if "req_dept" in account_cols:
        op.drop_column("buyer_accounts", "req_dept")
    if "req_company" in account_cols:
        op.drop_column("buyer_accounts", "req_company")
