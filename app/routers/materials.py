"""프로젝트별 소재 입출고 API.

제품정보의 프로젝트 단위로 보드를 구성하고,
설변 계보가 있으면 말단(최신 설변) 제품코드만 대상으로 한다.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.tokens import require_buyer
from app.models.material import MaterialEntry, MaterialProductMeta
from app.models.product import Product
from app.routers.products import ensure_companies, product_lineage, published_product
from app.routers.suppliers import db_session
from app.routers.trade import clean_code
from app.services.audit import actor_name, add_audit, audit_public

router = APIRouter(tags=["materials"])

# BEV3 외주가공 시트에 맞춘 기본 행 템플릿
MATERIAL_ROWS: list[dict] = [
    {"key": "assembly_plan", "label": "조립계획(발주)", "input": True},
    {"key": "transfer_out", "label": "본공장 → 외주", "input": True},
    {"key": "return_good", "label": "외주 → 공장 양품", "input": True},
    {"key": "return_defect", "label": "외주 → 공장 불량", "input": True},
    {"key": "vendor_stock", "label": "외주 재고(누적)", "input": False, "calc": "vendor_stock"},
    {"key": "smd_good", "label": "SMD 양품", "input": True},
    {"key": "smd_defect", "label": "SMD 불량", "input": True},
    {"key": "smd_wait", "label": "SMD 조립대기", "input": True},
    {"key": "sales_ship", "label": "영업팀 출하", "input": True},
    {"key": "smd_ship_wait", "label": "SMD 출하대기", "input": True},
]

ROW_KEYS = {row["key"] for row in MATERIAL_ROWS}
INPUT_KEYS = {row["key"] for row in MATERIAL_ROWS if row.get("input")}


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


def _apply_calcs(values: dict[str, dict[str, float]], days: list[str]) -> dict[str, dict[str, float]]:
    out = {key: dict(day_map) for key, day_map in values.items()}
    out["vendor_stock"] = _calc_vendor_stock(out, days)
    return out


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
    metas = {
        row.product_code: row
        for row in db.scalars(
            select(MaterialProductMeta).where(MaterialProductMeta.project == project_name)
        ).all()
    }
    entries = db.scalars(
        select(MaterialEntry).where(
            MaterialEntry.project == project_name,
            MaterialEntry.day >= start,
            MaterialEntry.day <= end,
        )
    ).all()
    by_product: dict[str, dict[str, dict[str, float]]] = {}
    for entry in entries:
        if entry.row_key not in INPUT_KEYS:
            continue
        product_map = by_product.setdefault(entry.product_code, {})
        row_map = product_map.setdefault(entry.row_key, {})
        row_map[entry.day.isoformat()] = float(entry.qty or 0)

    products_out: list[dict] = []
    for row in tips:
        raw_values = by_product.get(row.code, {})
        for key in INPUT_KEYS:
            raw_values.setdefault(key, {})
        values = _apply_calcs(raw_values, day_keys)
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
