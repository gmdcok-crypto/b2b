"""발주업체에 협력사 코드를 둔다.

Revision ID: 20261217_02
Revises: 20261217_01
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.exc import OperationalError

revision: str = "20261217_02"
down_revision: str | None = "20261217_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("po_vendors")}
    if "code" not in columns:
        try:
            op.add_column("po_vendors", sa.Column("code", sa.String(20), nullable=False, server_default=""))
        except OperationalError as exc:
            message = str(getattr(exc, "orig", exc))
            if "1060" not in message and "Duplicate column" not in message:
                raise
            bind.rollback()
    suppliers = {
        (name or "").strip(): (code or "").strip()
        for code, name in bind.execute(sa.text("SELECT code, name FROM suppliers"))
    }
    blank = bind.execute(sa.text("SELECT id, name FROM po_vendors WHERE code IS NULL OR code = ''")).all()
    for vendor_id, name in blank:
        code = suppliers.get((name or "").strip(), "")
        if not code:
            continue
        bind.execute(
            sa.text("UPDATE po_vendors SET code = :code WHERE id = :id"),
            {"code": code[:20], "id": vendor_id},
        )


def downgrade() -> None:
    op.drop_column("po_vendors", "code")
