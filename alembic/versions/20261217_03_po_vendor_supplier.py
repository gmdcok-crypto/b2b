"""발주업체가 협력사 행을 가리키게 한다.

Revision ID: 20261217_03
Revises: 20261217_02
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.exc import OperationalError

revision: str = "20261217_03"
down_revision: str | None = "20261217_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("po_vendors")}
    if "supplier_id" not in columns:
        try:
            op.add_column("po_vendors", sa.Column("supplier_id", sa.BigInteger(), nullable=True))
        except OperationalError as exc:
            message = str(getattr(exc, "orig", exc))
            if "1060" not in message and "Duplicate column" not in message:
                raise
            bind.rollback()
    suppliers = bind.execute(sa.text("SELECT id, code, name FROM suppliers")).all()
    by_code: dict[str, int] = {}
    by_name: dict[str, int] = {}
    for supplier_id, code, name in suppliers:
        key = (code or "").strip().upper()
        text = (name or "").strip()
        if key:
            by_code[key] = supplier_id
        if text:
            by_name[text] = supplier_id
    blank = bind.execute(
        sa.text("SELECT id, code, name FROM po_vendors WHERE supplier_id IS NULL")
    ).all()
    for vendor_id, code, name in blank:
        supplier_id = by_code.get((code or "").strip().upper()) or by_name.get((name or "").strip())
        if supplier_id is None:
            continue
        bind.execute(
            sa.text("UPDATE po_vendors SET supplier_id = :supplier_id WHERE id = :id"),
            {"supplier_id": supplier_id, "id": vendor_id},
        )


def downgrade() -> None:
    op.drop_column("po_vendors", "supplier_id")
