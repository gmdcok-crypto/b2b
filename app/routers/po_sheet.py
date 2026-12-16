"""발주서 품목 행과 일별 발주·입고 수량.

업체·품번·품명은 발주품목에서 고치고, 발주서 표는 그 행으로 월별 수량을 입력한다.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.tokens import require_buyer
from app.models.catalog import Item
from app.models.po_sheet import PoSheetEntry, PoSheetLine
from app.routers.suppliers import db_session
from app.services.audit import actor_name, add_audit, audit_public

router = APIRouter(tags=["po-sheet"])


class PoCellBody(BaseModel):
    code: str = ""
    kind: str = "발주"
    day: str = ""
    qty: float = 0


class PoCellsBody(BaseModel):
    cells: list[PoCellBody] = Field(default_factory=list)


class PoLineBody(BaseModel):
    id: int | None = None
    vendor: str = ""
    code: str = ""
    name: str = ""
    sort: int = 0


class PoLinesBody(BaseModel):
    lines: list[PoLineBody] = Field(default_factory=list)
    delete_ids: list[int] = Field(default_factory=list)


def _clip(value: str, limit: int) -> str:
    return (value or "").strip()[:limit]


def _item_names(db: Session) -> dict[str, str]:
    names: dict[str, str] = {}
    for code, name in db.execute(select(Item.code, Item.name)).all():
        key = (code or "").strip().upper()
        text = (name or "").strip()
        if key and text:
            names[key] = text
    return names


def _name_for_code(code: str, names: dict[str, str], fallback: str) -> str:
    master = names.get((code or "").strip().upper())
    return (master or fallback or "")[:120]


def _line_public(row: PoSheetLine, names: dict[str, str]) -> dict:
    return {
        "id": row.id,
        "vendor": row.vendor or "",
        "code": row.item_code or "",
        "name": _name_for_code(row.item_code, names, row.item_name or ""),
    }


def _range_bounds(start: str, end: str, month: str) -> tuple[date, date]:
    if (start or "").strip() and (end or "").strip():
        first = _parse_day(start)
        last = _parse_day(end)
        if last < first:
            raise AppError("invalid_range", "종료일은 시작일 이후여야 합니다.")
        if (last - first).days > 92:
            raise AppError("range_too_long", "기간은 93일까지 조회할 수 있습니다.")
        return first, last
    return _month_bounds(month)


def _month_bounds(value: str) -> tuple[date, date]:
    text = (value or "").strip()
    try:
        year_s, month_s = text.split("-", 1)
        start = date(int(year_s), int(month_s), 1)
    except (TypeError, ValueError):
        raise AppError("invalid_month", "월은 YYYY-MM 형식이어야 합니다.") from None
    if start.month == 12:
        end = date(start.year + 1, 1, 1) - timedelta(days=1)
    else:
        end = date(start.year, start.month + 1, 1) - timedelta(days=1)
    return start, end


def _sheet_code(value: str) -> str:
    code = (value or "").strip()
    if not code or len(code) > 20:
        raise AppError("invalid_cell", "품번은 20자 이내여야 합니다.")
    return code


def _sheet_kind(value: str) -> str:
    kind = (value or "").strip()
    if kind not in ("발주", "입고"):
        raise AppError("invalid_kind", "구분은 발주 또는 입고입니다.")
    return kind


def _parse_day(value: str) -> date:
    text = (value or "").strip()
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        raise AppError("invalid_day", "날짜 형식이 올바르지 않습니다.") from None


@router.get("/po-sheet/lines")
def get_po_sheet_lines(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    require_buyer(authorization)
    rows = db.scalars(select(PoSheetLine).order_by(PoSheetLine.sort_order, PoSheetLine.id)).all()
    names = _item_names(db)
    changed = False
    for row in rows:
        master = _name_for_code(row.item_code, names, "")
        if master and master != (row.item_name or ""):
            row.item_name = master
            row.updated_at = datetime.utcnow()
            changed = True
    if changed:
        db.commit()
    return {"lines": [_line_public(row, names) for row in rows]}


@router.put("/po-sheet/lines")
def save_po_sheet_lines(
    body: PoLinesBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    if len(body.lines) > 2000 or len(body.delete_ids) > 2000:
        raise AppError("too_many", "한 번에 2000행까지만 저장할 수 있습니다.")
    names = _item_names(db)
    deleted = 0
    for line_id in body.delete_ids:
        row = db.get(PoSheetLine, int(line_id))
        if row is None:
            continue
        db.delete(row)
        deleted += 1
    db.flush()
    saved = 0
    for line in body.lines:
        vendor = _clip(line.vendor, 100)
        code = _clip(line.code, 40)
        name = _name_for_code(code, names, _clip(line.name, 120))
        if line.id:
            row = db.get(PoSheetLine, int(line.id))
            if row is None:
                raise AppError("not_found", "수정할 발주서 행을 찾을 수 없습니다.", 404)
            row.vendor = vendor
            row.item_code = code
            row.item_name = name
            row.sort_order = int(line.sort or 0)
            row.updated_at = datetime.utcnow()
        else:
            if not vendor and not code and not name:
                continue
            row = PoSheetLine(
                vendor=vendor,
                item_code=code,
                item_name=name,
                sort_order=int(line.sort or 0),
            )
            db.add(row)
        saved += 1
    audit = add_audit(
        db,
        user=user,
        action="수정",
        target="발주서",
        after=f"{saved}행",
        note="발주서 업체·품번·품명" + (f" · 삭제 {deleted}" if deleted else ""),
    )
    db.commit()
    db.refresh(audit)
    rows = db.scalars(select(PoSheetLine).order_by(PoSheetLine.sort_order, PoSheetLine.id)).all()
    return {"lines": [_line_public(row, names) for row in rows], "saved": saved, "deleted": deleted, "audit": audit_public(audit)}


@router.get("/po-sheet")
def get_po_sheet(
    month: str = Query(default=""),
    start: str = Query(default=""),
    end: str = Query(default=""),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    require_buyer(authorization)
    first, last = _range_bounds(start, end, month)
    rows = db.scalars(
        select(PoSheetEntry).where(PoSheetEntry.day >= first, PoSheetEntry.day <= last)
    ).all()
    return {
        "from": first.isoformat(),
        "to": last.isoformat(),
        "month": f"{first.year:04d}-{first.month:02d}",
        "cells": [
            {
                "code": row.item_code,
                "kind": row.kind or "발주",
                "day": row.day.isoformat(),
                "qty": float(row.qty or 0),
            }
            for row in rows
            if float(row.qty or 0) != 0
        ],
    }


@router.put("/po-sheet/cells")
def save_po_sheet_cells(
    body: PoCellsBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    if not body.cells:
        raise AppError("empty", "저장할 수량이 없습니다.")
    if len(body.cells) > 5000:
        raise AppError("too_many", "한 번에 5000칸까지만 저장할 수 있습니다.")
    saved = 0
    for cell in body.cells:
        code = _sheet_code(cell.code)
        kind = _sheet_kind(cell.kind)
        day = _parse_day(cell.day)
        qty = float(cell.qty or 0)
        if qty < 0:
            raise AppError("invalid_qty", "수량은 0 이상이어야 합니다.")
        row = db.scalar(
            select(PoSheetEntry).where(
                PoSheetEntry.item_code == code,
                PoSheetEntry.kind == kind,
                PoSheetEntry.day == day,
            )
        )
        if qty == 0:
            if row is not None:
                db.delete(row)
                saved += 1
            continue
        if row is None:
            db.add(PoSheetEntry(item_code=code, kind=kind, day=day, qty=qty))
        else:
            row.qty = qty
            row.updated_at = datetime.utcnow()
        saved += 1
    audit = add_audit(
        db,
        user=user,
        action="수정",
        target="발주서",
        after=f"{saved}칸",
        note="발주서 발주·입고 수량",
    )
    db.commit()
    db.refresh(audit)
    return {"saved": saved, "audit": audit_public(audit)}
