"""영업 입고처(receiving_locations) 테이블을 추가하고 GMS Ship To를 시드한다.

Revision ID: 20261204_01
Revises: 20261203_04
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261204_01"
down_revision: str | None = "20261203_04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "receiving_locations",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("address", sa.String(200), nullable=False, server_default=""),
        sa.Column("company_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), sa.ForeignKey("companies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("loc_type", sa.String(40), nullable=False, server_default="Ship To"),
        sa.Column("note", sa.String(200), nullable=False, server_default=""),
        sa.Column("use_status", sa.String(10), nullable=False, server_default="사용"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
        sa.CheckConstraint("use_status IN ('사용', '중지')", name="ck_receiving_locations_use_status"),
    )
    # GMS 회사명 정리 + Ship To 시드
    op.execute(
        "UPDATE companies SET name = '지엠에스이모빌리티(주)' WHERE code = 'GMS'"
    )
    conn = op.get_bind()
    gms = conn.execute(sa.text("SELECT id FROM companies WHERE code = 'GMS'")).first()
    gms_id = gms[0] if gms else None
    exists = conn.execute(sa.text("SELECT 1 FROM receiving_locations WHERE code = '23016'")).first()
    if not exists:
        conn.execute(
            sa.text(
                "INSERT INTO receiving_locations (code, address, company_id, loc_type, note, use_status) "
                "VALUES ('23016', 'RAMOS ARIZPE ENGINE#2 (23016)', :company_id, 'Ship To', 'GMS EDI Location', '사용')"
            ),
            {"company_id": gms_id},
        )


def downgrade() -> None:
    op.drop_table("receiving_locations")
