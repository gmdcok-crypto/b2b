r"""GF6판매 시트에서 양산품 협력사·품목·계약단가를 DB에 등록한다.

매핑:
  품명 → 품목명
  P/NO → 품목코드
  업체명 → 협력사명 (기존 이름 있으면 재사용, 신규는 P-0001 형식)
  단가 → 적용중 계약단가
  No. → 품목 구분(division)

사용 예:
  python scripts/import_gf6_sales.py "d:\gstec_project\2026년 10월_업체별 마감_지에스테크.xlsx" --dry-run
  python scripts/import_gf6_sales.py "..." --db-url "mysql+pymysql://..."
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from sqlalchemy import create_engine, insert, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import get_settings  # noqa: E402
from app.core.time import today_kst  # noqa: E402
from app.db.url import to_sqlalchemy_url  # noqa: E402
from app.models.catalog import Item, ItemGroup, Price, PriceHistory  # noqa: E402
from app.models.supplier import Supplier  # noqa: E402
from scripts.import_excel_catalog import clean_price, next_seq_code, norm_vendor, read_workbook  # noqa: E402

SHEET_NAME = "GF6판매"
GROUP_NAME = "양산품"


def parse_gf6_rows(sheets: dict[str, list[dict[int, str]]]) -> list[dict]:
    rows = sheets.get(SHEET_NAME) or []
    header_idx = None
    for index, row in enumerate(rows):
        if (row.get(1) or "").strip() == "No." and "P/NO" in (row.get(3) or ""):
            header_idx = index
            break
        if (row.get(3) or "").strip() == "P/NO" and "품" in (row.get(2) or ""):
            header_idx = index
            break
    if header_idx is None:
        raise SystemExit("GF6판매 시트에서 헤더(No./품명/P/NO)를 찾지 못했습니다.")

    records: list[dict] = []
    seen_codes: set[str] = set()
    for row in rows[header_idx + 1 :]:
        part_no = (row.get(3) or "").strip().upper()
        name = (row.get(2) or "").strip()
        if not part_no:
            continue
        if name in ("합계", "합  계") or name.endswith("합계"):
            continue
        vendor = norm_vendor(row.get(4, ""))
        if not vendor:
            continue
        if part_no in seen_codes:
            continue
        seen_codes.add(part_no)
        records.append(
            {
                "division": (row.get(1) or "").strip()[:40],
                "name": name[:100] or part_no,
                "code": part_no[:20],
                "vendor": vendor,
                "vendor_key": vendor.lower(),
                "price": clean_price(row.get(7, "")),
                "unit": "EA",
                "group": GROUP_NAME,
            }
        )
    return records


def import_gf6(path: Path, db_url: str, *, effective_from: date, dry_run: bool) -> dict[str, int]:
    records = parse_gf6_rows(read_workbook(path))
    vendor_names = sorted({rec["vendor"] for rec in records}, key=lambda name: name.lower())
    stats = {
        "vendors_created": 0,
        "vendors_reused": 0,
        "items_created": 0,
        "items_updated": 0,
        "prices_created": 0,
        "prices_updated": 0,
        "prices_skipped": 0,
        "rows": len(records),
        "vendors": len(vendor_names),
    }
    if dry_run:
        stats["vendors_created"] = len(vendor_names)
        stats["items_created"] = len(records)
        stats["prices_created"] = sum(1 for rec in records if rec["price"])
        stats["prices_skipped"] = sum(1 for rec in records if not rec["price"])
        return stats

    engine = create_engine(to_sqlalchemy_url(db_url), pool_pre_ping=True)
    with Session(engine) as db:
        groups = {row.name: row for row in db.scalars(select(ItemGroup))}
        if GROUP_NAME not in groups:
            max_order = max((row.sort_order for row in groups.values()), default=0)
            db.add(ItemGroup(name=GROUP_NAME, sort_order=max_order + 1))
            db.flush()

        suppliers = list(db.scalars(select(Supplier)))
        supplier_by_key = {norm_vendor(row.name).lower(): row for row in suppliers}
        supplier_codes = {row.code for row in suppliers}
        new_suppliers: list[dict] = []
        for name in vendor_names:
            key = name.lower()
            if key in supplier_by_key:
                stats["vendors_reused"] += 1
                continue
            code = next_seq_code(supplier_codes, "P-")
            new_suppliers.append(
                {
                    "code": code,
                    "name": name[:100],
                    "biz_no": None,
                    "contact": "",
                    "phone": "",
                    "use_status": "사용",
                }
            )
            stats["vendors_created"] += 1
        if new_suppliers:
            db.execute(insert(Supplier), new_suppliers)
            db.flush()
            supplier_by_key = {norm_vendor(row.name).lower(): row for row in db.scalars(select(Supplier))}

        items_by_code = {row.code.upper(): row for row in db.scalars(select(Item))}
        new_items: list[dict] = []
        for rec in records:
            row = items_by_code.get(rec["code"])
            if row is None:
                new_items.append(
                    {
                        "code": rec["code"],
                        "name": rec["name"],
                        "spec": "",
                        "unit": rec["unit"],
                        "group_name": GROUP_NAME,
                        "department": "",
                        "division": rec["division"],
                        "use_status": "사용",
                    }
                )
                stats["items_created"] += 1
            else:
                row.name = rec["name"] or row.name
                row.group_name = GROUP_NAME
                row.division = rec["division"]
                row.unit = rec["unit"] or row.unit
                stats["items_updated"] += 1
        if new_items:
            db.execute(insert(Item), new_items)
            db.flush()
            items_by_code = {row.code.upper(): row for row in db.scalars(select(Item))}

        existing_prices = list(db.scalars(select(Price)))
        price_by_pair = {(row.item_id, row.supplier_id): row for row in existing_prices}
        price_docs = {row.doc_no for row in existing_prices}
        new_prices: list[dict] = []
        new_price_docs: dict[str, int] = {}
        for rec in records:
            if not rec["price"]:
                stats["prices_skipped"] += 1
                continue
            item = items_by_code[rec["code"]]
            supplier = supplier_by_key[rec["vendor_key"]]
            pair = (item.id, supplier.id)
            prow = price_by_pair.get(pair)
            if prow is None:
                doc_no = next_seq_code(price_docs, "PR-")
                new_prices.append(
                    {
                        "doc_no": doc_no,
                        "item_id": item.id,
                        "supplier_id": supplier.id,
                        "amount": rec["price"],
                        "valid_from": effective_from,
                        "status": "적용중",
                        "note": "GF6판매 양산품 일괄등록",
                    }
                )
                new_price_docs[doc_no] = rec["price"]
                price_by_pair[pair] = True  # type: ignore[assignment]
                stats["prices_created"] += 1
            elif prow is not True:
                prow.amount = rec["price"]
                prow.valid_from = effective_from
                prow.status = "적용중"
                prow.note = "GF6판매 양산품 일괄등록"
                stats["prices_updated"] += 1

        if new_prices:
            db.execute(insert(Price), new_prices)
            db.flush()
            inserted = list(db.scalars(select(Price).where(Price.doc_no.in_(list(new_price_docs.keys())))))
            db.execute(
                insert(PriceHistory),
                [
                    {
                        "price_id": prow.id,
                        "entry_date": effective_from,
                        "entry_type": "등록",
                        "before_amount": None,
                        "after_amount": new_price_docs[prow.doc_no],
                        "actor": "일괄등록",
                        "note": "GF6판매 양산품",
                    }
                    for prow in inserted
                ],
            )
        db.commit()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="GF6판매 양산품 일괄 등록")
    parser.add_argument("excel", type=Path, help="엑셀(.xlsx) 파일 경로")
    parser.add_argument("--db-url", default="", help="DATABASE_URL")
    parser.add_argument("--effective-from", default="", help="단가 적용일 YYYY-MM-DD (기본: 오늘 KST)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    db_url = args.db_url or get_settings().resolved_database_url()
    if not args.dry_run and not db_url:
        raise SystemExit("DATABASE_URL이 없습니다. --db-url을 지정하세요.")
    effective = date.fromisoformat(args.effective_from) if args.effective_from else today_kst()
    stats = import_gf6(args.excel, db_url, effective_from=effective, dry_run=args.dry_run)
    print("완료:" if not args.dry_run else "사전 확인(--dry-run):", stats)


if __name__ == "__main__":
    main()
