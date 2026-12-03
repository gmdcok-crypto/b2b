r"""GF6판매 시트 상단 제품명·제품코드 행을 제품 마스터로 등록한다.

제품명 행 바로 아래 행이 제품코드다. 예: OIL PAN → 96518396
기본 소속 회사는 (주)지에스테크(GST).

사용 예:
  python scripts/import_gf6_products.py "d:\gstec_project\2026년 10월_업체별 마감_지에스테크.xlsx" --dry-run
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from sqlalchemy import create_engine, insert, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import get_settings  # noqa: E402
from app.db.url import to_sqlalchemy_url  # noqa: E402
from app.models.product import Company, Product  # noqa: E402
from scripts.import_excel_catalog import read_workbook  # noqa: E402

SHEET_NAME = "GF6판매"
DEFAULT_COMPANY_CODE = "GST"
CODE_PATTERN = re.compile(r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$")


def parse_products(sheets: dict[str, list[dict[int, str]]]) -> list[dict]:
    rows = sheets.get(SHEET_NAME) or []
    if len(rows) < 5:
        raise SystemExit("GF6판매 시트 행이 부족합니다.")
    # 헤더(No./품명) 직전 두 행이 제품명·제품코드
    header_idx = None
    for index, row in enumerate(rows):
        if (row.get(1) or "").strip() == "No." and "P/NO" in (row.get(3) or ""):
            header_idx = index
            break
    if header_idx is None or header_idx < 2:
        raise SystemExit("GF6판매 제품명/코드 행을 찾지 못했습니다.")
    names = rows[header_idx - 2]
    codes = rows[header_idx - 1]
    products: list[dict] = []
    seen: set[str] = set()
    for col in sorted(set(names) | set(codes)):
        name = (names.get(col) or "").strip()
        code = (codes.get(col) or "").strip().upper()
        if not code or "합" in code:
            continue
        if not CODE_PATTERN.fullmatch(code) or len(code) > 20:
            continue
        if code in seen:
            continue
        seen.add(code)
        products.append({"code": code, "name": (name or code)[:100], "unit": "EA"})
    return products


def import_products(path: Path, db_url: str, *, company_code: str, dry_run: bool) -> dict[str, int]:
    records = parse_products(read_workbook(path))
    stats = {"products_created": 0, "products_updated": 0, "rows": len(records)}
    if dry_run:
        stats["products_created"] = len(records)
        return stats

    engine = create_engine(to_sqlalchemy_url(db_url), pool_pre_ping=True)
    with Session(engine) as db:
        for code, name in (("GST", "(주)지에스테크"), ("GMS", "(주)지엠에서모빌리티")):
            if db.scalar(select(Company).where(Company.code == code)) is None:
                db.add(Company(code=code, name=name, use_status="사용"))
        db.flush()
        company = db.scalar(select(Company).where(Company.code == company_code.upper()))
        if company is None:
            raise SystemExit("회사 코드가 없습니다: " + company_code)

        existing = {row.code.upper(): row for row in db.scalars(select(Product))}
        new_rows: list[dict] = []
        for rec in records:
            row = existing.get(rec["code"])
            if row is None:
                new_rows.append(
                    {
                        "code": rec["code"],
                        "name": rec["name"],
                        "company_id": company.id,
                        "unit": rec["unit"],
                        "note": "GF6판매 제품",
                        "use_status": "사용",
                    }
                )
                stats["products_created"] += 1
            else:
                row.name = rec["name"]
                row.company_id = company.id
                row.unit = rec["unit"]
                stats["products_updated"] += 1
        if new_rows:
            db.execute(insert(Product), new_rows)
        db.commit()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="GF6판매 제품 일괄 등록")
    parser.add_argument("excel", type=Path)
    parser.add_argument("--db-url", default="")
    parser.add_argument("--company", default=DEFAULT_COMPANY_CODE, help="소속 회사 코드 (기본 GST)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    db_url = args.db_url or get_settings().resolved_database_url()
    if not args.dry_run and not db_url:
        raise SystemExit("DATABASE_URL이 없습니다.")
    stats = import_products(args.excel, db_url, company_code=args.company, dry_run=args.dry_run)
    print("완료:" if not args.dry_run else "사전 확인(--dry-run):", stats)


if __name__ == "__main__":
    main()
