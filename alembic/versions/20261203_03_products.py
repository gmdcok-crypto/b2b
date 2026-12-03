"""회사·제품 테이블을 추가하고 기본 회사 2곳을 시드한다.

Revision ID: 20261203_03
Revises: 20261203_02
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261203_03"
down_revision: str | None = "20261203_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(20), nullable=False, unique=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("use_status", sa.String(10), nullable=False, server_default="사용"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.CheckConstraint("use_status IN ('사용', '중지')", name="ck_companies_use_status"),
    )
    op.create_table(
        "products",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(20), nullable=False, unique=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("company_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), sa.ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("unit", sa.String(10), nullable=False, server_default="EA"),
        sa.Column("note", sa.String(200), nullable=False, server_default=""),
        sa.Column("use_status", sa.String(10), nullable=False, server_default="사용"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
        sa.CheckConstraint("use_status IN ('사용', '중지')", name="ck_products_use_status"),
    )
    op.execute(
        "INSERT INTO companies (code, name, use_status) VALUES "
        "('GST', '(주)지에스테크', '사용'), "
        "('GMS', '(주)지엠에서모빌리티', '사용')"
    )


def downgrade() -> None:
    op.drop_table("products")
    op.drop_table("companies")
