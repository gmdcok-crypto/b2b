"""발주업체에 협력사 코드를 둔다.

Revision ID: 20261217_02
Revises: 20261217_01
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261217_02"
down_revision: str | None = "20261217_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("po_vendors")}
    if "code" not in columns:
        op.add_column("po_vendors", sa.Column("code", sa.String(20), nullable=False, server_default=""))
    if bind.dialect.name == "mysql":
        op.execute(
            """
            UPDATE po_vendors AS v
            INNER JOIN suppliers AS s ON s.name = v.name
            SET v.code = s.code
            """
        )
        return
    op.execute(
        """
        UPDATE po_vendors
        SET code = (SELECT code FROM suppliers WHERE suppliers.name = po_vendors.name)
        WHERE EXISTS (SELECT 1 FROM suppliers WHERE suppliers.name = po_vendors.name)
        """
    )


def downgrade() -> None:
    op.drop_column("po_vendors", "code")
