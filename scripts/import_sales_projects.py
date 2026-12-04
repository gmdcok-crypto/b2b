r"""해외출하 스케줄 시트의 프로젝트명 헤더를 sales_projects에 등록한다.

엑셀(차주1116) 상단 프로젝트명 행(BEV-T, BEV3 등)의 고유값을 사용한다.
이미 있는 프로젝트명은 건너뛴다.

사용 예:
  python scripts/import_sales_projects.py "d:\gstec_project\해외출하 스케줄_차주_261130.xlsx" --dry-run
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import get_settings  # noqa: E402
from app.db.url import to_sqlalchemy_url  # noqa: E402
from app.models.product import Company, Product  # noqa: E402
from app.models.sales import SalesProject  # noqa: E402
from app.routers.products import ensure_companies  # noqa: E402
from app.routers.sales import next_project_code  # noqa: E402
from scripts.import_excel_catalog import read_workbook  # noqa: E402

DEFAULT_SHEET = "차주1116"


def parse_project_names(sheets: dict[str, list[dict[int, str]]], sheet_name: str) -> list[str]:
    rows = sheets.get(sheet_name) or []
    if len(rows) < 3:
        raise SystemExit(f"{sheet_name} 시트 행이 부족합니다.")

    # 프로젝트명 행: PN 행 바로 위. (사용자 표현의 4행과 다를 수 있으나 실제 헤더는 이 행)
    project_row = None
    for index, row in enumerate(rows[:8]):
        values = " ".join((row.get(col) or "").strip() for col in sorted(row))
        has_pn = any((row.get(col) or "").strip().upper().startswith("PN") for col in row)
        if has_pn:
            if index > 0:
                project_row = rows[index - 1]
            break
        if any(key in values for key in ("BEV", "GF6", "CSS", "OIL PAN", "BRKT", "BRACE")) and not has_pn:
            project_row = row
    if project_row is None:
        project_row = rows[1]

    names: list[str] = []
    seen: set[str] = set()
    for col in sorted(project_row):
        name = (project_row.get(col) or "").strip()
        if not name or name in ("품번", "고객사", "Week(주차)"):
            continue
        if "합계" in name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        names.append(name[:100])
    return names


def import_projects(path: Path, db_url: str, *, sheet_name: str, dry_run: bool) -> dict[str, int]:
    names = parse_project_names(read_workbook(path), sheet_name)
    stats = {"excel_names": len(names), "created": 0, "skipped": 0, "from_products": 0}

    engine = create_engine(to_sqlalchemy_url(db_url), pool_pre_ping=True)
    with Session(engine) as db:
        ensure_companies(db)
        gms = db.scalar(select(Company).where(Company.code == "GMS"))
        existing = {row.name.lower(): row for row in db.scalars(select(SalesProject))}

        # 제품.project 값도 누락 없이 반영
        product_names = sorted(
            {
                (row.project or "").strip()
                for row in db.scalars(select(Product))
                if (row.project or "").strip()
            },
            key=str.lower,
        )
        for name in product_names:
            if name.lower() not in {n.lower() for n in names}:
                names.append(name)
                stats["from_products"] += 1

        if dry_run:
            for name in names:
                if name.lower() in existing:
                    stats["skipped"] += 1
                else:
                    stats["created"] += 1
            return stats

        for name in names:
            if name.lower() in existing:
                stats["skipped"] += 1
                continue
            code = next_project_code(db)
            row = SalesProject(
                code=code,
                name=name,
                company_id=gms.id if gms else None,
                note="해외출하 스케줄",
                use_status="사용",
            )
            db.add(row)
            db.flush()
            existing[name.lower()] = row
            stats["created"] += 1
        db.commit()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="해외출하 스케줄 프로젝트명 → sales_projects")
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
