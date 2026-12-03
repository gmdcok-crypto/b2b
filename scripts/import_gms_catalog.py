r"""지엠에스이모빌리티 마감 엑셀(매입정리)에서 없는 품목·협력사·단가만 추가한다.

기존 품목코드는 건너뛴다(중복 삽입/갱신 없음).
매핑: 품명→품목명, P/NO→품목코드, 업체명→협력사, 단가→적용중 단가, No.→구분

사용 예:
  python scripts/import_gms_catalog.py "d:\gstec_project\2026년 10월_업체별 마감_지엠에스이모빌리티 (2).xlsx" --dry-run
"""

from __future__ import annotations

import argparse
import re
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

SHEET_NAME = "매입정리"
GROUP_NAME = "양산품"
CODE_PATTERN = re.compile(r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$")


def parse_records(sheets: dict[str, list[dict[int, str]]]) -> list[dict]:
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
        raise SystemExit("매입정리 헤더(No./품명/P/NO)를 찾지 못했습니다.")

    records: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for row in rows[header_idx + 1 :]:
        code = (row.get(3) or "").strip().upper()
        name = (row.get(2) or "").strip()
        vendor = norm_vendor(row.get(4, ""))
        if not code or not vendor:
            continue
        if name in ("합계", "합  계") or name.endswith("합계"):
            continue
        if not CODE_PATTERN.fullmatch(code) or len(code) > 20:
            continue
        key = (code, vendor.lower())
        if key in seen:
            continue
        seen.add(key)
        records.append(
            {
                "division": (row.get(1) or "").strip()[:40],
                "name": (name or code)[:100],
                "code": code[:20],
                "vendor": vendor,
                "vendor_key": vendor.lower(),
                "price": clean_price(row.get(7, "")),
                "unit": "EA",
                "group": GROUP_NAME,
            }
        )
    return records


def import_gms(path: Path, db_url: str, *, effective_from: date, dry_run: bool) -> dict[str, int]:
    records = parse_records(read_workbook(path))
    stats = {
        "rows": len(records),
        "unique_codes": len({rec["code"] for rec in records}),
        "vendors_created": 0,
        "vendors_reused": 0,
        "items_created": 0,
        "items_skipped": 0,
        "prices_created": 0,
        "prices_skipped": 0,
    }

    engine = create_engine(to_sqlalchemy_url(db_url), pool_pre_ping=True)
    with Session(engine) as db:
        existing_codes = {row.code.upper() for row in db.scalars(select(Item))}
        new_records = [rec for rec in records if rec["code"] not in existing_codes]
        stats["items_skipped"] = len({rec["code"] for rec in records}) - len({rec["code"] for rec in new_records})

        if dry_run:
            vendor_names = {rec["vendor_key"] for rec in new_records}
            suppliers = {norm_vendor(row.name).lower() for row in db.scalars(select(Supplier))}
            stats["vendors_created"] = sum(1 for key in vendor_names if key not in suppliers)
            stats["vendors_reused"] = sum(1 for key in vendor_names if key in suppliers)
            stats["items_created"] = len({rec["code"] for rec in new_records})
            stats["prices_created"] = sum(1 for rec in new_records if rec["price"])
            stats["prices_skipped"] = sum(1 for rec in new_records if not rec["price"])
            return stats

        groups = {row.name for row in db.scalars(select(ItemGroup))}
        if GROUP_NAME not in groups:
            max_order = max((row.sort_order for row in db.scalars(select(ItemGroup))), default=0)
            db.add(ItemGroup(name=GROUP_NAME, sort_order=max_order + 1))
            db.flush()

        suppliers = list(db.scalars(select(Supplier)))
        supplier_by_key = {norm_vendor(row.name).lower(): row for row in suppliers}
        supplier_codes = {row.code for row in suppliers}
        needed_vendors = sorted({rec["vendor"] for rec in new_records}, key=str.lower)
        new_suppliers: list[dict] = []
        for name in needed_vendors:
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

        # 품목코드당 1건만 생성(첫 행 기준). 기존 코드는 절대 갱신하지 않음.
        items_by_code = {row.code.upper(): row for row in db.scalars(select(Item))}
        new_items: list[dict] = []
        created_codes: set[str] = set()
        for rec in new_records:
            if rec["code"] in created_codes or rec["code"] in items_by_code:
                continue
            created_codes.add(rec["code"])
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
        if new_items:
            db.execute(insert(Item), new_items)
            db.flush()
            items_by_code = {row.code.upper(): row for row in db.scalars(select(Item))}

        existing_prices = list(db.scalars(select(Price)))
        price_by_pair = {(row.item_id, row.supplier_id): row for row in existing_prices}
        price_docs = {row.doc_no for row in existing_prices}
        new_prices: list[dict] = []
        new_price_docs: dict[str, int] = {}
        for rec in new_records:
            if rec["code"] not in created_codes:
                continue
            item = items_by_code.get(rec["code"])
            supplier = supplier_by_key.get(rec["vendor_key"])
            if item is None or supplier is None:
                continue
            if not rec["price"]:
                stats["prices_skipped"] += 1
                continue
            pair = (item.id, supplier.id)
            if pair in price_by_pair:
                stats["prices_skipped"] += 1
                continue
            doc_no = next_seq_code(price_docs, "PR-")
            new_prices.append(
                {
                    "doc_no": doc_no,
                    "item_id": item.id,
                    "supplier_id": supplier.id,
                    "amount": rec["price"],
                    "valid_from": effective_from,
                    "status": "적용중",
                    "note": "GMS 매입정리 일괄등록",
                }
            )
            new_price_docs[doc_no] = rec["price"]
            price_by_pair[pair] = True  # type: ignore[assignment]
            stats["prices_created"] += 1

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
                        "note": "GMS 매입정리",
                    }
                    for prow in inserted
                ],
            )
        db.commit()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="GMS 매입정리 품목·협력사·단가 추가(없는 코드만)")
    parser.add_argument("excel", type=Path)
    parser.add_argument("--db-url", default="")
    parser.add_argument("--effective-from", default="", help="YYYY-MM-DD (기본: 오늘 KST)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    db_url = args.db_url or get_settings().resolved_database_url()
    if not db_url:
        raise SystemExit("DATABASE_URL이 없습니다.")
    effective = date.fromisoformat(args.effective_from) if args.effective_from else today_kst()
    stats = import_gms(args.excel, db_url, effective_from=effective, dry_run=args.dry_run)
    print("완료:" if not args.dry_run else "사전 확인(--dry-run):", stats)


if __name__ == "__main__":
    main()
