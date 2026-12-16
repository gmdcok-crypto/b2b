"""발주서 일별 발주수량.

행(협력사·품번·품명)은 품목과 계약단가에서 만들고, 여기에는 수량만 저장한다.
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
from app.models.po_sheet import PoSheetEntry
from app.routers.suppliers import db_session
from app.routers.trade import clean_code
from app.services.audit import actor_name, add_audit, audit_public

router = APIRouter(tags=["po-sheet"])


class PoCellBody(BaseModel):
    code: str = ""
    day: str = ""
    qty: float = 0


class PoCellsBody(BaseModel):
    cells: list[PoCellBody] = Field(default_factory=list)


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


def _parse_day(value: str) -> date:
    text = (value or "").strip()
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        raise AppError("invalid_day", "날짜 형식이 올바르지 않습니다.") from None


@router.get("/po-sheet")
def get_po_sheet(
    month: str = Query(default=""),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    require_buyer(authorization)
    start, end = _month_bounds(month)
    rows = db.scalars(
        select(PoSheetEntry).where(PoSheetEntry.day >= start, PoSheetEntry.day <= end)
    ).all()
    return {
        "month": f"{start.year:04d}-{start.month:02d}",
        "cells": [
            {"code": row.item_code, "day": row.day.isoformat(), "qty": float(row.qty or 0)}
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
    codes = {clean_code(cell.code) for cell in body.cells if clean_code(cell.code)}
    found = set(db.scalars(select(Item.code).where(Item.code.in_(codes))).all()) if codes else set()
    saved = 0
    for cell in body.cells:
        code = clean_code(cell.code)
        if not code or code not in found:
            raise AppError("invalid_cell", "품목 마스터에 있는 품번만 발주할 수 있습니다.")
        day = _parse_day(cell.day)
        qty = float(cell.qty or 0)
        if qty < 0:
            raise AppError("invalid_qty", "발주 수량은 0 이상이어야 합니다.")
        row = db.scalar(select(PoSheetEntry).where(PoSheetEntry.item_code == code, PoSheetEntry.day == day))
        if qty == 0:
            if row is not None:
                db.delete(row)
                saved += 1
            continue
        if row is None:
            db.add(PoSheetEntry(item_code=code, day=day, qty=qty))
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
        note="발주서 발주수량",
    )
    db.commit()
    db.refresh(audit)
    return {"saved": saved, "audit": audit_public(audit)}
