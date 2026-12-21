"""발주서 품목 행과 일별 발주·입고 수량.

업체·품번·품명은 발주품목에서 고치고, 발주서 표는 그 행으로 월별 수량을 입력한다.
"""

from __future__ import annotations

import base64
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.tokens import require_buyer
from app.models.catalog import Item, Order, OrderLine, OrderPdf, Price
from app.models.po_sheet import PoNumber, PoSheetEntry, PoSheetLine, PoVendor
from app.models.supplier import Supplier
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


class PoVendorBody(BaseModel):
    id: int | None = None
    code: str = ""
    name: str = ""
    sort: int = 0


class PoVendorsBody(BaseModel):
    vendors: list[PoVendorBody] = Field(default_factory=list)
    delete_ids: list[int] = Field(default_factory=list)


class PoNumbersBody(BaseModel):
    issued_on: str = ""
    start: str = ""
    end: str = ""
    vendors: list[str] = Field(default_factory=list)


class PoSendPdfBody(BaseModel):
    vendor: str = ""
    filename: str = ""
    data_base64: str = ""


class PoSendBody(PoNumbersBody):
    pdfs: list[PoSendPdfBody] = Field(default_factory=list)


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


def _supplier_by_code(db: Session, code: str) -> Supplier:
    key = _clip(code, 20).upper()
    if not key:
        raise AppError("invalid_vendor", "협력사를 선택하세요.")
    row = db.scalar(select(Supplier).where(Supplier.code == key))
    if row is None or row.use_status != "사용":
        raise AppError("unknown_vendor", "사용 중인 협력사에서 선택하세요.")
    return row


def _supplier_index(db: Session) -> tuple[dict[int, Supplier], dict[str, Supplier], dict[str, Supplier]]:
    by_id: dict[int, Supplier] = {}
    by_code: dict[str, Supplier] = {}
    by_name: dict[str, Supplier] = {}
    for row in db.scalars(select(Supplier)).all():
        by_id[row.id] = row
        code = (row.code or "").strip().upper()
        name = (row.name or "").strip()
        if code:
            by_code[code] = row
        if name:
            by_name[name] = row
    return by_id, by_code, by_name


def _supplier_for_vendor(
    row: PoVendor,
    by_id: dict[int, Supplier],
    by_code: dict[str, Supplier],
    by_name: dict[str, Supplier],
) -> Supplier | None:
    if row.supplier_id and row.supplier_id in by_id:
        return by_id[row.supplier_id]
    code = (row.code or "").strip().upper()
    if code and code in by_code:
        return by_code[code]
    return by_name.get((row.name or "").strip())


def _follow_supplier(db: Session, row: PoVendor, supplier: Supplier) -> None:
    """저장된 코드·업체명을 협력사 마스터 값으로 맞춘다."""
    row.supplier_id = supplier.id
    row.code = supplier.code or ""
    new_name = (supplier.name or "").strip()
    old_name = (row.name or "").strip()
    if not new_name or new_name == old_name:
        return
    taken = db.scalar(select(PoVendor.id).where(PoVendor.name == new_name, PoVendor.id != row.id))
    if taken is not None:
        return
    row.name = new_name
    if not old_name:
        return
    db.execute(update(PoSheetLine).where(PoSheetLine.vendor == old_name).values(vendor=new_name))
    db.execute(update(PoNumber).where(PoNumber.vendor == old_name).values(vendor=new_name))


def _vendor_public(row: PoVendor, supplier: Supplier | None) -> dict:
    if supplier is not None:
        return {"id": row.id, "code": supplier.code or "", "name": supplier.name or ""}
    return {"id": row.id, "code": "", "name": row.name or ""}


