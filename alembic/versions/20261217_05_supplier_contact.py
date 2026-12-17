"""협력사 담당자 직위와 전화번호를 채운다.

Revision ID: 20261217_05
Revises: 20261217_04
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.exc import OperationalError

revision: str = "20261217_05"
down_revision: str | None = "20261217_04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# 이름, 직위, 담당자전화번호. 업체명은 기존 표기 그대로 맞춘다.
CONTACTS = (
    ("대한오토텍", "김성주", "과장", "010-8474-9004"),
    ("인동테크", "송재윤", "차장", "010-7160-3365"),
    ("패더럴모굴", "안주민", "사원", "010-7273-3536"),
    ("한일정공", "조남식", "과장", "010-8817-4106"),
    ("대광금속", "서현일", "이사", "010-3854-7366"),
    ("와이엠_창원", "송현진", "소장", "010-4129-1225"),
    ("와이엠_울산", "권규석", "주임", "010-2740-8947"),
    ("한울테크로", "유유형", "대표", "010-3847-7386"),
    ("태양금속", "장진상", "대리", "010-2038-7557"),
    ("삼원기업", "김일식", "부장", "010-6241-2866"),
    ("승은산업", "이호석", "대표", "010-7277-1144"),
    ("진양오일씰", "박주완", "과장", "010-2520-3913"),
    ("현광금속", "김미성", "이사", "010-5575-9858"),
    ("우신금속", "주세현", "책임", "010-8805-8944"),
    ("창신금속", "설정수", "대표", "010-4480-0501"),
    ("케이엠", "지순호", "대표", "010-2797-7612"),
)


def _key(name: str) -> str:
    text = (name or "").replace(" ", "").replace("_", "")
    if text == "페더럴모굴":
        return "패더럴모굴"
    return text


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("suppliers")}
    if "title" not in columns:
        try:
            op.add_column("suppliers", sa.Column("title", sa.String(20), nullable=False, server_default=""))
        except OperationalError as exc:
            message = str(getattr(exc, "orig", exc))
            if "1060" not in message and "Duplicate column" not in message:
                raise
            bind.rollback()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("suppliers")}
    if "contact_phone" not in columns:
        try:
            op.add_column("suppliers", sa.Column("contact_phone", sa.String(30), nullable=False, server_default=""))
        except OperationalError as exc:
            message = str(getattr(exc, "orig", exc))
            if "1060" not in message and "Duplicate column" not in message:
                raise
            bind.rollback()
    by_name = {
        _key(name): (contact, title, phone)
        for name, contact, title, phone in CONTACTS
    }
    rows = bind.execute(sa.text("SELECT id, name FROM suppliers")).all()
    for supplier_id, name in rows:
        found = by_name.get(_key(name))
        if found is None:
            continue
        contact, title, phone = found
        bind.execute(
            sa.text(
                "UPDATE suppliers SET contact = :contact, title = :title, contact_phone = :phone WHERE id = :id"
            ),
            {"contact": contact, "title": title, "phone": phone, "id": supplier_id},
        )


def downgrade() -> None:
    op.drop_column("suppliers", "contact_phone")
    op.drop_column("suppliers", "title")
