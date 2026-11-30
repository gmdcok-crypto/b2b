r"""엑셀 파일에서 협력사, 품목(치공구 부서 포함), 적용중 계약단가를 DB에 일괄 등록한다.

사용 예:
  python scripts/import_excel_catalog.py "d:\gstec_project\지에스테크_일반구매품 및 치공구 단가_261127_블루컴.xlsx" --dry-run
  python scripts/import_excel_catalog.py "d:\gstec_project\지에스테크_일반구매품 및 치공구 단가_261127_블루컴.xlsx" --db-url "mysql+pymysql://..."
"""

from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from pathlib import Path

from sqlalchemy import create_engine, insert, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import get_settings  # noqa: E402
from app.db.url import to_sqlalchemy_url  # noqa: E402
from app.models.catalog import Item, ItemGroup, Price, PriceHistory  # noqa: E402
from app.models.supplier import Supplier  # noqa: E402

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


def col_idx(ref: str) -> int:
    letters = "".join(ch for ch in ref if ch.isalpha())
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - ord("A") + 1)
    return n


def norm_vendor(name: str) -> str:
    text = (name or "").replace("（", "(").replace("）", ")").replace("㈜", "(주)")
    return re.sub(r"\s+", " ", text).strip()


def clean_price(raw: str) -> int | None:
    text = (raw or "").replace(",", "").strip()
    if not text:
        return None
    try:
        value = int(round(float(text)))
    except ValueError:
        return None
    return value if value > 0 else None