def save_po_vendors(db: Session, payloads: list[PoVendorBody], delete_ids: list[int]) -> list[PoVendor]:
    """협력사에 있는 업체를 발주에 넣는다. 코드와 업체명은 협력사 값을 그대로 저장한다."""
    for vendor_id in delete_ids:
        row = db.get(PoVendor, int(vendor_id))
        if row is None:
            continue
        db.execute(delete(PoSheetLine).where(PoSheetLine.vendor == row.name))
        db.delete(row)
    db.flush()
    by_id, by_code, by_name = _supplier_index(db)
    for index, item in enumerate(payloads):
        code = _clip(item.code, 20).upper()
        if item.id:
            row = db.get(PoVendor, int(item.id))
            if row is None:
                raise AppError("not_found", "수정할 발주업체를 찾을 수 없습니다.", 404)
            supplier = _supplier_for_vendor(row, by_id, by_code, by_name)
            if code and supplier is not None and code != (supplier.code or "").upper():
                raise AppError("invalid_vendor", "등록된 발주업체는 다른 협력사로 바꿀 수 없습니다.")
            if supplier is None and code:
                supplier = _supplier_by_code(db, code)
            if supplier is not None:
                _follow_supplier(db, row, supplier)
            row.sort_order = int(item.sort or index + 1)
            row.updated_at = datetime.utcnow()
        else:
            if not code:
                if _clip(item.name, 100):
                    raise AppError("invalid_vendor", "협력사를 선택하세요.")
                continue
            supplier = _supplier_by_code(db, code)
            taken = db.scalar(
                select(PoVendor.id).where(
                    or_(
                        PoVendor.supplier_id == supplier.id,
                        PoVendor.code == supplier.code,
                        PoVendor.name == supplier.name,
                    )
                )
            )
            if taken is not None:
                raise AppError("duplicate_vendor", "이미 있는 발주업체입니다.")
            db.add(
                PoVendor(
                    supplier_id=supplier.id,
                    code=supplier.code,
                    name=supplier.name,
                    sort_order=int(item.sort or index + 1),
                )
            )
    db.flush()
    rows = list(db.scalars(select(PoVendor).order_by(PoVendor.sort_order, PoVendor.id)).all())
    by_id, by_code, by_name = _supplier_index(db)
    for row in rows:
        supplier = _supplier_for_vendor(row, by_id, by_code, by_name)
        if supplier is not None:
            _follow_supplier(db, row, supplier)
    db.flush()
    return rows


