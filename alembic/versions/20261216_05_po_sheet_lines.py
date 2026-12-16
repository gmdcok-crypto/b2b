"""발주서 품목 행을 두고 엑셀의 업체·품번·품명을 넣는다.

Revision ID: 20261216_05
Revises: 20261216_04
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261216_05"
down_revision: str | None = "20261216_04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "po_sheet_lines",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("vendor", sa.String(100), nullable=False, server_default=""),
        sa.Column("item_code", sa.String(40), nullable=False, server_default=""),
        sa.Column("item_name", sa.String(120), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    table = sa.table(
        "po_sheet_lines",
        sa.column("sort_order", sa.Integer),
        sa.column("vendor", sa.String),
        sa.column("item_code", sa.String),
        sa.column("item_name", sa.String),
    )
    op.bulk_insert(
        table,
        [

            {"sort_order": 1, "vendor": "대한오토텍", "item_code": "24064012", "item_name": "76 Center Support"},
            {"sort_order": 2, "vendor": "대한오토텍", "item_code": "40009410", "item_name": "CSS50V Bracket"},
            {"sort_order": 3, "vendor": "대한오토텍", "item_code": "40009427", "item_name": "CSS50V Bracket"},
            {"sort_order": 4, "vendor": "대한오토텍", "item_code": "40009428", "item_name": "CSS50V Bracket"},
            {"sort_order": 5, "vendor": "대한오토텍", "item_code": "40009429", "item_name": "CSS50V Bracket"},
            {"sort_order": 6, "vendor": "대한오토텍", "item_code": "40009430", "item_name": "CSS50V Bracket"},
            {"sort_order": 7, "vendor": "인동테크", "item_code": "24063994", "item_name": "77 Center Support"},
            {"sort_order": 8, "vendor": "패더럴모굴", "item_code": "24230737", "item_name": "GF6 23F AT/BS01"},
            {"sort_order": 9, "vendor": "한일정공", "item_code": "24263509", "item_name": "SLEEVE ASM(6T30)"},
            {"sort_order": 10, "vendor": "한일정공", "item_code": "24263528", "item_name": "SLEEVE ASM(6T40)"},
            {"sort_order": 11, "vendor": "대광금속", "item_code": "40009429-2", "item_name": "RIVET"},
            {"sort_order": 12, "vendor": "와이엠_창원", "item_code": "11548178", "item_name": "FG(DR) BOLT"},
            {"sort_order": 13, "vendor": "와이엠_울산", "item_code": "11609319", "item_name": "STUD BALL"},
            {"sort_order": 14, "vendor": "한울테크로", "item_code": "40009429-1", "item_name": "SHIELD"},
            {"sort_order": 15, "vendor": "태양금속", "item_code": "24042573", "item_name": "Plug Ø5.25"},
            {"sort_order": 16, "vendor": "태양금속", "item_code": "24042579", "item_name": "Orifice Ø1.37 - Ø5.25"},
            {"sort_order": 17, "vendor": "태양금속", "item_code": "24042568", "item_name": "Plug Ø6.25"},
            {"sort_order": 18, "vendor": "태양금속", "item_code": "24042580", "item_name": "Plug Ø10.75"},
            {"sort_order": 19, "vendor": "태양금속", "item_code": "24046902", "item_name": "Plug Ø10.63"},
            {"sort_order": 20, "vendor": "태양금속", "item_code": "11602943", "item_name": "Drain Plug Ø12*16.25"},
            {"sort_order": 21, "vendor": "태양금속", "item_code": "24297810", "item_name": "Orifice Ø1.4 - Ø12.32"},
            {"sort_order": 22, "vendor": "태양금속", "item_code": "24297808", "item_name": "Orifice Ø1.9 - Ø6"},
            {"sort_order": 23, "vendor": "태양금속", "item_code": "24045578", "item_name": "Orifice Ø1 - Ø6"},
            {"sort_order": 24, "vendor": "태양금속", "item_code": "24297807", "item_name": "Orifice Ø1.25 - Ø8.32"},
            {"sort_order": 25, "vendor": "태양금속", "item_code": "24042570", "item_name": "Orifice Plug Ø14.25 *9L"},
            {"sort_order": 26, "vendor": "태양금속", "item_code": "11603326", "item_name": "STUD DOUBLE END"},
            {"sort_order": 27, "vendor": "삼원기업", "item_code": "11588327", "item_name": "Retainer"},
            {"sort_order": 28, "vendor": "승은산업", "item_code": "24043398", "item_name": "PIN(10*30)"},
            {"sort_order": 29, "vendor": "승은산업", "item_code": "8644685", "item_name": "PIN(10*13.2)"},
            {"sort_order": 30, "vendor": "승은산업", "item_code": "24299616", "item_name": "Bypass Pin(5*56.8)"},
            {"sort_order": 31, "vendor": "진양오일씰", "item_code": "90528145", "item_name": "SEAL RING"},
            {"sort_order": 32, "vendor": "진양오일씰", "item_code": "55569307", "item_name": "SEAL RING"},
            {"sort_order": 33, "vendor": "진양오일씰", "item_code": "90502556", "item_name": "OIL-PLUG"},
            {"sort_order": 34, "vendor": "진양오일씰", "item_code": "55568037", "item_name": "OIL-PLUG"},
            {"sort_order": 35, "vendor": "진양오일씰", "item_code": "20207002", "item_name": "CABLE-BUMPER(J300)"},
            {"sort_order": 36, "vendor": "현광금속", "item_code": "ALDC12종", "item_name": "케이엠"},
            {"sort_order": 37, "vendor": "우신금속", "item_code": "ALDC B390", "item_name": "지에스테크"},
            {"sort_order": 38, "vendor": "창신금속", "item_code": "24262292", "item_name": "COVER-DRV SPKT (GF6)"},
            {"sort_order": 39, "vendor": "창신금속", "item_code": "24275452", "item_name": "CHAIN GUIDE(소)"},
            {"sort_order": 40, "vendor": "창신금속", "item_code": "24274024", "item_name": "CHAIN GUIDE(대)"},
            {"sort_order": 41, "vendor": "창신금속", "item_code": "25205335", "item_name": "D2UX BRACE-TRANSAXLE"},
            {"sort_order": 42, "vendor": "창신금속", "item_code": "42763644", "item_name": "9BQX BRKT-RAD LWR(RH)"},
            {"sort_order": 43, "vendor": "창신금속", "item_code": "42763643", "item_name": "9BQX BRKT-RAD LWR(LH)"},
            {"sort_order": 44, "vendor": "창신금속", "item_code": "24051414", "item_name": "77B"},
            {"sort_order": 45, "vendor": "케이엠", "item_code": "94582386", "item_name": "EXT.CASE (NO.2)"},
            {"sort_order": 46, "vendor": "케이엠", "item_code": "25203343", "item_name": "CASE COMP,EXTENSION NO1"},
            {"sort_order": 47, "vendor": "케이엠", "item_code": "96612616", "item_name": "COVER SET,CYL'D HEAD(D/L)"},
            {"sort_order": 48, "vendor": "케이엠", "item_code": "25187601", "item_name": "HOUSING OIL SEAL"},
            {"sort_order": 49, "vendor": "케이엠", "item_code": "25201116", "item_name": "D/B CASE"},
            {"sort_order": 50, "vendor": "케이엠", "item_code": "94581894", "item_name": "D/L TH/ST (신금형)"},
            {"sort_order": 51, "vendor": "케이엠", "item_code": "60003219", "item_name": "9BUX BRD BRKT(LH)"},
            {"sort_order": 52, "vendor": "케이엠", "item_code": "42562826", "item_name": "9BUX BRD BRKT(RH)"},
            {"sort_order": 53, "vendor": "케이엠", "item_code": "96666227", "item_name": "WATER INLET (M100)"},
        ],
    )


def downgrade() -> None:
    op.drop_table("po_sheet_lines")

