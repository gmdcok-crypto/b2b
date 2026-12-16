"""프로젝트별 PSI 관리 API.

- BEV3: 양품 소요량 / 불량 소요량 / 입고수량 / 재고현황 (PSI 정리)
- 그 외: 소요량 / 입고 / 재고현황 (CSS50V PSI 정리)

PSI 자재는 품목 마스터의 양산품·구분(부자재)만 허용한다.
소요량은 SMD에서 자동 반영한다.
- BEV3 1차·2차 기입은 모두 불량수량이다. 양품 소요는 SMD에서 만들지 않는다.
- BEV3 불량: 1차 수량 × 제품군 매핑 + 2차 ST 수량 × ST 매핑
- 그 외: (조립수량 + 불량합계) × BOM 원단위 (ST 없음)
입고·기초재고만 PSI에서 직접 기입한다.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.tokens import require_buyer
from app.models.catalog import Item, Price
from app.models.product import Bom, BomLine, Product
from app.models.psi import PsiEntry, PsiItem, PsiItemExclusion, PsiItemUsage
from app.models.smd import SmdEntry
from app.models.supplier import Supplier
from app.routers.materials import tip_products_for_project
from app.routers.products import ensure_companies
from app.routers.suppliers import db_session
from app.services.audit import actor_name, add_audit, audit_public

router = APIRouter(tags=["psi"])


def _clean_part_no(value: str) -> str:
    code = (value or "").strip().upper()
    if not code or len(code) > 40:
        raise AppError("invalid_part", "PART NO는 1~40자로 입력하세요.")
    return code

BEV3_ROWS: list[dict] = [
    {"key": "good_use", "label": "양품 소요량", "input": False, "calc": "smd"},
    {"key": "defect_use", "label": "불량 소요량", "input": False, "calc": "smd"},
    {"key": "inbound", "label": "입고수량", "input": True},
    {"key": "stock", "label": "재고현황", "input": False, "calc": "stock"},
]

GENERAL_ROWS: list[dict] = [
    {"key": "use", "label": "소요량", "input": False, "calc": "smd"},
    {"key": "inbound", "label": "입고", "input": True},
    {"key": "stock", "label": "재고현황", "input": False, "calc": "stock"},
]

BEV3_ST_GROUPS: list[dict] = [
    {"group": "76C", "sts": ["1ST", "2ST", "3ST", "7ST", "검사"]},
    {"group": "80C,CN", "sts": ["3ST", "4ST", "6ST", "검사"]},
    {"group": "77C", "sts": ["3ST", "4ST", "5ST", "8ST", "9ST", "10ST", "검사"]},
]

# BEV3 PSI 정리 시트 수식에서 추출한 자재 카탈로그
# good: 제품군×소요, defect: 제품군_ST×소요 (불량 1건당)
BEV3_PSI_CATALOG: list[dict] = [
    {
        "part_no": "24298760",
        "vendor_name": "QUFU(중국)",
        "spec": "Valve(DB)",
        "good": [("77C", 1)],
        "defect": [],
    },
    {
        "part_no": "24299616",
        "vendor_name": "스피롤인터네셔날㈜",
        "spec": "Bypass Pin Ø5*55mm",
        "good": [("77C", 1)],
        "defect": [],
    },
    {
        "part_no": "8644685",
        "vendor_name": "승은산업",
        "spec": "Pin Ø10 * 13.2mm",
        "good": [("76C", 2), ("80C", 2), ("77C", 4)],
        "defect": [
            ("76C_7ST", 2),
            ("80C_3ST", 2),
            ("76C_검사", 2),
            ("80C_검사", 2),
            ("77C_4ST", 2),
            ("77C_9ST", 2),
            ("77C_검사", 4),
        ],
    },
    {
        "part_no": "24043398",
        "vendor_name": "승은산업",
        "spec": "Pin Ø10 * 30mm",
        "good": [("80C", 2)],
        "defect": [("80C_6ST", 2), ("80C_검사", 2)],
    },
    {
        "part_no": "11602943",
        "vendor_name": "태양금속",
        "spec": "Drain Plug 16.25mm Ø12",
        "good": [("77C", 2)],
        "defect": [("77C_3ST", 2), ("77C_검사", 2)],
    },
    {
        "part_no": "24046902",
        "vendor_name": "태양금속",
        "spec": "Plug Ø10.63",
        "good": [("76C", 8), ("77C", 11)],
        "defect": [
            ("76C_1ST", 2),
            ("76C_2ST", 3),
            ("76C_3ST", 3),
            ("76C_검사", 8),
            ("77C_4ST", 2),
            ("77C_8ST", 3),
            ("77C_9ST", 2),
            ("77C_10ST", 4),
            ("77C_검사", 11),
        ],
    },
    {
        "part_no": "24042580",
        "vendor_name": "태양금속",
        "spec": "Plug Ø10.75",
        "good": [("80C", 5)],
        "defect": [("80C_4ST", 5), ("80C_검사", 5)],
    },
    {
        "part_no": "24045578",
        "vendor_name": "태양금속",
        "spec": "Orifice Ø1 - Ø6",
        "good": [("76C", 1)],
        "defect": [("76C_1ST", 1), ("76C_검사", 1)],
    },
    {
        "part_no": "24297807",
        "vendor_name": "태양금속",
        "spec": "Orifice Ø1.25 - Ø8.32",
        "good": [("77C", 1)],
        "defect": [("77C_9ST", 1), ("77C_검사", 1)],
    },
    {
        "part_no": "24297808",
        "vendor_name": "태양금속",
        "spec": "Orifice Ø1.9 - Ø6",
        "good": [("77C", 2)],
        "defect": [("77C_5ST", 1), ("77C_8ST", 1), ("77C_검사", 2)],
    },
    {
        "part_no": "24297810",
        "vendor_name": "태양금속",
        "spec": "Orifice Ø1.4 - Ø12.32",
        "good": [("77C", 1)],
        "defect": [("77C_5ST", 1), ("77C_검사", 1)],
    },
    {"part_no": "24042573", "vendor_name": "태양금속", "spec": "Plug Ø5.25", "good": [], "defect": []},
    {"part_no": "24042570", "vendor_name": "태양금속", "spec": "Orifice", "good": [], "defect": []},
    {"part_no": "24042579", "vendor_name": "태양금속", "spec": "Orifice Ø1.37 - Ø5.25", "good": [], "defect": []},
    {"part_no": "24042568", "vendor_name": "태양금속", "spec": "Plug Ø6.25", "good": [], "defect": []},
]


def _is_bev3(project: str) -> bool:
    return (project or "").strip().upper() == "BEV3"


def _rows_for(project: str) -> list[dict]:
    return BEV3_ROWS if _is_bev3(project) else GENERAL_ROWS


def _input_keys(project: str) -> set[str]:
    return {row["key"] for row in _rows_for(project) if row.get("input")}


def _value_keys(project: str) -> set[str]:
    """보드에 표시·집계하는 행(재고 제외). SMD 연동 소요 포함."""
    return {row["key"] for row in _rows_for(project) if row.get("key") != "stock"}


def _normalize_product_group(key: str) -> str:
    text = (key or "").strip().upper().replace(" ", "")
    if text.startswith("80"):
        return "80C"
    if text.startswith("77"):
        return "77C"
    if text.startswith("76"):
        return "76C"
    return text


def _parse_defect_ref(ref_key: str) -> tuple[str, str] | None:
    """불량 매핑 ref → (SMD 2차 group key, ST). 예: 76C_7ST → (76C, 7ST)."""
    text = (ref_key or "").strip()
    upper = text.upper()
    mapping = (
        ("80CN_", "80C,CN"),
        ("80C_", "80C,CN"),
        ("77C_", "77C"),
        ("76C_", "76C"),
    )
    for prefix, smd_group in mapping:
        if upper.startswith(prefix):
            return smd_group, text[len(prefix) :]
    return None


def _upsert_psi_entry(
    db: Session,
    *,
    project: str,
    part_no: str,
    row_key: str,
    day: date,
    qty: float,
) -> bool:
    """수량 반영. 0이면 행 삭제. 변경 여부 반환."""
    row = db.scalar(
        select(PsiEntry).where(
            PsiEntry.project == project,
            PsiEntry.part_no == part_no,
            PsiEntry.row_key == row_key,
            PsiEntry.day == day,
        )
    )
    qty = float(qty or 0)
    if qty == 0:
        if row is None:
            return False
        db.delete(row)
        return True
    if row is None:
        db.add(
            PsiEntry(
                project=project,
                part_no=part_no,
                row_key=row_key,
                day=day,
                qty=qty,
            )
        )
        return True
    if float(row.qty or 0) == qty:
        return False
    row.qty = qty
    row.updated_at = datetime.utcnow()
    return True


def _catalog_usages_fallback() -> dict[str, dict[str, list[dict]]]:
    out: dict[str, dict[str, list[dict]]] = {}
    for item in BEV3_PSI_CATALOG:
        part_no = str(item.get("part_no") or "").strip().upper()
        if not part_no:
            continue
        out[part_no] = {
            "good": [{"ref_key": ref, "qty_per": float(qty)} for ref, qty in item.get("good") or []],
            "defect": [{"ref_key": ref, "qty_per": float(qty)} for ref, qty in item.get("defect") or []],
        }
    return out


def _smd_assembly_by_group(
    db: Session,
    project: str,
    start: date,
    end: date,
) -> dict[str, dict[str, float]]:
    """제품군(76C/77C/80C) × 일자 → SMD 1차 조립수량 합."""
    tips = tip_products_for_project(db, project)
    code_to_group = {
        (row.code or "").strip(): _normalize_product_group(_product_group_key(row))
        for row in tips
        if (row.code or "").strip()
    }
    if not code_to_group:
        return {}
    entries = db.scalars(
        select(SmdEntry).where(
            SmdEntry.project == project,
            SmdEntry.stage == 1,
            SmdEntry.row_key == "assembly_qty",
            SmdEntry.day >= start,
            SmdEntry.day <= end,
            SmdEntry.product_code.in_(list(code_to_group)),
        )
    ).all()
    out: dict[str, dict[str, float]] = {}
    for entry in entries:
        group = code_to_group.get((entry.product_code or "").strip())
        if not group:
            continue
        day_key = entry.day.isoformat()
        bucket = out.setdefault(group, {})
        bucket[day_key] = float(bucket.get(day_key) or 0) + float(entry.qty or 0)
    return out


def _smd_defect_by_st(
    db: Session,
    project: str,
    start: date,
    end: date,
) -> dict[tuple[str, str], dict[str, float]]:
    """(SMD group, ST) × 일자 → SMD 2차 불량 수."""
    entries = db.scalars(
        select(SmdEntry).where(
            SmdEntry.project == project,
            SmdEntry.stage == 2,
            SmdEntry.day >= start,
            SmdEntry.day <= end,
        )
    ).all()
    out: dict[tuple[str, str], dict[str, float]] = {}
    for entry in entries:
        group = (entry.product_code or "").strip()
        st = (entry.row_key or "").strip()
        if not group or not st:
            continue
        day_key = entry.day.isoformat()
        bucket = out.setdefault((group, st), {})
        bucket[day_key] = float(entry.qty or 0)
    return out


def _smd_stage1_by_product(
    db: Session,
    project: str,
    start: date,
    end: date,
) -> dict[str, dict[str, dict[str, float]]]:
    """제품코드 × 일자 → {assembly, defect_total}. ST 없는 프로젝트용."""
    from app.routers.smd import _stage1_defect_keys

    defect_keys = set(_stage1_defect_keys(project))
    entries = db.scalars(
        select(SmdEntry).where(
            SmdEntry.project == project,
            SmdEntry.stage == 1,
            SmdEntry.day >= start,
            SmdEntry.day <= end,
        )
    ).all()
    out: dict[str, dict[str, dict[str, float]]] = {}
    for entry in entries:
        code = (entry.product_code or "").strip()
        row_key = (entry.row_key or "").strip()
        if not code or not row_key:
            continue
        day_key = entry.day.isoformat()
        bucket = out.setdefault(code, {}).setdefault(day_key, {"assembly": 0.0, "defect_total": 0.0})
        qty = float(entry.qty or 0)
        if row_key == "assembly_qty":
            bucket["assembly"] = qty
        elif row_key in defect_keys:
            bucket["defect_total"] = float(bucket.get("defect_total") or 0) + qty
    return out


def _sync_bev3_psi_from_smd(
    db: Session,
    project_name: str,
    day_keys: list[str],
    items: list[PsiItem],
) -> int:
    usage_map = _usages_by_part(db, project_name)
    catalog = _catalog_usages_fallback()
    start = date.fromisoformat(day_keys[0])
    end = date.fromisoformat(day_keys[-1])
    assembly = _smd_assembly_by_group(db, project_name, start, end)
    defects = _smd_defect_by_st(db, project_name, start, end)
    changed = 0
    for item in items:
        part_no = (item.part_no or "").strip().upper()
        mapped = usage_map.get(item.part_no) or usage_map.get(part_no) or {}
        fallback = catalog.get(part_no) or {}
        good_usages = list(mapped.get("good") or []) or list(fallback.get("good") or [])
        defect_usages = list(mapped.get("defect") or []) or list(fallback.get("defect") or [])
        for day_key in day_keys:
            day = date.fromisoformat(day_key)
            # 1차 기입은 양품이 아니라 불량수량이다. 기존 양품 소요 칸은 비운다.
            if _upsert_psi_entry(
                db,
                project=project_name,
                part_no=item.part_no,
                row_key="good_use",
                day=day,
                qty=0,
            ):
                changed += 1
            defect_total = 0.0
            for usage in good_usages:
                group = _normalize_product_group(str(usage.get("ref_key") or ""))
                if not group:
                    continue
                qty_per = float(usage.get("qty_per") or 0)
                defect_total += float((assembly.get(group) or {}).get(day_key) or 0) * qty_per
            for usage in defect_usages:
                parsed = _parse_defect_ref(str(usage.get("ref_key") or ""))
                if parsed is None:
                    continue
                smd_group, st = parsed
                qty_per = float(usage.get("qty_per") or 0)
                defect_total += float((defects.get((smd_group, st)) or {}).get(day_key) or 0) * qty_per
            if _upsert_psi_entry(
                db,
                project=project_name,
                part_no=item.part_no,
                row_key="defect_use",
                day=day,
                qty=defect_total,
            ):
                changed += 1
    return changed


def _sync_general_psi_from_smd(
    db: Session,
    project_name: str,
    day_keys: list[str],
    items: list[PsiItem],
) -> int:
    """ST 없음: 소요량 = Σ ((조립 + 불량합계) × BOM qty_per)."""
    start = date.fromisoformat(day_keys[0])
    end = date.fromisoformat(day_keys[-1])
    stage1 = _smd_stage1_by_product(db, project_name, start, end)
    bom_usages = _bom_usages_for_project(db, project_name)
    changed = 0
    for item in items:
        part_key = (item.part_no or "").strip().upper()
        usages = bom_usages.get(part_key) or bom_usages.get(item.part_no) or []
        # BOM 사용처가 없으면 PsiItemUsage good(제품코드) 보조
        if not usages:
            mapped = _usages_by_part(db, project_name).get(item.part_no) or {}
            usages = [
                {"product_code": row.get("ref_key") or "", "qty_per": float(row.get("qty_per") or 0)}
                for row in mapped.get("good") or []
                if row.get("ref_key")
            ]
        for day_key in day_keys:
            day = date.fromisoformat(day_key)
            total = 0.0
            for usage in usages:
                code = (usage.get("product_code") or "").strip()
                qty_per = float(usage.get("qty_per") or 0)
                if not code or qty_per == 0:
                    continue
                day_vals = (stage1.get(code) or {}).get(day_key) or {}
                assembly = float(day_vals.get("assembly") or 0)
                defect_total = float(day_vals.get("defect_total") or 0)
                total += (assembly + defect_total) * qty_per
            if _upsert_psi_entry(
                db,
                project=project_name,
                part_no=item.part_no,
                row_key="use",
                day=day,
                qty=total,
            ):
                changed += 1
    return changed


def sync_psi_usage_from_smd(db: Session, project: str, start: date, end: date) -> dict:
    """SMD → PSI 소요 반영.

    - BEV3: 양품 소요는 0. 불량=1차 수량×제품군 + 2차 ST×ST매핑
    - 그 외: 소요=1차 (조립+불량합계)×BOM 원단위 (ST 없음)
    """
    project_name = (project or "").strip()
    if not project_name:
        return {"project": "", "synced": False, "cells": 0}
    days = _day_list(start, end)
    day_keys = [day.isoformat() for day in days]
    items = list(db.scalars(select(PsiItem).where(PsiItem.project == project_name)).all())
    if not items:
        return {"project": project_name, "synced": True, "cells": 0}
    if _is_bev3(project_name):
        changed = _sync_bev3_psi_from_smd(db, project_name, day_keys, items)
    else:
        changed = _sync_general_psi_from_smd(db, project_name, day_keys, items)
    return {"project": project_name, "synced": True, "cells": changed}


def _parse_day(raw: str) -> date:
    text = (raw or "").strip()[:10]
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise AppError("invalid_day", "날짜는 YYYY-MM-DD 형식으로 입력하세요.") from exc


def _day_list(start: date, end: date) -> list[date]:
    if end < start:
        raise AppError("invalid_range", "종료일이 시작일보다 빠릅니다.")
    if (end - start).days > 92:
        raise AppError("invalid_range", "조회 기간은 최대 93일입니다.")
    days: list[date] = []
    cur = start
    while cur <= end:
        days.append(cur)
        cur += timedelta(days=1)
    return days


def _calc_stock(
    project: str,
    values: dict[str, dict[str, float]],
    days: list[str],
    opening: float,
) -> dict[str, float]:
    """재고 = 기초재고 + 입고 - 소요(양품+불량 또는 단일 소요)."""
    result: dict[str, float] = {}
    running = float(opening or 0)
    inbound = values.get("inbound") or {}
    if _is_bev3(project):
        good = values.get("good_use") or {}
        defect = values.get("defect_use") or {}
        for day in days:
            running += float(inbound.get(day) or 0) - float(good.get(day) or 0) - float(defect.get(day) or 0)
            result[day] = running
    else:
        use = values.get("use") or {}
        for day in days:
            running += float(inbound.get(day) or 0) - float(use.get(day) or 0)
            result[day] = running
    return result


def _product_group_key(product: Product) -> str:
    """양품 소요 집계 키. BEV3는 제품명/코드의 76C·77C·80C 계열을 우선한다."""
    blob = f"{product.code or ''} {product.name or ''}".upper()
    for key in ("80CN", "80C", "77C", "77B", "76C", "81C", "81B", "79B", "80B"):
        if key in blob.replace(" ", ""):
            return key
    return (product.code or "").strip() or (product.name or "").strip()


def _is_subsidiary_item(item: Item) -> bool:
    """PSI 대상 부자재 여부.

    품목그룹 양산품 중에서 구분(division)이 부자재인 것만 사용한다.
    """
    if (item.use_status or "").strip() != "사용":
        return False
    group = (item.group_name or "").strip()
    division = (item.division or "").strip()
    if group != "양산품":
        return False
    return "부자재" in division


def _find_item_by_code(db: Session, part_no: str) -> Item | None:
    code = (part_no or "").strip().upper()
    if not code:
        return None
    return db.scalar(select(Item).where(func.upper(Item.code) == code))


def _require_subsidiary_item(db: Session, part_no: str) -> Item:
    item = _find_item_by_code(db, part_no)
    if item is None or not _is_subsidiary_item(item):
        raise AppError(
            "not_subsidiary",
            "PSI에는 품목그룹 양산품·구분이 부자재인 품목만 등록할 수 있습니다.",
        )
    return item


def _delete_psi_part_rows(db: Session, project: str, part_no: str) -> None:
    for entry in db.scalars(
        select(PsiEntry).where(PsiEntry.project == project, PsiEntry.part_no == part_no)
    ).all():
        db.delete(entry)
    for usage in db.scalars(
        select(PsiItemUsage).where(PsiItemUsage.project == project, PsiItemUsage.part_no == part_no)
    ).all():
        db.delete(usage)
    row = db.scalar(select(PsiItem).where(PsiItem.project == project, PsiItem.part_no == part_no))
    if row is not None:
        db.delete(row)


def _purge_non_subsidiary(db: Session, project: str) -> int:
    """양산품·부자재가 아닌 PSI 자재를 제거한다(제외 목록에는 넣지 않음)."""
    project_name = (project or "").strip()
    removed = 0
    for row in list(db.scalars(select(PsiItem).where(PsiItem.project == project_name)).all()):
        catalog = _find_item_by_code(db, row.part_no)
        if catalog is not None and _is_subsidiary_item(catalog):
            continue
        _delete_psi_part_rows(db, project_name, row.part_no)
        removed += 1
    return removed


def _subsidiary_catalog(db: Session, *, q: str = "") -> list[Item]:
    needle = (q or "").strip().lower()
    rows = list(
        db.scalars(
            select(Item).where(
                Item.use_status == "사용",
                Item.group_name == "양산품",
                Item.division.contains("부자재"),
            )
        ).all()
    )
    if needle:
        rows = [
            item
            for item in rows
            if needle in f"{item.code} {item.name} {item.spec or ''} {item.division or ''}".lower()
        ]
    rows.sort(key=lambda item: (item.code or "").upper())
    return rows


def _vendor_name_for_item(db: Session, item_id: int, cache: dict[int, str]) -> str:
    if item_id in cache:
        return cache[item_id]
    price = db.scalar(
        select(Price)
        .where(Price.item_id == item_id, Price.status.in_(("적용중", "검토완료", "승인대기", "작성")))
        .order_by(Price.id.desc())
    )
    name = ""
    if price is not None:
        supplier = db.get(Supplier, price.supplier_id)
        if supplier is not None:
            name = (supplier.name or "").strip()
    cache[item_id] = name
    return name


def _bom_parts_for_project(db: Session, project: str) -> list[dict]:
    """프로젝트 최신(말단) 제품 BOM에서 부자재 PART NO만 만든다."""
    tips = tip_products_for_project(db, project)
    if not tips:
        tips = [
            row
            for row in db.scalars(
                select(Product).where(Product.use_status == "사용", Product.project == (project or "").strip())
            ).all()
        ]
    if not tips:
        return []
    product_by_id = {row.id: row for row in tips}
    boms = db.scalars(select(Bom).where(Bom.product_id.in_(list(product_by_id)))).all()
    bom_to_product = {bom.id: product_by_id[bom.product_id] for bom in boms if bom.product_id in product_by_id}
    if not bom_to_product:
        return []
    lines = db.scalars(select(BomLine).where(BomLine.bom_id.in_(list(bom_to_product)))).all()
    item_ids = {line.component_item_id for line in lines}
    items = {
        row.id: row for row in db.scalars(select(Item).where(Item.id.in_(item_ids))).all()
    } if item_ids else {}
    vendor_cache: dict[int, str] = {}
    aggregated: dict[str, dict] = {}
    for line in lines:
        product = bom_to_product.get(line.bom_id)
        item = items.get(line.component_item_id)
        if product is None or item is None:
            continue
        if not _is_subsidiary_item(item):
            continue
        code = (item.code or "").strip().upper()
        if not code:
            continue
        entry = aggregated.setdefault(
            code,
            {
                "part_no": code,
                "spec": ((item.spec or "").strip() or (item.name or "").strip())[:120],
                "vendor_name": _vendor_name_for_item(db, item.id, vendor_cache)[:100],
                "products_used": [],
                "good": {},  # ref_key -> qty_per (max/same)
            },
        )
        ref = _product_group_key(product)
        qty = float(line.qty_per or 0)
        prev = entry["good"].get(ref)
        if prev is None or qty > prev:
            entry["good"][ref] = qty
        entry["products_used"].append(
            {
                "product_code": product.code,
                "product_name": product.name,
                "qty_per": qty,
            }
        )
    out: list[dict] = []
    for code in sorted(aggregated.keys()):
        entry = aggregated[code]
        products = entry["products_used"]
        products.sort(key=lambda row: row["product_code"])
        # 동일 제품 중복 제거
        seen: set[str] = set()
        uniq = []
        for row in products:
            if row["product_code"] in seen:
                continue
            seen.add(row["product_code"])
            uniq.append(row)
        entry["products_used"] = uniq
        entry["good"] = [(ref, qty) for ref, qty in sorted(entry["good"].items())]
        out.append(entry)
    return out


def _bom_usages_for_project(db: Session, project: str) -> dict[str, list[dict]]:
    """품목코드 → 해당 프로젝트 제품 BOM 사용처."""
    out: dict[str, list[dict]] = {}
    for part in _bom_parts_for_project(db, project):
        out[part["part_no"]] = part["products_used"]
    return out


def _excluded_part_nos(db: Session, project: str) -> set[str]:
    return {
        (row.part_no or "").strip().upper()
        for row in db.scalars(select(PsiItemExclusion).where(PsiItemExclusion.project == project)).all()
        if (row.part_no or "").strip()
    }


def _clear_exclusion(db: Session, project: str, part_no: str) -> None:
    row = db.scalar(
        select(PsiItemExclusion).where(
            PsiItemExclusion.project == project,
            PsiItemExclusion.part_no == part_no,
        )
    )
    if row is not None:
        db.delete(row)


def _import_from_project_bom(db: Session, project: str, *, only_missing: bool = True) -> int:
    """프로젝트 제품 BOM의 부자재만 PSI PART NO로 등록하고 양품 소요(good)를 맞춘다.

    삭제(제외)한 PART는 다시 넣지 않는다. only_missing이면 없는 PART만 추가하고
    이미 있는 자재의 양품 소요만 갱신한다.
    """
    project_name = (project or "").strip()
    if not project_name:
        raise AppError("invalid_project", "프로젝트를 선택하세요.")
    parts = _bom_parts_for_project(db, project_name)
    if not parts:
        return 0
    excluded = _excluded_part_nos(db, project_name)
    changed = 0
    for index, part in enumerate(parts):
        part_no = _clean_part_no(part["part_no"])
        if part_no in excluded:
            continue
        row = db.scalar(select(PsiItem).where(PsiItem.project == project_name, PsiItem.part_no == part_no))
        created = False
        if row is None:
            row = PsiItem(project=project_name, part_no=part_no, opening_stock=0)
            db.add(row)
            created = True
        elif only_missing:
            # 양품 소요만 BOM 기준으로 갱신
            pass
        if created or not only_missing:
            if not row.vendor_name:
                row.vendor_name = (part.get("vendor_name") or "")[:100]
            if not row.spec:
                row.spec = (part.get("spec") or "")[:120]
            row.sort_order = index + 1
            row.updated_at = datetime.utcnow()
        elif created is False and only_missing:
            if not row.vendor_name and part.get("vendor_name"):
                row.vendor_name = str(part["vendor_name"])[:100]
            if not row.spec and part.get("spec"):
                row.spec = str(part["spec"])[:120]
        # good 갱신 + defect 유지
        defect_rows = db.scalars(
            select(PsiItemUsage).where(
                PsiItemUsage.project == project_name,
                PsiItemUsage.part_no == part_no,
                PsiItemUsage.kind == "defect",
            )
        ).all()
        usages = [
            PsiUsageBody(kind="good", ref_key=ref, qty_per=qty)
            for ref, qty in part.get("good") or []
        ] + [
            PsiUsageBody(kind="defect", ref_key=usage.ref_key, qty_per=float(usage.qty_per or 0))
            for usage in defect_rows
        ]
        _replace_usages(db, project_name, part_no, usages)
        changed += 1
    return changed


def _overlay_bev3_defect_from_catalog(db: Session) -> int:
    """엑셀 불량 ST 매핑을 동일 PART NO에 덧씌운다(양품 good은 유지)."""
    project = "BEV3"
    touched = 0
    for item in BEV3_PSI_CATALOG:
        part_no = _clean_part_no(str(item["part_no"]))
        psi_row = db.scalar(select(PsiItem).where(PsiItem.project == project, PsiItem.part_no == part_no))
        if psi_row is None:
            continue
        good_rows = db.scalars(
            select(PsiItemUsage).where(
                PsiItemUsage.project == project,
                PsiItemUsage.part_no == part_no,
                PsiItemUsage.kind == "good",
            )
        ).all()
        good = [{"ref_key": usage.ref_key, "qty_per": float(usage.qty_per or 0)} for usage in good_rows]
        if not good and item.get("good"):
            good = [{"ref_key": ref, "qty_per": qty} for ref, qty in item["good"]]
        usages = [
            PsiUsageBody(kind="good", ref_key=entry["ref_key"], qty_per=entry["qty_per"])
            for entry in good
        ] + [
            PsiUsageBody(kind="defect", ref_key=ref, qty_per=qty)
            for ref, qty in item.get("defect") or []
        ]
        _replace_usages(db, project, part_no, usages)
        touched += 1
    return touched


class PsiCellBody(BaseModel):
    project: str
    part_no: str
    row_key: str
    day: str
    qty: float = 0


class PsiCellsBody(BaseModel):
    cells: list[PsiCellBody] = Field(default_factory=list)


class PsiUsageBody(BaseModel):
    kind: str
    ref_key: str
    qty_per: float = 1


class PsiItemBody(BaseModel):
    project: str
    part_no: str
    vendor_name: str = ""
    spec: str = ""
    opening_stock: float = 0
    sort_order: int = 0
    note: str = ""
    usages: list[PsiUsageBody] | None = None


def _replace_usages(db: Session, project: str, part_no: str, usages: list[PsiUsageBody] | None) -> None:
    if usages is None:
        return
    for row in db.scalars(
        select(PsiItemUsage).where(PsiItemUsage.project == project, PsiItemUsage.part_no == part_no)
    ).all():
        db.delete(row)
    db.flush()
    for usage in usages:
        kind = (usage.kind or "").strip().lower()
        ref_key = (usage.ref_key or "").strip()
        if kind not in ("good", "defect") or not ref_key:
            raise AppError("invalid_usage", "usage kind는 good/defect, ref_key는 필수입니다.")
        db.add(
            PsiItemUsage(
                project=project,
                part_no=part_no,
                kind=kind,
                ref_key=ref_key[:40],
                qty_per=float(usage.qty_per or 0),
            )
        )


def _usages_by_part(db: Session, project: str) -> dict[str, dict[str, list[dict]]]:
    out: dict[str, dict[str, list[dict]]] = {}
    for row in db.scalars(select(PsiItemUsage).where(PsiItemUsage.project == project)).all():
        bucket = out.setdefault(row.part_no, {"good": [], "defect": []})
        kind = row.kind if row.kind in ("good", "defect") else "good"
        bucket[kind].append({"ref_key": row.ref_key, "qty_per": float(row.qty_per or 0)})
    for part_map in out.values():
        part_map["good"].sort(key=lambda item: item["ref_key"])
        part_map["defect"].sort(key=lambda item: item["ref_key"])
    return out


def _ordered_st_keys() -> list[str]:
    keys: list[str] = []
    for group in BEV3_ST_GROUPS:
        prefix = "80C" if group["group"].startswith("80C") else group["group"]
        for st in group["sts"]:
            keys.append(f"{prefix}_{st}")
    return keys


def _build_st_tables(items_out: list[dict]) -> list[dict]:
    """불량 ST별 자재 소요 테이블. 각 ST에 들어가는 자재·소요량을 묶는다."""
    by_st: dict[str, list[dict]] = {}
    for item in items_out:
        for usage in item.get("defect_usages") or []:
            ref = (usage.get("ref_key") or "").strip()
            if not ref:
                continue
            by_st.setdefault(ref, []).append(
                {
                    "part_no": item.get("part_no") or "",
                    "vendor_name": item.get("vendor_name") or "",
                    "spec": item.get("spec") or "",
                    "qty_per": float(usage.get("qty_per") or 0),
                }
            )
    order = _ordered_st_keys()
    extra = sorted(key for key in by_st if key not in order)
    tables: list[dict] = []
    for key in order + extra:
        rows = by_st.get(key) or []
        if not rows:
            continue
        rows.sort(key=lambda row: row["part_no"])
        product = key.split("_", 1)[0] if "_" in key else key
        st = key.split("_", 1)[1] if "_" in key else key
        tables.append(
            {
                "st_key": key,
                "product": product,
                "st": st,
                "label": key,
                "materials": rows,
            }
        )
    return tables


def _build_good_tables(items_out: list[dict]) -> list[dict]:
    """양품 제품군별 자재 소요 테이블."""
    by_ref: dict[str, list[dict]] = {}
    for item in items_out:
        for usage in item.get("good_usages") or []:
            ref = (usage.get("ref_key") or "").strip()
            if not ref:
                continue
            by_ref.setdefault(ref, []).append(
                {
                    "part_no": item.get("part_no") or "",
                    "vendor_name": item.get("vendor_name") or "",
                    "spec": item.get("spec") or "",
                    "qty_per": float(usage.get("qty_per") or 0),
                }
            )
    tables: list[dict] = []
    for key in sorted(by_ref.keys()):
        rows = by_ref[key]
        rows.sort(key=lambda row: row["part_no"])
        tables.append({"product": key, "label": key, "materials": rows})
    return tables


def _apply_bev3_catalog(db: Session, *, only_missing: bool = False) -> int:
    """BEV3 엑셀 카탈로그 중 양산품·부자재 PART만 등록/갱신한다.

    only_missing=True 이면 없는 PART NO만 추가하고, 기존 행은 유지한다.
    삭제(제외)한 PART·비부자재는 넣지 않는다.
    """
    project = "BEV3"
    excluded = _excluded_part_nos(db, project)
    upserted = 0
    for index, item in enumerate(BEV3_PSI_CATALOG):
        part_no = _clean_part_no(str(item["part_no"]))
        if part_no in excluded:
            continue
        catalog = _find_item_by_code(db, part_no)
        if catalog is None or not _is_subsidiary_item(catalog):
            continue
        row = db.scalar(select(PsiItem).where(PsiItem.project == project, PsiItem.part_no == part_no))
        if row is None:
            row = PsiItem(project=project, part_no=part_no, opening_stock=0)
            db.add(row)
        elif only_missing:
            continue
        row.vendor_name = (str(item.get("vendor_name") or "") or _vendor_name_for_item(db, catalog.id, {}))[:100]
        row.spec = (str(item.get("spec") or "") or (catalog.spec or catalog.name or ""))[:120]
        row.sort_order = index + 1
        row.updated_at = datetime.utcnow()
        usages = [
            PsiUsageBody(kind="good", ref_key=ref, qty_per=qty)
            for ref, qty in item.get("good") or []
        ] + [
            PsiUsageBody(kind="defect", ref_key=ref, qty_per=qty)
            for ref, qty in item.get("defect") or []
        ]
        _replace_usages(db, project, part_no, usages)
        upserted += 1
    return upserted


@router.get("/psi/projects")
def list_psi_projects(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict]:
    require_buyer(authorization)
    ensure_companies(db)
    names = sorted(
        {
            (row.project or "").strip()
            for row in db.scalars(select(Product).where(Product.use_status == "사용", Product.project != "")).all()
            if (row.project or "").strip()
        },
        key=lambda item: item.lower(),
    )
    counts: dict[str, int] = {}
    for row in db.scalars(select(PsiItem)).all():
        counts[row.project] = counts.get(row.project, 0) + 1
    return [
        {
            "project": name,
            "items": counts.get(name, 0),
            "template": "bev3" if _is_bev3(name) else "general",
            "has_st_breakdown": _is_bev3(name),
        }
        for name in names
    ]


@router.get("/psi/board")
def psi_board(
    project: str = Query(...),
    date_from: str = Query(alias="from"),
    date_to: str = Query(alias="to"),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    require_buyer(authorization)
    ensure_companies(db)
    project_name = (project or "").strip()
    if not project_name:
        raise AppError("invalid_project", "프로젝트를 선택하세요.")
    start = _parse_day(date_from)
    end = _parse_day(date_to)
    days = _day_list(start, end)
    day_keys = [day.isoformat() for day in days]
    rows = _rows_for(project_name)
    input_keys = _input_keys(project_name)
    value_keys = _value_keys(project_name)
    # 양산품·부자재만 유지: 잘못 들어온 전체 자재는 조회 시 정리
    purged = _purge_non_subsidiary(db, project_name)
    existing = db.scalar(select(PsiItem).where(PsiItem.project == project_name).limit(1))
    seeded = False
    if existing is None:
        # 프로젝트 제품 BOM 부자재 PART NO를 기본으로 등록
        _import_from_project_bom(db, project_name, only_missing=False)
        if _is_bev3(project_name):
            # 엑셀에 있는 양산품·부자재만 보강 + ST 불량 매핑
            _apply_bev3_catalog(db, only_missing=True)
            _overlay_bev3_defect_from_catalog(db)
        seeded = True
    # SMD → PSI 소요 (BEV3는 ST, 그 외는 조립+불량합계×BOM)
    if seeded or purged:
        db.flush()
    smd_sync = sync_psi_usage_from_smd(db, project_name, start, end)
    if purged or seeded or smd_sync.get("cells"):
        db.commit()
    items = list(
        db.scalars(
            select(PsiItem)
            .where(PsiItem.project == project_name)
            .order_by(PsiItem.sort_order, PsiItem.part_no)
        ).all()
    )
    entries = db.scalars(
        select(PsiEntry).where(
            PsiEntry.project == project_name,
            PsiEntry.day >= start,
            PsiEntry.day <= end,
        )
    ).all()
    by_part: dict[str, dict[str, dict[str, float]]] = {}
    for entry in entries:
        if entry.row_key not in value_keys:
            continue
        part_map = by_part.setdefault(entry.part_no, {})
        row_map = part_map.setdefault(entry.row_key, {})
        row_map[entry.day.isoformat()] = float(entry.qty or 0)

    bom_usages = _bom_usages_for_project(db, project_name)
    st_usages = _usages_by_part(db, project_name)
    items_out: list[dict] = []
    for item in items:
        raw = by_part.get(item.part_no, {})
        for key in value_keys:
            raw.setdefault(key, {})
        values = {key: dict(day_map) for key, day_map in raw.items()}
        values["stock"] = _calc_stock(project_name, values, day_keys, float(item.opening_stock or 0))
        mapped = st_usages.get(item.part_no, {"good": [], "defect": []})
        items_out.append(
            {
                "id": item.id,
                "part_no": item.part_no,
                "vendor_name": item.vendor_name or "",
                "spec": item.spec or "",
                "opening_stock": float(item.opening_stock or 0),
                "sort_order": int(item.sort_order or 0),
                "note": item.note or "",
                "products_used": bom_usages.get((item.part_no or "").upper(), []),
                "good_usages": mapped.get("good") or [],
                "defect_usages": mapped.get("defect") or [],
                "values": values,
            }
        )

    st_tables = _build_st_tables(items_out) if _is_bev3(project_name) else []
    good_tables = _build_good_tables(items_out) if _is_bev3(project_name) else []
    return {
        "project": project_name,
        "template": "bev3" if _is_bev3(project_name) else "general",
        "from": start.isoformat(),
        "to": end.isoformat(),
        "days": day_keys,
        "rows": rows,
        "items": items_out,
        "smd_linked": bool(smd_sync.get("synced")),
        "smd_synced_cells": int(smd_sync.get("cells") or 0),
        "st_groups": BEV3_ST_GROUPS if _is_bev3(project_name) else [],
        "st_tables": st_tables,
        "good_tables": good_tables,
    }


@router.put("/psi/cells")
def save_psi_cells(
    body: PsiCellsBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    if not body.cells:
        raise AppError("empty", "저장할 셀이 없습니다.")
    if len(body.cells) > 5000:
        raise AppError("too_many", "한 번에 5000셀까지만 저장할 수 있습니다.")
    saved = 0
    projects: set[str] = set()
    for cell in body.cells:
        project = (cell.project or "").strip()
        part_no = _clean_part_no(cell.part_no)
        row_key = (cell.row_key or "").strip()
        if not project:
            raise AppError("invalid_cell", "프로젝트와 PART NO가 필요합니다.")
        if row_key not in _input_keys(project):
            raise AppError("invalid_row", f"수정할 수 없는 행입니다: {row_key}")
        day = _parse_day(cell.day)
        qty = float(cell.qty or 0)
        exists = db.scalar(
            select(PsiItem).where(PsiItem.project == project, PsiItem.part_no == part_no)
        )
        if exists is None:
            raise AppError("not_found", f"등록되지 않은 자재입니다: {part_no}", 404)
        row = db.scalar(
            select(PsiEntry).where(
                PsiEntry.project == project,
                PsiEntry.part_no == part_no,
                PsiEntry.row_key == row_key,
                PsiEntry.day == day,
            )
        )
        if row is None:
            if qty == 0:
                continue
            db.add(PsiEntry(project=project, part_no=part_no, row_key=row_key, day=day, qty=qty))
        else:
            if qty == 0:
                db.delete(row)
            else:
                row.qty = qty
                row.updated_at = datetime.utcnow()
        saved += 1
        projects.add(project)
    audit = add_audit(
        db,
        user=user,
        action="수정",
        target=",".join(sorted(projects))[:100] or "psi",
        after=f"{saved}셀",
        note="PSI관리",
    )
    db.commit()
    db.refresh(audit)
    return {"saved": saved, "audit": audit_public(audit)}


@router.get("/psi/subsidiary-items")
def list_psi_subsidiary_items(
    project: str | None = Query(default=None),
    q: str = Query(default=""),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    """PSI에 추가 가능한 양산품·부자재 품목 목록."""
    require_buyer(authorization)
    project_name = (project or "").strip()
    registered: set[str] = set()
    if project_name:
        registered = {
            (row.part_no or "").strip().upper()
            for row in db.scalars(select(PsiItem).where(PsiItem.project == project_name)).all()
            if (row.part_no or "").strip()
        }
    vendor_cache: dict[int, str] = {}
    items = []
    for item in _subsidiary_catalog(db, q=q):
        code = (item.code or "").strip().upper()
        items.append(
            {
                "code": item.code,
                "name": item.name or "",
                "spec": (item.spec or item.name or "")[:120],
                "division": item.division or "",
                "group": item.group_name or "",
                "vendor_name": _vendor_name_for_item(db, item.id, vendor_cache),
                "registered": code in registered,
            }
        )
    return {"project": project_name, "items": items, "count": len(items)}


@router.post("/psi/items")
def upsert_psi_item(
    body: PsiItemBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    project = (body.project or "").strip()
    part_no = _clean_part_no(body.part_no)
    if not project:
        raise AppError("invalid_item", "프로젝트와 PART NO가 필요합니다.")
    catalog = _require_subsidiary_item(db, part_no)
    _clear_exclusion(db, project, part_no)
    row = db.scalar(select(PsiItem).where(PsiItem.project == project, PsiItem.part_no == part_no))
    created = False
    if row is None:
        row = PsiItem(project=project, part_no=part_no)
        db.add(row)
        created = True
    vendor = (body.vendor_name or "").strip()
    spec = (body.spec or "").strip()
    if not vendor:
        vendor = _vendor_name_for_item(db, catalog.id, {})
    if not spec:
        spec = (catalog.spec or catalog.name or "").strip()
    row.vendor_name = vendor[:100]
    row.spec = spec[:120]
    row.opening_stock = float(body.opening_stock or 0)
    row.sort_order = int(body.sort_order or 0)
    row.note = (body.note or "").strip()[:200]
    row.updated_at = datetime.utcnow()
    _replace_usages(db, project, part_no, body.usages)
    audit = add_audit(
        db,
        user=user,
        action="등록" if created else "수정",
        target=part_no,
        after=f"stock={row.opening_stock}",
        note=f"PSI자재 {project}",
    )
    db.commit()
    db.refresh(audit)
    db.refresh(row)
    mapped = _usages_by_part(db, project).get(part_no, {"good": [], "defect": []})
    return {
        "record": {
            "id": row.id,
            "project": row.project,
            "part_no": row.part_no,
            "vendor_name": row.vendor_name,
            "spec": row.spec,
            "opening_stock": float(row.opening_stock or 0),
            "sort_order": int(row.sort_order or 0),
            "note": row.note,
            "good_usages": mapped.get("good") or [],
            "defect_usages": mapped.get("defect") or [],
        },
        "audit": audit_public(audit),
    }


@router.post("/psi/import-bom")
def import_psi_from_bom(
    project: str = Query(...),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    """프로젝트 제품 BOM 부자재 PART NO를 PSI에 불러온다."""
    user = actor_name(authorization)
    require_buyer(authorization)
    project_name = (project or "").strip()
    if not project_name:
        raise AppError("invalid_project", "프로젝트를 선택하세요.")
    purged = _purge_non_subsidiary(db, project_name)
    # 관리 목록 유지: 없는 부자재만 추가, 삭제(제외)한 PART는 건너뜀
    added = _import_from_project_bom(db, project_name, only_missing=True)
    overlay = 0
    if _is_bev3(project_name):
        _apply_bev3_catalog(db, only_missing=True)
        overlay = _overlay_bev3_defect_from_catalog(db)
    if added == 0 and overlay == 0 and purged == 0:
        raise AppError("empty_bom", "추가할 양산품·부자재가 없거나 모두 제외되었습니다.")
    audit = add_audit(
        db,
        user=user,
        action="등록",
        target=project_name,
        after=f"bom={added},st={overlay},purged={purged}",
        note="PSI 부자재 BOM 불러오기",
    )
    db.commit()
    db.refresh(audit)
    return {
        "project": project_name,
        "items": added,
        "purged": purged,
        "st_overlay": overlay,
        "audit": audit_public(audit),
    }


@router.post("/psi/seed-bev3")
def seed_bev3_psi(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    """BEV3: BOM PART를 우선 불러오고, 엑셀 ST 불량 매핑을 맞춘다."""
    user = actor_name(authorization)
    require_buyer(authorization)
    project = "BEV3"
    purged = _purge_non_subsidiary(db, project)
    bom_count = _import_from_project_bom(db, project, only_missing=True)
    excel_count = _apply_bev3_catalog(db, only_missing=True)
    overlay = _overlay_bev3_defect_from_catalog(db)
    audit = add_audit(
        db,
        user=user,
        action="등록",
        target="BEV3",
        after=f"bom={bom_count},excel={excel_count},st={overlay},purged={purged}",
        note="PSI BEV3 BOM+엑셀 ST 동기화",
    )
    db.commit()
    db.refresh(audit)
    return {
        "project": project,
        "items": bom_count + excel_count,
        "bom_items": bom_count,
        "excel_items": excel_count,
        "purged": purged,
        "st_overlay": overlay,
        "audit": audit_public(audit),
    }


@router.delete("/psi/items")
def delete_psi_item(
    project: str = Query(...),
    part_no: str = Query(...),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    project_name = (project or "").strip()
    code = _clean_part_no(part_no)
    row = db.scalar(select(PsiItem).where(PsiItem.project == project_name, PsiItem.part_no == code))
    if row is None:
        raise AppError("not_found", "자재를 찾을 수 없습니다.", 404)
    _delete_psi_part_rows(db, project_name, code)
    # BOM/엑셀 동기화 때 다시 안 올라오게 제외
    excluded = db.scalar(
        select(PsiItemExclusion).where(
            PsiItemExclusion.project == project_name,
            PsiItemExclusion.part_no == code,
        )
    )
    if excluded is None:
        db.add(PsiItemExclusion(project=project_name, part_no=code))
    audit = add_audit(
        db,
        user=user,
        action="삭제",
        target=code,
        after="excluded",
        note=f"PSI부자재제외 {project_name}",
    )
    db.commit()
    db.refresh(audit)
    return {"deleted": True, "excluded": True, "audit": audit_public(audit)}