def read_workbook(path: Path) -> dict[str, list[dict[int, str]]]:
    sheets: dict[str, list[dict[int, str]]] = {}
    with zipfile.ZipFile(path) as zf:
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_map = {r.attrib["Id"]: r.attrib["Target"] for r in rels}
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss.findall("m:si", NS):
                shared.append(
                    "".join(t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"))
                )
        for sheet in wb.findall("m:sheets/m:sheet", NS):
            name = sheet.attrib["name"]
            rid = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            target = "xl/" + rel_map[rid].lstrip("/")
            ws = ET.fromstring(zf.read(target))
            rows: list[dict[int, str]] = []
            for row in ws.findall(".//m:sheetData/m:row", NS):
                data: dict[int, str] = {}
                for cell in row.findall("m:c", NS):
                    ctype = cell.attrib.get("t")
                    v = cell.find("m:v", NS)
                    if v is None:
                        is_el = cell.find("m:is", NS)
                        val = (
                            "".join(
                                x.text or ""
                                for x in is_el.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")
                            )
                            if is_el is not None
                            else ""
                        )
                    elif ctype == "s":
                        val = shared[int(v.text)]
                    else:
                        val = v.text or ""
                    data[col_idx(cell.attrib["r"])] = str(val).strip()
                if any(data.values()):
                    rows.append(data)
            sheets[name] = rows
    return sheets


def next_seq_code(existing: set[str], prefix: str) -> str:
    max_num = 0
    for code in existing:
        if code.startswith(prefix) and code[len(prefix) :].isdigit():
            max_num = max(max_num, int(code[len(prefix) :]))
    while True:
        max_num += 1
        candidate = f"{prefix}{max_num:04d}"
        if candidate not in existing:
            existing.add(candidate)
            return candidate


def import_excel(path: Path, db_url: str, *, effective_from: date, dry_run: bool) -> dict[str, int]:
    sheets = read_workbook(path)
    gen_rows = [r for r in sheets.get("일반구매품", []) if r.get(1) and r.get(1) != "품목코드"]
    jig_rows = [r for r in sheets.get("치공구", []) if r.get(1) and r.get(1) != "품목코드"]
    vendor_rows = [r for r in sheets.get("거래처", []) if r.get(2) and r.get(2) != "상호명"]
    unit_rows = [r for r in sheets.get("업체별 단가", []) if r.get(4) and r.get(4) != "품명"]

    # 단위 매핑: (업체명, 품명, 규격) -> 단위
    unit_map: dict[tuple[str, str, str], str] = {}
    for r in unit_rows:
        u = (r.get(6) or "").strip().upper()[:10]
        if not u:
            continue
        key = (norm_vendor(r.get(3, "")), r.get(4, "").strip(), r.get(5, "").strip())
        unit_map.setdefault(key, u)

    # 거래처 상세 매핑 (대소문자 무시 키)
    vendor_meta: dict[str, dict[str, str]] = {}
    vendor_canonical: dict[str, str] = {}
    for r in vendor_rows:
        vname = norm_vendor(r.get(2, ""))
        if not vname:
            continue
        key = vname.lower()
        vendor_canonical[key] = vname
        vendor_meta[key] = {
            "biz_no": r.get(3, "").strip()[:20],
            "contact": r.get(4, "").strip()[:50],
            "phone": r.get(5, "").strip()[:30],
        }

    # 통합 품목 + 단가 레코드 구성
    records: list[dict] = []
    for r in gen_rows:
        vname = norm_vendor(r.get(4, ""))
        vkey = vname.lower()
        if vkey:
            vendor_canonical.setdefault(vkey, vname)
        name = r.get(2, "").strip()[:100]
        spec = r.get(3, "").strip()[:120]
        unit = unit_map.get((vname, name, spec), "EA")
        records.append(
            {
                "code": r.get(1, "").strip().upper()[:20],
                "name": name,
                "spec": spec,
                "unit": unit,
                "group": "일반구매",
                "department": "",
                "vendor_key": vkey,
                "price": clean_price(r.get(5, "")),
            }
        )
    for r in jig_rows:
        vname = norm_vendor(r.get(5, ""))
        vkey = vname.lower()
        if vkey:
            vendor_canonical.setdefault(vkey, vname)
        name = r.get(3, "").strip()[:100]
        spec = r.get(4, "").strip()[:120]
        records.append(
            {
                "code": r.get(1, "").strip().upper()[:20],
                "name": name,
                "spec": spec,
                "unit": "EA",
                "group": "치공구",
                "department": r.get(7, "").strip()[:40],
                "vendor_key": vkey,
                "price": clean_price(r.get(6, "")),
            }
        )

    all_vendor_keys = sorted(vendor_canonical.keys())

    stats = {
        "vendors_created": 0,
        "vendors_updated": 0,
        "items_created": 0,
        "items_updated": 0,
        "prices_created": 0,
        "prices_updated": 0,
    }

    if dry_run:
        stats["vendors_created"] = len(all_vendor_keys)
        stats["items_created"] = len({rec["code"] for rec in records})
        stats["prices_created"] = sum(1 for rec in records if rec["vendor_key"] and rec["price"])
        return stats

    engine = create_engine(to_sqlalchemy_url(db_url), pool_pre_ping=True)
    with Session(engine) as db:
        # 1. 품목 분류 보장
        existing_groups = {g.name for g in db.scalars(select(ItemGroup))}
        for idx, gname in enumerate(("일반구매", "치공구"), start=1):
            if gname not in existing_groups:
                db.add(ItemGroup(name=gname, sort_order=idx))
        db.flush()

        # 2. 협력사 등록/보강 (다건 일괄 INSERT)
        suppliers = list(db.scalars(select(Supplier)))
        supplier_by_key = {norm_vendor(s.name).lower(): s for s in suppliers}
        supplier_codes = {s.code for s in suppliers}
        new_suppliers: list[dict] = []
        for vkey in all_vendor_keys:
            vname = vendor_canonical[vkey]
            meta = vendor_meta.get(vkey, {})
            row = supplier_by_key.get(vkey)
            if row is None:
                code = next_seq_code(supplier_codes, "V-")
                new_suppliers.append(
                    {
                        "code": code,
                        "name": vname[:100],
                        "biz_no": meta.get("biz_no") or None,
                        "contact": meta.get("contact", ""),
                        "phone": meta.get("phone", ""),
                        "use_status": "사용",
                    }
                )
                stats["vendors_created"] += 1
            else:
                changed = False
                for field in ("biz_no", "contact", "phone"):
                    if meta.get(field) and not getattr(row, field):
                        setattr(row, field, meta[field])
                        changed = True
                if changed:
                    stats["vendors_updated"] += 1
        if new_suppliers:
            db.execute(insert(Supplier), new_suppliers)
        db.flush()
        supplier_by_key = {norm_vendor(s.name).lower(): s for s in db.scalars(select(Supplier))}

        # 3. 품목 등록/갱신 (다건 일괄 INSERT)
        items_by_code = {item.code.upper(): item for item in db.scalars(select(Item))}
        new_items: list[dict] = []
        seen_new_codes: set[str] = set()
        for rec in records:
            row = items_by_code.get(rec["code"])
            if row is None:
                if rec["code"] in seen_new_codes:
                    continue
                seen_new_codes.add(rec["code"])
                new_items.append(
                    {
                        "code": rec["code"],
                        "name": rec["name"] or rec["code"],
                        "spec": rec["spec"],
                        "unit": rec["unit"] or "EA",
                        "group_name": rec["group"],
                        "department": rec["department"],
                        "use_status": "사용",
                    }
                )
                stats["items_created"] += 1
            else:
                row.name = rec["name"] or row.name
                row.spec = rec["spec"]
                row.unit = rec["unit"] or row.unit
                row.group_name = rec["group"]
                row.department = rec["department"]
                stats["items_updated"] += 1
        if new_items:
            db.execute(insert(Item), new_items)
        db.flush()
        items_by_code = {item.code.upper(): item for item in db.scalars(select(Item))}

        # 4. 계약단가 등록/갱신 (다건 일괄 INSERT)
        existing_prices = list(db.scalars(select(Price)))
        price_by_pair = {(p.item_id, p.supplier_id): p for p in existing_prices}
        price_docs = {p.doc_no for p in existing_prices}
        new_prices: list[dict] = []
        new_price_docs: dict[str, int] = {}
        for rec in records:
            if not rec["vendor_key"] or not rec["price"]:
                continue
            item = items_by_code[rec["code"]]
            supplier = supplier_by_key[rec["vendor_key"]]
            pair = (item.id, supplier.id)
            prow = price_by_pair.get(pair)
            if prow is None:
                doc_no = next_seq_code(price_docs, "P-")
                new_prices.append(
                    {
                        "doc_no": doc_no,
                        "item_id": item.id,
                        "supplier_id": supplier.id,
                        "amount": rec["price"],
                        "valid_from": effective_from,
                        "status": "적용중",
                        "note": "엑셀 일괄 등록",
                    }
                )
                new_price_docs[doc_no] = rec["price"]
                price_by_pair[pair] = True  # type: ignore[assignment]
                stats["prices_created"] += 1
            elif prow is not True:
                prow.amount = rec["price"]
                prow.valid_from = effective_from
                prow.status = "적용중"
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
                        "note": "엑셀 일괄 등록",
                    }
                    for prow in inserted
                ],
            )

        db.commit()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="엑셀 단가표 일괄 등록")
    parser.add_argument("excel", type=Path, help="엑셀(.xlsx) 파일 경로")
    parser.add_argument("--db-url", default="", help="직접 지정할 DATABASE_URL (생략 시 .env 사용)")
    parser.add_argument("--effective-from", default="2026-11-27", help="단가 적용 시작일 (YYYY-MM-DD)")
    parser.add_argument("--dry-run", action="store_true", help="DB에 쓰지 않고 건수만 확인")
    args = parser.parse_args()

    db_url = args.db_url or get_settings().resolved_database_url()
    if not args.dry_run and not db_url:
        raise SystemExit("DATABASE_URL이 설정되지 않았습니다. --db-url로 지정하거나 .env를 확인하세요.")
    stats = import_excel(
        args.excel,
        db_url,
        effective_from=date.fromisoformat(args.effective_from),
        dry_run=args.dry_run,
    )
    print("완료:" if not args.dry_run else "사전 확인(--dry-run):", stats)


if __name__ == "__main__":
    main()
