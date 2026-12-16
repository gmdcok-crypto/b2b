"""프로젝트별 소재 입출고 API.

제품정보의 프로젝트 단위로 보드를 구성하고,
설변 계보가 있으면 말단(최신 설변) 제품코드만 대상으로 한다.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.tokens import require_buyer
from app.models.material import MaterialEntry, MaterialProductMeta
from app.models.product import Product
from app.models.sales import SalesOrderLine, SalesOrderRelease
from app.routers.products import ensure_companies, product_lineage, published_product
from app.routers.suppliers import db_session
from app.routers.trade import clean_code
from app.services.audit import actor_name, add_audit, audit_public

router = APIRouter(tags=["materials"])

# BEV3 외주가공 시트에 맞춘 기본 행 템플릿
MATERIAL_ROWS: list[dict] = [
    {"key": "ship_qty", "label": "출하수량", "input": False, "calc": "edi"},
    {"key": "assembly_plan", "label": "조립계획(발주)", "input": False, "calc": "from_ship_qty"},
    {"key": "transfer_out", "label": "본공장 → 외주", "input": True},
    {"key": "return_good", "label": "외주 → 공장 양품", "input": True},
    {"key": "return_defect", "label": "외주 → 공장 불량", "input": True},
    {"key": "vendor_stock", "label": "외주 재고(누적)", "input": False, "calc": "vendor_stock"},
    {"key": "smd_good", "label": "SMD 양품", "input": False, "calc": "smd_good"},
    {"key": "smd_defect", "label": "SMD 불량", "input": False, "calc": "smd_defect"},
    {"key": "smd_wait", "label": "SMD 조립대기", "input": True},
    {"key": "sales_ship", "label": "영업팀 출하", "input": True},
    {"key": "smd_ship_wait", "label": "SMD 출하대기", "input": True},
]

ROW_KEYS = {row["key"] for row in MATERIAL_ROWS}
INPUT_KEYS = {row["key"] for row in MATERIAL_ROWS if row.get("input")}
# DB에 저장·표시하는 행 (계산 재고 제외). 영업팀 출하는 직접 입력.
STORED_KEYS = INPUT_KEYS | {"ship_qty", "assembly_plan", "smd_good", "smd_defect"}


class MaterialCellBody(BaseModel):
    project: str
    product_code: str
    row_key: str
    day: str
    qty: float = 0


class MaterialCellsBody(BaseModel):
    cells: list[MaterialCellBody] = Field(default_factory=list)


class MaterialMetaBody(BaseModel):
    project: str
    product_code: str
    pack_qty: float = 0
    note: str = ""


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


def _product_root_code(db: Session, row: Product, by_code: dict[str, Product]) -> str:
    """설변 계보의 최초 코드."""
    current = row
    seen = {row.code.upper()}
    guard = 0
    while (current.prev_code or "").strip() and guard < 30:
        parent_code = current.prev_code.strip().upper()
        if parent_code in seen:
            break
        parent = by_code.get(parent_code)
        if parent is None:
            return parent_code
        seen.add(parent_code)
        current = parent
        guard += 1
    return current.code


def tip_products_for_project(db: Session, project: str) -> list[Product]:
    """프로젝트 제품 중 설변 계보별 최신(말단) 코드만 반환.

    같은 원제품에서 갈라진 설변이 여러 개면 제품코드가 가장 큰(최근) 것을 쓴다.
    """
    name = (project or "").strip()
    if not name:
        return []
    all_rows = list(db.scalars(select(Product)).all())
    by_code = {row.code.upper(): row for row in all_rows}
    project_rows = [
        row for row in all_rows
        if row.use_status == "사용" and (row.project or "").strip() == name
    ]
    groups: dict[str, list[Product]] = {}
    for row in project_rows:
        root = _product_root_code(db, row, by_code)
        groups.setdefault(root, []).append(row)
    tips: list[Product] = []
    for members in groups.values():
        member_codes = {row.code.upper() for row in members}
        referenced = {
            (row.prev_code or "").strip().upper()
            for row in members
            if (row.prev_code or "").strip() and (row.prev_code or "").strip().upper() in member_codes
        }
        leaves = [row for row in members if row.code.upper() not in referenced]
        if not leaves:
            leaves = members[:]
        tips.append(max(leaves, key=lambda item: item.code.upper()))
    tips.sort(key=lambda item: item.code)
    return tips


def _calc_vendor_stock(values: dict[str, dict[str, float]], days: list[str]) -> dict[str, float]:
    """외주 재고 = 전일재고 + 본공장→외주 - 외주→공장(양품+불량)."""
    result: dict[str, float] = {}
    running = 0.0
    outs = values.get("transfer_out") or {}
    goods = values.get("return_good") or {}
    defects = values.get("return_defect") or {}
    for day in days:
        running += float(outs.get(day) or 0) - float(goods.get(day) or 0) - float(defects.get(day) or 0)
        result[day] = running
    return result


def _assembly_qty_per_day(ship_qty: float) -> float:
    """출하÷5 후 소수점 이하 반올림(균등 배분 1일분)."""
    qty = float(ship_qty or 0)
    if qty <= 0:
        return 0.0
    # 엑셀 ROUND와 같이 0.5는 올림
    return float(int(qty / 5.0 + 0.5))


def _calc_assembly_plan_from_sales(values: dict[str, dict[str, float]], days: list[str]) -> dict[str, float]:
    """출하수량일 D → D…D+4(날짜 포함 이후 5일)에 (출하÷5) 반올림값을 균등 배분."""
    ships = values.get("ship_qty") or {}
    result: dict[str, float] = {}
    for day_key in days:
        day = date.fromisoformat(day_key)
        total = 0.0
        for offset in range(0, 5):
            ship_key = (day - timedelta(days=offset)).isoformat()
            total += _assembly_qty_per_day(float(ships.get(ship_key) or 0))
        if total:
            result[day_key] = total
    return result


def _apply_calcs(values: dict[str, dict[str, float]], days: list[str]) -> dict[str, dict[str, float]]:
    out = {key: dict(day_map) for key, day_map in values.items()}
    out["vendor_stock"] = _calc_vendor_stock(out, days)
    out["assembly_plan"] = _calc_assembly_plan_from_sales(out, days)
    return out


def _parse_edi_week_monday(raw: str) -> date | None:
    """EDI 주차(MM/DD/YY 등) → 해당 주 월요일."""
    text = (raw or "").strip()
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2})$", text)
    if m:
        year = 2000 + int(m.group(3))
        month = int(m.group(1))
        day = int(m.group(2))
        try:
            dt = date(year, month, day)
        except ValueError:
            return None
        return dt - timedelta(days=dt.weekday())
    try:
        dt = date.fromisoformat(text[:10])
    except ValueError:
        return None
    return dt - timedelta(days=dt.weekday())


def _latest_edi_release_ids(db: Session) -> list[int]:
    """입고처별 최신 수주 릴리즈 ID."""
    releases = list(db.scalars(select(SalesOrderRelease).order_by(SalesOrderRelease.id.asc())).all())
    by_ship: dict[str, int] = {}
    for row in releases:
        by_ship[(row.ship_to_code or "").strip()] = row.id
    return list(by_ship.values())


def _edi_part_to_tip(db: Session, tips: list[Product]) -> dict[str, str]:
    """EDI 품번 → 소재관리 말단 제품코드 (설변 계보 포함)."""
    mapping: dict[str, str] = {}
    for tip in tips:
        tip_code = (tip.code or "").strip()
        if not tip_code:
            continue
        for code in product_lineage(db, tip):
            key = (code or "").strip().upper()
            if key and key != "NULL":
                mapping[key] = tip_code
        mapping[tip_code.upper()] = tip_code
    return mapping


def _upsert_material_entry(
    db: Session,
    *,
    project: str,
    product_code: str,
    row_key: str,
    day: date,
    qty: float,
) -> bool:
    row = db.scalar(
        select(MaterialEntry).where(
            MaterialEntry.project == project,
            MaterialEntry.product_code == product_code,
            MaterialEntry.row_key == row_key,
            MaterialEntry.day == day,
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
            MaterialEntry(
                project=project,
                product_code=product_code,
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


def sync_ship_qty_from_edi(
    db: Session,
    project: str,
    start: date,
    end: date,
    tips: list[Product],
) -> tuple[int, dict[str, dict[str, float]]]:
    """영업 주차별 수주 수량을 출하수량(주차 월요일)에 반영한다.

    입고처별 최신 릴리즈만 쓰고, 동일 품번·주차는 입고처 합산한다.
    영업팀 출하(sales_ship)는 직접 입력이므로 건드리지 않는다.
    반환: (변경 셀 수, 품번→일자→수량)
    """
    empty: dict[str, dict[str, float]] = {}
    project_name = (project or "").strip()
    if not project_name or not tips:
        return 0, empty
    aliases = _edi_part_to_tip(db, tips)
    release_ids = _latest_edi_release_ids(db)
    desired: dict[str, dict[str, float]] = {tip.code: {} for tip in tips if tip.code}
    if release_ids:
        lines = db.scalars(select(SalesOrderLine).where(SalesOrderLine.release_id.in_(release_ids))).all()
        for line in lines:
            tip_code = aliases.get((line.part_number or "").strip().upper())
            if not tip_code:
                continue
            monday = _parse_edi_week_monday(line.week_start or "")
            if monday is None or monday < start or monday > end:
                continue
            day_key = monday.isoformat()
            bucket = desired.setdefault(tip_code, {})
            bucket[day_key] = float(bucket.get(day_key) or 0) + float(line.qty or 0)

    changed = 0
    tip_codes = [tip.code for tip in tips if tip.code]
    if not tip_codes:
        return 0, desired

    existing = db.scalars(
        select(MaterialEntry).where(
            MaterialEntry.project == project_name,
            MaterialEntry.product_code.in_(tip_codes),
            MaterialEntry.row_key == "ship_qty",
            MaterialEntry.day >= start,
            MaterialEntry.day <= end,
        )
    ).all()
    existing_map: dict[tuple[str, str], MaterialEntry] = {
        (row.product_code, row.day.isoformat()): row for row in existing
    }
    keep: set[tuple[str, str]] = set()
    for tip_code, day_map in desired.items():
        for day_key, qty in day_map.items():
            keep.add((tip_code, day_key))
            if _upsert_material_entry(
                db,
                project=project_name,
                product_code=tip_code,
                row_key="ship_qty",
                day=date.fromisoformat(day_key),
                qty=qty,
            ):
                changed += 1
    for key, row in existing_map.items():
        if key in keep:
            continue
        db.delete(row)
        changed += 1
    return changed, desired


def _iter_mondays(start: date, end: date):
    """start~end 구간의 월요일."""
    if end < start:
        return
    cur = start - timedelta(days=start.weekday())
    if cur < start:
        cur += timedelta(days=7)
    while cur <= end:
        yield cur
        cur += timedelta(days=7)


def sync_assembly_plan_from_ship(
    db: Session,
    project: str,
    start: date,
    end: date,
    tips: list[Product],
    sales_by_tip: dict[str, dict[str, float]] | None = None,
) -> int:
    """출하수량 날짜 포함 이후 4일, 총 5일에 (출하÷5) 반올림값을 조립계획(발주)으로 균등 배분·저장한다."""
    project_name = (project or "").strip()
    tip_codes = [tip.code for tip in tips if tip.code]
    if not project_name or not tip_codes:
        return 0

    ship_start = start - timedelta(days=4)
    ship_end = end
    if sales_by_tip is None:
        ships = db.scalars(
            select(MaterialEntry).where(
                MaterialEntry.project == project_name,
                MaterialEntry.product_code.in_(tip_codes),
                MaterialEntry.row_key == "ship_qty",
                MaterialEntry.day >= ship_start,
                MaterialEntry.day <= ship_end,
            )
        ).all()
        sales_by_tip = {}
        for ship in ships:
            sales_by_tip.setdefault(ship.product_code, {})[ship.day.isoformat()] = float(ship.qty or 0)

    desired: dict[tuple[str, str], float] = {}
    for tip_code, day_map in sales_by_tip.items():
        for day_key, qty in day_map.items():
            part = _assembly_qty_per_day(float(qty or 0))
            if part == 0:
                continue
            ship_day = date.fromisoformat(day_key)
            for offset in range(0, 5):
                plan_day = ship_day + timedelta(days=offset)
                key = (tip_code, plan_day.isoformat())
                desired[key] = float(desired.get(key) or 0) + part

    managed: set[tuple[str, str]] = set(desired.keys())
    for tip_code in tip_codes:
        for monday in _iter_mondays(ship_start, ship_end):
            for offset in range(0, 5):
                managed.add((tip_code, (monday + timedelta(days=offset)).isoformat()))
            # 예전 출하일 이전 배분 칸 정리
            for offset in range(1, 6):
                managed.add((tip_code, (monday - timedelta(days=offset)).isoformat()))

    changed = 0
    for tip_code, day_key in managed:
        qty = float(desired.get((tip_code, day_key)) or 0)
        if _upsert_material_entry(
            db,
            project=project_name,
            product_code=tip_code,
            row_key="assembly_plan",
            day=date.fromisoformat(day_key),
            qty=qty,
        ):
            changed += 1
    return changed


def sync_smd_defect_from_smd(
    db: Session,
    project: str,
    start: date,
    end: date,
    tips: list[Product],
) -> int:
    """SMD 1차 조립수량은 소재관리 SMD 양품, 불량 항목과 BEV3 2차는 SMD 불량에 반영한다.

    2차는 제품군 단위라 같은 군의 제품에 균등 배분한다.
    """
    from app.models.smd import SmdEntry
    from app.routers.psi import _normalize_product_group, _product_group_key
    from app.routers.smd import _stage1_defect_keys

    project_name = (project or "").strip()
    tip_codes = [tip.code for tip in tips if tip.code]
    if not project_name or not tip_codes:
        return 0

    aliases = _edi_part_to_tip(db, tips)
    defect_keys = set(_stage1_defect_keys(project_name))
    is_bev3 = project_name.upper() == "BEV3"
    entries = db.scalars(
        select(SmdEntry).where(
            SmdEntry.project == project_name,
            SmdEntry.stage == 1,
            SmdEntry.day >= start,
            SmdEntry.day <= end,
        )
    ).all()
    desired: dict[tuple[str, str], float] = {}
    good: dict[tuple[str, str], float] = {}
    for entry in entries:
        row_key = (entry.row_key or "").strip()
        tip_code = aliases.get((entry.product_code or "").strip().upper())
        if not tip_code:
            continue
        cell = (tip_code, entry.day.isoformat())
        qty = float(entry.qty or 0)
        if row_key == "assembly_qty":
            good[cell] = float(good.get(cell) or 0) + qty
        elif row_key in defect_keys:
            desired[cell] = float(desired.get(cell) or 0) + qty

    if is_bev3:
        stage2 = db.scalars(
            select(SmdEntry).where(
                SmdEntry.project == project_name,
                SmdEntry.stage == 2,
                SmdEntry.day >= start,
                SmdEntry.day <= end,
            )
        ).all()
        group_qty: dict[tuple[str, str], float] = {}
        for entry in stage2:
            group = (entry.product_code or "").strip()
            if not group:
                continue
            key = (group, entry.day.isoformat())
            group_qty[key] = float(group_qty.get(key) or 0) + float(entry.qty or 0)

        def stage2_group(product: Product) -> str:
            key = _normalize_product_group(_product_group_key(product))
            if key == "80C":
                return "80C,CN"
            if key in {"76C", "77C"}:
                return key
            return ""

        members: dict[str, list[str]] = {}
        for tip in tips:
            group = stage2_group(tip)
            code = (tip.code or "").strip()
            if group and code:
                members.setdefault(group, []).append(code)
        for (group, day_key), qty in group_qty.items():
            codes = members.get(group) or []
            if not codes or qty == 0:
                continue
            part = qty / len(codes)
            for code in codes:
                cell = (code, day_key)
                desired[cell] = float(desired.get(cell) or 0) + part

    managed = {(tip, day.isoformat()) for tip in tip_codes for day in _day_list(start, end)}
    changed = 0
    for tip_code, day_key in managed:
        day = date.fromisoformat(day_key)
        if _upsert_material_entry(
            db,
            project=project_name,
            product_code=tip_code,
            row_key="smd_good",
            day=day,
            qty=float(good.get((tip_code, day_key)) or 0),
        ):
            changed += 1
        if _upsert_material_entry(
            db,
            project=project_name,
            product_code=tip_code,
            row_key="smd_defect",
            day=day,
            qty=float(desired.get((tip_code, day_key)) or 0),
        ):
            changed += 1
    return changed


@router.get("/materials/projects")
def list_material_projects(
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
    return [
        {"project": name, "products": len(tip_products_for_project(db, name))}
        for name in names
    ]


@router.get("/materials/board")
def material_board(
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
    tips = tip_products_for_project(db, project_name)
    # 주차별 날짜(월)는 그 주 시작. 출하수량일 포함 이후 5일에 조립계획을 배분한다.
    ship_sync_start = start - timedelta(days=4)
    edi_synced, ship_map = sync_ship_qty_from_edi(db, project_name, ship_sync_start, end, tips)
    db.flush()
    plan_synced = sync_assembly_plan_from_ship(
        db, project_name, start, end, tips, sales_by_tip=ship_map
    )
    smd_synced = sync_smd_defect_from_smd(db, project_name, start, end, tips)
    if edi_synced or plan_synced or smd_synced:
        db.commit()
    metas = {
        row.product_code: row
        for row in db.scalars(
            select(MaterialProductMeta).where(MaterialProductMeta.project == project_name)
        ).all()
    }
    # 보드 시작 직전 출하가 이후 5일 배분에 쓰이므로 start-4부터 읽는다.
    entries = db.scalars(
        select(MaterialEntry).where(
            MaterialEntry.project == project_name,
            MaterialEntry.day >= start - timedelta(days=4),
            MaterialEntry.day <= end + timedelta(days=4),
        )
    ).all()
    by_product: dict[str, dict[str, dict[str, float]]] = {}
    for entry in entries:
        if entry.row_key not in STORED_KEYS:
            continue
        product_map = by_product.setdefault(entry.product_code, {})
        row_map = product_map.setdefault(entry.row_key, {})
        row_map[entry.day.isoformat()] = float(entry.qty or 0)

    day_key_set = set(day_keys)
    products_out: list[dict] = []
    for row in tips:
        raw_values = by_product.get(row.code, {})
        for key in STORED_KEYS:
            raw_values.setdefault(key, {})
        # EDI 동기화 결과를 메모리에도 반영(미커밋/경계 일자 포함)
        if row.code in ship_map:
            qty_map = dict(raw_values.get("ship_qty") or {})
            qty_map.update(ship_map[row.code])
            raw_values["ship_qty"] = qty_map
        values = _apply_calcs(raw_values, day_keys)
        # 보드 표시 일자만 남긴다
        values = {
            key: {day: qty for day, qty in (day_map or {}).items() if day in day_key_set}
            for key, day_map in values.items()
        }
        meta = metas.get(row.code)
        products_out.append(
            {
                **published_product(db, row),
                "pack_qty": float(meta.pack_qty) if meta else 0,
                "material_note": (meta.note if meta else "") or "",
                "values": values,
            }
        )
    return {
        "project": project_name,
        "from": start.isoformat(),
        "to": end.isoformat(),
        "days": day_keys,
        "rows": MATERIAL_ROWS,
        "products": products_out,
        "edi_linked": True,
        "edi_synced_cells": edi_synced,
        "assembly_plan_synced_cells": plan_synced,
        "smd_defect_synced_cells": smd_synced,
    }


@router.put("/materials/cells")
def save_material_cells(
    body: MaterialCellsBody,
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
        code = clean_code(cell.product_code)
        row_key = (cell.row_key or "").strip()
        if not project or not code:
            raise AppError("invalid_cell", "프로젝트와 제품코드가 필요합니다.")
        if row_key not in INPUT_KEYS:
            raise AppError("invalid_row", f"수정할 수 없는 행입니다: {row_key}")
        day = _parse_day(cell.day)
        qty = float(cell.qty or 0)
        row = db.scalar(
            select(MaterialEntry).where(
                MaterialEntry.project == project,
                MaterialEntry.product_code == code,
                MaterialEntry.row_key == row_key,
                MaterialEntry.day == day,
            )
        )
        if row is None:
            if qty == 0:
                continue
            db.add(
                MaterialEntry(
                    project=project,
                    product_code=code,
                    row_key=row_key,
                    day=day,
                    qty=qty,
                )
            )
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
        target=",".join(sorted(projects))[:100] or "materials",
        after=f"{saved}셀",
        note="소재관리",
    )
    db.commit()
    db.refresh(audit)
    return {"saved": saved, "audit": audit_public(audit)}


@router.put("/materials/meta")
def save_material_meta(
    body: MaterialMetaBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    project = (body.project or "").strip()
    code = clean_code(body.product_code)
    if not project or not code:
        raise AppError("invalid_meta", "프로젝트와 제품코드가 필요합니다.")
    product = db.scalar(select(Product).where(Product.code == code))
    if product is None:
        raise AppError("not_found", "제품을 찾을 수 없습니다.", 404)
    row = db.scalar(
        select(MaterialProductMeta).where(
            MaterialProductMeta.project == project,
            MaterialProductMeta.product_code == code,
        )
    )
    if row is None:
        row = MaterialProductMeta(project=project, product_code=code)
        db.add(row)
    row.pack_qty = float(body.pack_qty or 0)
    row.note = (body.note or "").strip()[:200]
    row.updated_at = datetime.utcnow()
    audit = add_audit(
        db,
        user=user,
        action="수정",
        target=code,
        after=f"pack={row.pack_qty}",
        note=f"소재관리 메타 {project}",
    )
    db.commit()
    db.refresh(audit)
    return {
        "record": {
            "project": project,
            "product_code": code,
            "pack_qty": row.pack_qty,
            "note": row.note,
            "lineage": product_lineage(db, product),
        },
        "audit": audit_public(audit),
    }