@router.get("/po-sheet/vendors")
def get_po_vendors(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    require_buyer(authorization)
    rows = list(db.scalars(select(PoVendor).order_by(PoVendor.sort_order, PoVendor.id)).all())
    by_id, by_code, by_name = _supplier_index(db)
    changed = False
    linked: list[tuple[PoVendor, Supplier | None]] = []
    for row in rows:
        supplier = _supplier_for_vendor(row, by_id, by_code, by_name)
        before = (row.supplier_id, row.code, row.name)
        if supplier is not None:
            _follow_supplier(db, row, supplier)
        if (row.supplier_id, row.code, row.name) != before:
            changed = True
        linked.append((row, supplier))
    if changed:
        db.commit()
    return {"vendors": [_vendor_public(row, supplier) for row, supplier in linked]}


@router.put("/po-sheet/vendors")
def put_po_vendors(
    body: PoVendorsBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    if len(body.vendors) > 500 or len(body.delete_ids) > 500:
        raise AppError("too_many", "한 번에 500개 업체까지만 저장할 수 있습니다.")
    rows = save_po_vendors(db, body.vendors, body.delete_ids)
    by_id, by_code, by_name = _supplier_index(db)
    audit = add_audit(
        db,
        user=user,
        action="수정",
        target="발주업체",
        after=f"{len(rows)}곳",
        note="발주업체",
    )
    db.commit()
    db.refresh(audit)
    return {
        "vendors": [_vendor_public(row, _supplier_for_vendor(row, by_id, by_code, by_name)) for row in rows],
        "audit": audit_public(audit),
    }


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


def format_po_number(issued: date, seq: int) -> str:
    return f"{issued:%Y%m%d}{seq:03d}"


def lookup_po_numbers(db: Session, issued: date, start: date, end: date, vendors: list[str]) -> list[dict]:
    """이미 발급된 발주번호만 돌려준다. 없는 업체는 새로 만들지 않는다."""
    found: list[dict] = []
    seen: list[str] = []
    for raw in vendors:
        vendor = _clip(raw, 100)
        if vendor in seen:
            continue
        seen.append(vendor)
        existing = db.scalar(
            select(PoNumber).where(
                PoNumber.issued_on == issued,
                PoNumber.vendor == vendor,
                PoNumber.period_from == start,
                PoNumber.period_to == end,
            )
        )
        if existing is not None:
            found.append({"vendor": vendor, "number": existing.number})
    return found


def assign_po_numbers(db: Session, issued: date, start: date, end: date, vendors: list[str]) -> list[dict]:
    """같은 발주일·업체·기간은 같은 번호를 다시 주고, 없으면 그날 다음 일련번호를 매긴다."""
    assigned: list[dict] = []
    seen: list[str] = []
    for raw in vendors:
        vendor = _clip(raw, 100)
        if vendor in seen:
            continue
        seen.append(vendor)
        number, created = _one_po_number(db, issued, start, end, vendor)
        assigned.append({"vendor": vendor, "number": number, "created": created})
    return assigned


def _one_po_number(db: Session, issued: date, start: date, end: date, vendor: str) -> tuple[str, bool]:
    for _attempt in range(5):
        existing = db.scalar(
            select(PoNumber).where(
                PoNumber.issued_on == issued,
                PoNumber.vendor == vendor,
                PoNumber.period_from == start,
                PoNumber.period_to == end,
            )
        )
        if existing is not None:
            return existing.number, False
        current = db.scalar(select(func.max(PoNumber.seq)).where(PoNumber.issued_on == issued))
        seq = int(current or 0) + 1
        if seq > 999:
            raise AppError("po_number_full", "하루 발주번호는 999번까지입니다.")
        row = PoNumber(
            issued_on=issued,
            seq=seq,
            vendor=vendor,
            period_from=start,
            period_to=end,
            number=format_po_number(issued, seq),
        )
        try:
            with db.begin_nested():
                db.add(row)
                db.flush()
            return row.number, True
        except IntegrityError:
            db.expunge(row)
    raise AppError("po_number_conflict", "발주번호를 만들지 못했습니다. 다시 시도해 주세요.")


@router.get("/po-sheet/numbers")
def get_po_numbers(
    issued_on: str = Query(default=""),
    start: str = Query(default=""),
    end: str = Query(default=""),
    vendor: list[str] = Query(default_factory=list),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    require_buyer(authorization)
    if len(vendor) > 200:
        raise AppError("too_many", "한 번에 200개 업체까지만 조회할 수 있습니다.")
    issued = _parse_day(issued_on)
    first = _parse_day(start)
    last = _parse_day(end)
    if last < first:
        raise AppError("invalid_range", "종료일은 시작일 이후여야 합니다.")
    return {"numbers": lookup_po_numbers(db, issued, first, last, vendor)}


@router.post("/po-sheet/numbers")
def issue_po_numbers(
    body: PoNumbersBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    if len(body.vendors) > 200:
        raise AppError("too_many", "한 번에 200개 업체까지만 발주번호를 만들 수 있습니다.")
    issued = _parse_day(body.issued_on)
    start = _parse_day(body.start)
    end = _parse_day(body.end)
    if end < start:
        raise AppError("invalid_range", "종료일은 시작일 이후여야 합니다.")
    assigned = assign_po_numbers(db, issued, start, end, body.vendors)
    created = [row["number"] for row in assigned if row["created"]]
    if created:
        add_audit(
            db,
            user=user,
            action="등록",
            target="발주번호",
            after=", ".join(created),
            note="발주서 발주번호",
        )
    db.commit()
    return {"numbers": [{"vendor": row["vendor"], "number": row["number"]} for row in assigned]}


@router.post("/po-sheet/send")
def send_po_sheet(
    body: PoSendBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    if len(body.vendors) > 200:
        raise AppError("too_many", "한 번에 200개 업체까지만 발송할 수 있습니다.")
    issued = _parse_day(body.issued_on)
    start = _parse_day(body.start)
    end = _parse_day(body.end)
    if end < start:
        raise AppError("invalid_range", "종료일은 시작일 이후여야 합니다.")

    requested = []
    seen_req: set[str] = set()
    for raw in body.vendors:
        name = _clip(raw, 100)
        if name and name not in seen_req:
            seen_req.add(name)
            requested.append(name)

    line_rows = db.scalars(select(PoSheetLine).order_by(PoSheetLine.sort_order, PoSheetLine.id)).all()
    if requested:
        line_rows = [row for row in line_rows if _clip(row.vendor, 100) in seen_req]

    entry_rows = db.scalars(
        select(PoSheetEntry).where(
            PoSheetEntry.kind == "발주",
            PoSheetEntry.day >= start,
            PoSheetEntry.day <= end,
            PoSheetEntry.qty > 0,
        )
    ).all()
    qty_by_code: dict[str, float] = {}
    for entry in entry_rows:
        code = _sheet_code(entry.item_code)
        if code:
            qty_by_code[code] = qty_by_code.get(code, 0.0) + float(entry.qty or 0)

    vendor_lines: dict[str, list[tuple[PoSheetLine, float]]] = {}
    vendor_order: list[str] = []
    for row in line_rows:
        vname = _clip(row.vendor, 100)
        code = _sheet_code(row.item_code)
        total = qty_by_code.get(code, 0.0)
        if not vname or not code or total <= 0:
            continue
        if vname not in vendor_lines:
            vendor_lines[vname] = []
            vendor_order.append(vname)
        vendor_lines[vname].append((row, total))

    if not vendor_order:
        raise AppError("empty_send", "발송할 발주 수량이 없습니다.")

    by_id, by_code, by_name = _supplier_index(db)
    po_vendors = db.scalars(select(PoVendor)).all()
    pv_by_name = {_clip(pv.name, 100): pv for pv in po_vendors}
    suppliers_for_vendor: dict[str, Supplier] = {}
    for vname in vendor_order:
        pv = pv_by_name.get(vname)
        sup = _supplier_for_vendor(pv, by_id, by_code, by_name) if pv else by_name.get(vname)
        if sup is None:
            raise AppError("unknown_supplier", f"{vname} 협력사를 찾을 수 없습니다.")
        suppliers_for_vendor[vname] = sup

    assigned = assign_po_numbers(db, issued, start, end, vendor_order)
    number_by_vendor = {row["vendor"]: row["number"] for row in assigned}

    items_by_code = {
        (row.code or "").strip().upper(): row
        for row in db.scalars(select(Item)).all()
        if (row.code or "").strip()
    }
    price_by_pair: dict[tuple[int, int], int] = {}
    for price in db.scalars(select(Price).where(Price.status == "적용중").order_by(Price.id.asc())).all():
        price_by_pair[(price.supplier_id, price.item_id)] = int(price.amount or 0)

    pdf_by_vendor: dict[str, tuple[str, bytes]] = {}
    for item_pdf in body.pdfs:
        vkey = _clip(item_pdf.vendor, 100)
        raw_b64 = (item_pdf.data_base64 or "").strip()
        if not vkey or not raw_b64:
            continue
        if "," in raw_b64 and raw_b64.startswith("data:"):
            raw_b64 = raw_b64.split(",", 1)[1]
        try:
            raw_bytes = base64.b64decode(raw_b64, validate=True)
        except Exception:
            raise AppError("invalid_pdf", f"{vkey} PDF 데이터가 올바르지 않습니다.") from None
        if len(raw_bytes) > 15 * 1024 * 1024:
            raise AppError("pdf_too_large", f"{vkey} PDF 파일 크기가 너무 큽니다.")
        fname = _clip(item_pdf.filename or f"구매발주서_{vkey}.pdf", 200)
        pdf_by_vendor[vkey] = (fname, raw_bytes)

    note_text = _clip(f"{start.isoformat()} ~ {end.isoformat()} 구매발주서", 200)
    sent: list[dict] = []
    now = datetime.utcnow()
    for vname in vendor_order:
        doc_no = number_by_vendor[vname]
        sup = suppliers_for_vendor[vname]
        order = db.scalar(select(Order).where(Order.doc_no == doc_no))
        if order is None:
            order = Order(
                doc_no=doc_no,
                order_date=issued,
                due_date=end,
                supplier_id=sup.id,
                buyer=_clip(user, 50),
                status="확정",
                currency="KRW",
                vat="별도",
                note=note_text,
            )
            db.add(order)
            db.flush()
        else:
            order.order_date = issued
            order.due_date = end
            order.supplier_id = sup.id
            order.buyer = _clip(user, 50)
            order.status = "확정"
            order.note = note_text
            order.updated_at = now
            db.execute(delete(OrderLine).where(OrderLine.order_id == order.id))

        line_no = 1
        for line, total in vendor_lines[vname]:
            code = _sheet_code(line.item_code)
            item = items_by_code.get(code)
            unit_price = price_by_pair.get((sup.id, item.id), 0) if item else 0
            db.add(
                OrderLine(
                    order_id=order.id,
                    line_no=line_no,
                    item_code=_clip(code, 20),
                    name=_clip((item.name if item else line.item_name) or code, 100),
                    spec=_clip((item.spec if item else "") or "", 120),
                    unit=_clip((item.unit if item else "EA") or "EA", 10),
                    qty=total,
                    unit_price=unit_price,
                    due_date=end,
                )
            )
            line_no += 1
        pdf_entry = pdf_by_vendor.get(vname)
        if pdf_entry is not None:
            fname, raw_bytes = pdf_entry
            existing_pdf = db.scalar(select(OrderPdf).where(OrderPdf.order_id == order.id))
            if existing_pdf is None:
                db.add(OrderPdf(order_id=order.id, filename=fname, pdf_data=raw_bytes))
            else:
                existing_pdf.filename = fname
                existing_pdf.pdf_data = raw_bytes
                existing_pdf.updated_at = now
        else:
            # PDF 없이 보내는 업체는 이전 PDF를 지워서 발주 양식만 보이게 한다.
            db.execute(delete(OrderPdf).where(OrderPdf.order_id == order.id))
        sent.append({"vendor": vname, "number": doc_no, "lines": line_no - 1, "hasPdf": pdf_entry is not None})

    add_audit(
        db,
        user=user,
        action="발송",
        target="발주서",
        after=", ".join(row["number"] for row in sent),
        note=f"{len(sent)}개 업체 발주서 발송",
    )
    db.commit()
    return {
        "sent": sent,
        "numbers": [{"vendor": row["vendor"], "number": row["number"]} for row in assigned],
    }
