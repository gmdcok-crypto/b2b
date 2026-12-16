"""SMD 양품관리 API.

- BEV3: 1차기입(조립·불량) + 2차기입(ST별)
- 그 외 프로젝트: CSS50V SMD 시트와 같이 단일 표만
제품은 설변 계보의 최신(말단) 코드만 대상으로 한다.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.tokens import require_buyer
from app.models.product import Product
from app.models.smd import SmdEntry
from app.routers.materials import tip_products_for_project
from app.routers.products import ensure_companies, product_lineage, published_product
from app.routers.suppliers import db_session
from app.routers.trade import clean_code
from app.services.audit import actor_name, add_audit, audit_public

router = APIRouter(tags=["smd"])

# BEV3 1차기입 불량항목
BEV3_DEFECT_ROWS: list[dict] = [
    {"key": "defect_leak", "label": "Leak(TL,OL)", "input": True},
    {"key": "defect_dent", "label": "찍힘", "input": True},
    {"key": "defect_plug", "label": "Plug,D/P", "input": True},
    {"key": "defect_pin", "label": "Pin", "input": True},
    {"key": "defect_orifice", "label": "orifice", "input": True},
    {"key": "defect_qr", "label": "QR코드", "input": True},
    {"key": "defect_chip", "label": "가공/칩", "input": True},
    {"key": "defect_bubble", "label": "기포", "input": True},
    {"key": "defect_void", "label": "결육", "input": True},
    {"key": "defect_sinter", "label": "소착,미가공", "input": True},
    {"key": "defect_crack", "label": "Crack", "input": True},
]

# CSS50V 등 일반 프로젝트 SMD 시트 불량항목
GENERAL_DEFECT_ROWS: list[dict] = [
    {"key": "defect_bubble", "label": "기포", "input": True},
    {"key": "defect_unformed", "label": "미성형", "input": True},
    {"key": "defect_sinter_only", "label": "소착", "input": True},
    {"key": "defect_peel", "label": "박리", "input": True},
    {"key": "defect_crack_ko", "label": "크랙", "input": True},
    {"key": "defect_void", "label": "결육", "input": True},
    {"key": "defect_unmachined", "label": "미가공", "input": True},
    {"key": "defect_handle", "label": "취급", "input": True},
    {"key": "defect_etc", "label": "기타", "input": True},
    {"key": "defect_cf_gage", "label": "CF GAGE", "input": True},
    {"key": "defect_supplied", "label": "사급불량", "input": True},
    {"key": "defect_return", "label": "불량반품", "input": True},
]


def _stage1_rows(project: str) -> list[dict]:
    defects = BEV3_DEFECT_ROWS if _project_has_stage2(project) else GENERAL_DEFECT_ROWS
    return (
        [{"key": "assembly_qty", "label": "조립수량", "input": True}]
        + defects
        + [{"key": "defect_total", "label": "불량 합계", "input": False, "calc": "defect_total"}]
    )


def _stage1_input_keys(project: str) -> set[str]:
    return {row["key"] for row in _stage1_rows(project) if row.get("input")}


def _stage1_defect_keys(project: str) -> list[str]:
    return [row["key"] for row in _stage1_rows(project) if row["key"].startswith("defect_") and row["key"] != "defect_total"]

# BEV3 2차: 품명 그룹별 ST
SMD2_GROUPS: list[dict] = [
    {
        "group": "76C",
        "match": ["76C"],
        "sts": ["1ST", "2ST", "3ST", "7ST", "검사"],
    },
    {
        "group": "80C,CN",
        "match": ["80C", "80CN"],
        "sts": ["3ST", "4ST", "6ST", "검사"],
    },
    {
        "group": "77C",
        "match": ["77C"],
        "sts": ["3ST", "4ST", "5ST", "8ST", "9ST", "10ST", "검사"],
    },
]

SMD2_INPUT_KEYS = {
    f"{group['group']}|{st}"
    for group in SMD2_GROUPS
    for st in group["sts"]
}


class SmdCellBody(BaseModel):
    project: str
    stage: int
    product_code: str
    row_key: str
    day: str
    qty: float = 0


class SmdCellsBody(BaseModel):
    cells: list[SmdCellBody] = Field(default_factory=list)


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


def _project_has_stage2(project: str) -> bool:
    return (project or "").strip().upper() == "BEV3"


def _name_matches(name: str, tokens: list[str]) -> bool:
    text = (name or "").upper().replace(" ", "")
    return any(token.upper().replace(" ", "") in text for token in tokens)


def _defect_total(values: dict[str, dict[str, float]], days: list[str], defect_keys: list[str]) -> dict[str, float]:
    result: dict[str, float] = {}
    for day in days:
        total = 0.0
        for key in defect_keys:
            total += float((values.get(key) or {}).get(day) or 0)
        result[day] = total
    return result


@router.get("/smd/projects")
def list_smd_projects(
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
        {
            "project": name,
            "products": len(tip_products_for_project(db, name)),
            "has_stage2": _project_has_stage2(name),
        }
        for name in names
    ]


@router.get("/smd/board")
def smd_board(
    project: str = Query(...),
    stage: int = Query(1),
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
    if stage not in (1, 2):
        raise AppError("invalid_stage", "단계는 1 또는 2만 가능합니다.")
    if stage == 2 and not _project_has_stage2(project_name):
        raise AppError("no_stage2", "이 프로젝트는 SMD 2차기입이 없습니다.")
    start = _parse_day(date_from)
    end = _parse_day(date_to)
    days = _day_list(start, end)
    day_keys = [day.isoformat() for day in days]
    tips = tip_products_for_project(db, project_name)

    entries = db.scalars(
        select(SmdEntry).where(
            SmdEntry.project == project_name,
            SmdEntry.stage == stage,
            SmdEntry.day >= start,
            SmdEntry.day <= end,
        )
    ).all()
    by_product: dict[str, dict[str, dict[str, float]]] = {}
    for entry in entries:
        product_map = by_product.setdefault(entry.product_code, {})
        row_map = product_map.setdefault(entry.row_key, {})
        row_map[entry.day.isoformat()] = float(entry.qty or 0)

    if stage == 1:
        stage_rows = _stage1_rows(project_name)
        input_keys = _stage1_input_keys(project_name)
        defect_keys = _stage1_defect_keys(project_name)
        products_out = []
        for row in tips:
            raw = by_product.get(row.code, {})
            for key in input_keys:
                raw.setdefault(key, {})
            values = {key: dict(day_map) for key, day_map in raw.items()}
            values["defect_total"] = _defect_total(values, day_keys, defect_keys)
            products_out.append(
                {
                    **published_product(db, row),
                    "values": values,
                }
            )
        return {
            "project": project_name,
            "stage": 1,
            "has_stage2": _project_has_stage2(project_name),
            "template": "bev3" if _project_has_stage2(project_name) else "general",
            "from": start.isoformat(),
            "to": end.isoformat(),
            "days": day_keys,
            "rows": stage_rows,
            "products": products_out,
            "groups": [],
        }

    # stage 2
    groups_out = []
    for group in SMD2_GROUPS:
        matched = [row for row in tips if _name_matches(row.name, group["match"])]
        rows = [{"key": st, "label": st, "input": True} for st in group["sts"]]
        values: dict[str, dict[str, float]] = {}
        stored = by_product.get(group["group"], {})
        for st in group["sts"]:
            values[st] = dict(stored.get(st) or {})
        groups_out.append(
            {
                "group": group["group"],
                "match": group["match"],
                "products": [
                    {
                        "code": row.code,
                        "name": row.name,
                        "lineage": product_lineage(db, row),
                    }
                    for row in matched
                ],
                "rows": rows,
                "values": values,
            }
        )
    return {
        "project": project_name,
        "stage": 2,
        "has_stage2": True,
        "from": start.isoformat(),
        "to": end.isoformat(),
        "days": day_keys,
        "rows": [],
        "products": [],
        "groups": groups_out,
    }


@router.put("/smd/cells")
def save_smd_cells(
    body: SmdCellsBody,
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
        stage = int(cell.stage or 0)
        code = (cell.product_code or "").strip()
        row_key = (cell.row_key or "").strip()
        if not project or not code or stage not in (1, 2):
            raise AppError("invalid_cell", "프로젝트·단계·제품코드가 필요합니다.")
        if stage == 2 and not _project_has_stage2(project):
            raise AppError("no_stage2", "이 프로젝트는 SMD 2차기입이 없습니다.")
        if stage == 1:
            code = clean_code(code)
            if row_key not in _stage1_input_keys(project):
                raise AppError("invalid_row", f"수정할 수 없는 행입니다: {row_key}")
        else:
            # product_code stores group key for stage 2
            if f"{code}|{row_key}" not in SMD2_INPUT_KEYS:
                raise AppError("invalid_row", f"수정할 수 없는 ST입니다: {code}/{row_key}")
        day = _parse_day(cell.day)
        qty = float(cell.qty or 0)
        row = db.scalar(
            select(SmdEntry).where(
                SmdEntry.project == project,
                SmdEntry.stage == stage,
                SmdEntry.product_code == code,
                SmdEntry.row_key == row_key,
                SmdEntry.day == day,
            )
        )
        if row is None:
            if qty == 0:
                continue
            db.add(
                SmdEntry(
                    project=project,
                    stage=stage,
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
    # 저장한 일자 구간의 SMD 수량으로 PSI 소요 반영 (BEV3=ST, 그 외=조립+불량)
    psi_synced = 0
    day_span: dict[str, list[date]] = {}
    for cell in body.cells:
        project = (cell.project or "").strip()
        if not project:
            continue
        try:
            day = _parse_day(cell.day)
        except AppError:
            continue
        day_span.setdefault(project, []).append(day)
    material_synced = 0
    if day_span:
        from app.routers.materials import sync_smd_defect_from_smd
        from app.routers.psi import sync_psi_usage_from_smd

        for project, days in day_span.items():
            start_day = min(days)
            end_day = max(days)
            result = sync_psi_usage_from_smd(db, project, start_day, end_day)
            psi_synced += int(result.get("cells") or 0)
            tips = tip_products_for_project(db, project)
            material_synced += sync_smd_defect_from_smd(db, project, start_day, end_day, tips)

    audit = add_audit(
        db,
        user=user,
        action="수정",
        target=",".join(sorted(projects))[:100] or "smd",
        after=f"{saved}셀"
        + (f",psi={psi_synced}" if psi_synced else "")
        + (f",defect={material_synced}" if material_synced else ""),
        note="SMD 불량 입력",
    )
    db.commit()
    db.refresh(audit)
    return {
        "saved": saved,
        "psi_synced_cells": psi_synced,
        "material_synced_cells": material_synced,
        "audit": audit_public(audit),
    }
