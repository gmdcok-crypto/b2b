"""출하일 이전으로 배분됐던 조립계획(발주)을 지운다.

Revision ID: 20261216_02
Revises: 20261216_01
Create Date: 2026-12-16

예전 배분은 출하일 직전 5일(D-5..D-1)이었다.
지금 배분은 출하일 포함 이후 5일(D..D+4)이다.
직전 5일 칸을 지우고, 그 중 현재 구간에 해당하는 날만 다시 넣는다.
"""

from collections.abc import Sequence
from datetime import date, timedelta

import sqlalchemy as sa
from alembic import op

revision: str = "20261216_02"
down_revision: str | None = "20261216_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _as_date(value) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _part(qty: float) -> float:
    if qty <= 0:
        return 0.0
    return float(int(qty / 5.0 + 0.5))


def upgrade() -> None:
    conn = op.get_bind()
    ships = conn.execute(
        sa.text(
            "SELECT project, product_code, day, qty FROM material_entries WHERE row_key = 'ship_qty'"
        )
    ).mappings().all()

    old_keys: set[tuple[str, str, date]] = set()
    new_qty: dict[tuple[str, str, date], float] = {}
    for row in ships:
        qty = float(row["qty"] or 0)
        part = _part(qty)
        if part == 0:
            continue
        project = row["project"]
        code = row["product_code"]
        ship_day = _as_date(row["day"])
        for offset in range(1, 6):
            old_keys.add((project, code, ship_day - timedelta(days=offset)))
        for offset in range(0, 5):
            key = (project, code, ship_day + timedelta(days=offset))
            new_qty[key] = float(new_qty.get(key) or 0) + part

    delete_sql = sa.text(
        """
        DELETE FROM material_entries
        WHERE project = :project
          AND product_code = :code
          AND row_key = 'assembly_plan'
          AND day = :day
        """
    )
    for project, code, day in old_keys:
        conn.execute(delete_sql, {"project": project, "code": code, "day": day})

    insert_sql = sa.text(
        """
        INSERT INTO material_entries (project, product_code, row_key, day, qty)
        VALUES (:project, :code, 'assembly_plan', :day, :qty)
        """
    )
    for key, qty in new_qty.items():
        if key not in old_keys or qty == 0:
            continue
        project, code, day = key
        conn.execute(insert_sql, {"project": project, "code": code, "day": day, "qty": qty})


def downgrade() -> None:
    # 지운 이전 배분 수량은 복원하지 않는다.
    pass
