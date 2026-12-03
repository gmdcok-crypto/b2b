r"""해외출하 스케줄 시트에서 제품코드↔프로젝트명을 읽어 products.project에 반영한다.

시트(차주1116) 기준:
  - 프로젝트명 행: 상단 제품군 헤더(병합 열은 앞으로 채움)
  - 품번 행: 'PN ' 뒤 번호를 제품코드로 사용
  - '합계' 열은 건너뜀

사용 예:
  python scripts/import_product_projects.py "d:\gstec_project\해외출하 스케줄_차주_261130.xlsx" --dry-run
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import get_settings  # noqa: E402
from app.db.url import to_sqlalchemy_url  # noqa: E402
from app.models.product import Product  # noqa: E402
from scripts.import_excel_catalog import read_workbook  # noqa: E402

DEFAULT_SHEET = "차주1116"
PN_PATTERN = re.compile(r"PN\s*[:：]?\s*([A-Za-z0-9][A-Za-z0-9-]*)", re.IGNORECASE)
CODE_PATTERN = re.compile(r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$")


def parse_project_map(sheets: dict[str, list[dict[int, str]]], sheet_name: str) -> dict[str, str]:
    rows = sheets.get(sheet_name) or []
    if len(rows) < 3:
        raise SystemExit(f"{sheet_name} 시트 행이 부족합니다.")

    # 0:제목, 1:프로젝트명, 2:PN 품번 (엑셀 2·3행). 사용자 표현의 4·5행과 다를 수 있으나 데이터는 이 구조.
    project_row = None
    pn_row = None
    for index, row in enumerate(rows[:8]):
        values = [(row.get(col) or "").strip() for col in sorted(row)]
        joined = " ".join(values)
        if project_row is None and any(
            key in joined for key in ("BEV", "GF6", "CSS", "OIL PAN", "BRKT", "BRACE")
        ):
            # PN 행이 아닌 프로젝트 헤더
            if not any((row.get(col) or "").strip().upper().startswith("PN") for col in row):
                project_row = row
                continue
        if project_row is not None and pn_row is None:
            if any("PN" in (row.get(col) or "").upper() for col in row):
                pn_row = row
                break
    if project_row is None or pn_row is None:
        # 고정 위치 fallback
        project_row = rows[1]
        pn_row = rows[2]

    last_project_col = max((col for col, val in project_row.items() if str(val).strip()), default=0)
    mapping: dict[str, str] = {}
    current = ""
    max_col = max(set(project_row) | set(pn_row) | {1})
    for col in range(1, max_col + 1):
        name = (project_row.get(col) or "").strip()
        if name:
            current = name[:100]
        cell = (pn_row.get(col) or "").strip()
        if not cell or not current:
            continue
        if "합계" in cell or col > last_project_col:
            continue
        for raw in PN_PATTERN.findall(cell):
            code = raw.strip().upper()
            if not CODE_PATTERN.fullmatch(code) or len(code) > 20:
                continue
            # 동일 코드가 여러 열에 있으면 첫 프로젝트 유지
            mapping.setdefault(code, current)
    return mapping


def import_projects(path: Path, db_url: str, *, sheet_name: str, dry_run: bool) -> dict[str, int]:
    mapping = parse_project_map(read_workbook(path), sheet_name)
    stats = {
        "mapped_codes": len(mapping),
        "updated": 0,
        "unchanged": 0,
        "missing_products": 0,
    }
    if dry_run and not db_url:
        stats["updated"] = len(mapping)
        return stats

    engine = create_engine(to_sqlalchemy_url(db_url), pool_pre_ping=True)
    with Session(engine) as db:
        products = {row.code.upper(): row for row in db.scalars(select(Product))}
        for code, project in sorted(mapping.items()):
            row = products.get(code)
            if row is None:
                stats["missing_products"] += 1
                continue
            if (row.project or "") == project:
                stats["unchanged"] += 1
                continue
            if not dry_run:
                row.project = project
            stats["updated"] += 1
        if not dry_run:
            db.commit()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="해외출하 스케줄 → 제품 프로젝트 반영")
    parser.add_argument("excel", type=Path)
    parser.add_argument("--db-url", default="")
    parser.add_argument("--sheet", default=DEFAULT_SHEET)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    db_url = args.db_url or get_settings().resolved_database_url()
    if not db_url:
        raise SystemExit("DATABASE_URL이 없습니다.")
    stats = import_projects(args.excel, db_url, sheet_name=args.sheet, dry_run=args.dry_run)
    print("완료:" if not args.dry_run else "사전 확인(--dry-run):", stats)


if __name__ == "__main__":
    main()
