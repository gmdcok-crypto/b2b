r"""판매 시트의 제품열·소요량으로 BOM을 등록한다.

제품명 행 아래 제품코드 열, 그 왼쪽 '소요' 열의 값이 자재(P/NO) 소요량이다.
기본 시트 GF6판매. GMS는 --sheet BEV3판매.

사용 예:
  python scripts/import_gf6_bom.py "d:\gstec_project\...지에스테크.xlsx" --dry-run
  python scripts/import_gf6_bom.py "...지엠에스....xlsx" --sheet BEV3판매
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from sqlalchemy import create_engine, delete, insert, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import get_settings  # noqa: E402
from app.db.url import to_sqlalchemy_url  # noqa: E402
from app.models.catalog import Item  # noqa: E402
from app.models.product import Bom, BomLine, Product  # noqa: E402
from scripts.import_excel_catalog import read_workbook  # noqa: E402

DEFAULT_SHEET = "GF6판매"
CODE_PATTERN = re.compile(r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$")


def parse_qty(raw: object) -> float:
    text = str(raw or "").replace(",", "").strip()
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def parse_sheet_boms(sheets: dict[str, list[dict[int, str]]], sheet_name: str) -> list[dict]:
    rows = sheets.get(sheet_name) or []
    header_idx = None
    for index, row in enumerate(rows):
        if (row.get(1) or "").strip() == "No." and "P/NO" in (row.get(3) or ""):
            header_idx = index
            break
    if header_idx is None or header_idx < 2:
        raise SystemExit(f"{sheet_name} 제품/헤더 행을 찾지 못했습니다.")
    names = rows[header_idx - 2]
    codes = rows[header_idx - 1]
    label_row = rows[header_idx + 1] if header_idx + 1 < len(rows) else {}

    products: list[tuple[int, str, str, int]] = []
    for col in sorted(set(codes) | set(names)):
        code = (codes.get(col) or "").strip().upper()
        name = (names.get(col) or "").strip()
        if not code or "합" in code or not CODE_PATTERN.fullmatch(code):
            continue
        soyo_col = None
        for delta in (2, 1, 3, 4):
            candidate = col - delta
            if (label_row.get(candidate) or "").strip() == "소요":
                soyo_col = candidate
                break
        if soyo_col is None:
            continue
        products.append((col, code, name or code, soyo_col))

    boms: list[dict] = []
    for _col, product_code, product_name, soyo_col in products:
        lines: list[dict] = []
        seen: set[str] = set()
        for row in rows[header_idx + 2 :]:
            part = (row.get(3) or "").strip().upper()
            if not part or not CODE_PATTERN.fullmatch(part[:20]):
                continue
            qty = parse_qty(row.get(soyo_col))
            if qty <= 0:
                continue
            if part in seen:
                continue
            seen.add(part)
            lines.append(
                {
                    "code": part[:20],
                    "name": (row.get(2) or "").strip()[:100],
                    "qty_per": qty,
                }
            )
        boms.append({"product": product_code, "productName": product_name, "lines": lines})
    return boms


def import_boms(
    path: Path,
    db_url: str,
    *,
    sheet_name: str,
    note: str,
    dry_run: bool,
) -> dict[str, int]:
    records = parse_sheet_boms(read_workbook(path), sheet_name)
    stats = {
        "products": len(records),
        "boms_created": 0,
        "boms_updated": 0,
        "lines": 0,
        "skipped_products": 0,
        "missing_items": 0,
    }
    if dry_run:
        stats["lines"] = sum(len(rec["lines"]) for rec in records)
        stats["boms_created"] = sum(1 for rec in records if rec["lines"])
        return stats

    engine = create_engine(to_sqlalchemy_url(db_url), pool_pre_ping=True)
    with Session(engine) as db:
        products = {row.code.upper(): row for row in db.scalars(select(Product))}
        items = {row.code.upper(): row for row in db.scalars(select(Item))}
        existing_boms = {row.product_id: row for row in db.scalars(select(Bom))}

        for rec in records:
            product = products.get(rec["product"])
            if product is None:
                stats["skipped_products"] += 1
                continue
            if not rec["lines"]:
                continue
            bom = existing_boms.get(product.id)
            if bom is None:
                bom = Bom(product_id=product.id, note=note)
                db.add(bom)
                db.flush()
                existing_boms[product.id] = bom
                stats["boms_created"] += 1
            else:
                db.execute(delete(BomLine).where(BomLine.bom_id == bom.id))
                bom.note = note
                stats["boms_updated"] += 1
            new_lines: list[dict] = []
            number = 1
            for line in rec["lines"]:
                item = items.get(line["code"])
                if item is None:
                    stats["missing_items"] += 1
                    continue
                new_lines.append(
                    {
                        "bom_id": bom.id,
                        "line_no": number,
                        "component_item_id": item.id,
                        "qty_per": float(line["qty_per"]),
                        "note": "",
                    }
                )
                number += 1
                stats["lines"] += 1
            if new_lines:
                db.execute(insert(BomLine), new_lines)
        db.commit()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="판매 시트 BOM 일괄 등록")
    parser.add_argument("excel", type=Path)
    parser.add_argument("--db-url", default="")
    parser.add_argument("--sheet", default=DEFAULT_SHEET, help="시트명 (기본 GF6판매)")
    parser.add_argument("--note", default="", help="BOM note (기본: 시트명 소요)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    db_url = args.db_url or get_settings().resolved_database_url()
    if not args.dry_run and not db_url:
        raise SystemExit("DATABASE_URL이 없습니다.")
    note = args.note or f"{args.sheet} 소요"
    stats = import_boms(
        args.excel,
        db_url,
        sheet_name=args.sheet,
        note=note,
        dry_run=args.dry_run,
    )
    print("완료:" if not args.dry_run else "사전 확인(--dry-run):", stats)


if __name__ == "__main__":
    main()
