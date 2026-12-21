"""품목, 계약 단가, 발주, 이력을 데이터베이스에 둔다."""

import re
from datetime import date, datetime

from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Header, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.time import today_kst
from app.core.tokens import require_buyer, require_roles
from app.models.catalog import AuditLog, Item, ItemGroup, Order, OrderLine, OrderPdf, OrderReceipt, Price, PriceAttachment, PriceHistory
from app.models.psi import PsiEntry, PsiItem
from app.models.supplier import Supplier
from app.routers.suppliers import db_session, find_supplier
from app.services.audit import actor_name, add_audit, audit_public, caller, money_text
from app.services.uploads import attachment_path, save_price_attachment

router = APIRouter(tags=["trade"])
CODE_PATTERN = re.compile(r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$")
ITEM_GROUPS = ("일반구매", "치공구", "양산품")


class ItemGroupBody(BaseModel):
    name: str = ""


class ItemBody(BaseModel):
    code: str = ""
    name: str = ""
    spec: str = ""
    unit: str = ""
    group: str = ""
    department: str = ""
    division: str = ""
    use: str = "사용"


class PriceBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    code: str = ""
    vendor: str = ""
    price: int = 0
    starts: str = Field(default="", validation_alias="from")
    to: str = ""
    note: str = ""


class LineBody(BaseModel):
    code: str = ""
    name: str = ""
    spec: str = ""
    unit: str = ""
    qty: float = 0
    price: int = 0
    due: str = ""


class OrderBody(BaseModel):
    date: str = ""
    due: str = ""
    vendor: str = ""
    buyer: str = ""
    currency: str = "KRW"
    vat: str = "별도"
    note: str = ""
    lines: list[LineBody] = []


def scoped_supplier(db: Session, authorization: str | None) -> Supplier | None:
    identity = caller(authorization)
    if identity is None:
        return None
    if identity.get("role") != "supplier":
        return None
    try:
        supplier = find_supplier(db, identity["username"])
    except AppError as exc:
        if exc.code == "not_found":
            raise AppError("unauthorized", "로그인이 필요합니다.", 401) from exc
        raise
    if supplier.use_status != "사용":
        raise AppError("supplier_stopped", "사용 중지된 협력사입니다.", 403)
    return supplier


def require_trade_buyer(authorization: str | None) -> str:
    require_buyer(authorization)
    return actor_name(authorization)


def clean_code(value: str) -> str:
    code = value.strip().upper()
    if not code or len(code) > 20 or not CODE_PATTERN.fullmatch(code):
        raise AppError("invalid_code", "코드는 영문 대문자, 숫자, 하이픈만 20자 이내로 입력하세요.")
    return code


def clean_use(value: str) -> str:
    if value not in ("사용", "중지"):
        raise AppError("invalid_use", "사용 여부는 사용 또는 중지입니다.")
    return value


def parse_day(value: str, label: str, *, required: bool) -> date | None:
    text = (value or "").strip()
    if not text:
        if required:
            raise AppError("invalid_date", label + "을 입력하세요.")
        return None
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as exc:
        raise AppError("invalid_date", label + "을 입력하세요.") from exc
    if parsed.isoformat() != text:
        raise AppError("invalid_date", label + "을 입력하세요.")
    return parsed


def active_supplier(db: Session, name: str) -> Supplier:
    vendor = name.strip()
    row = db.scalar(select(Supplier).where(Supplier.name == vendor, Supplier.use_status == "사용"))
    if row is None:
        raise AppError("invalid_vendor", "사용 중인 협력사를 선택하세요.")
    return row


def find_item(db: Session, code: str) -> Item:
    row = db.scalar(select(Item).where(Item.code == clean_code(code)))
    if row is None:
        raise AppError("not_found", "품목을 찾을 수 없습니다.", 404)
    return row


def find_price(db: Session, doc_no: str) -> Price:
    row = db.scalar(select(Price).where(Price.doc_no == doc_no.strip()))
    if row is None:
        raise AppError("not_found", "계약단가를 찾을 수 없습니다.", 404)
    return row


def find_order(db: Session, doc_no: str) -> Order:
    row = db.scalar(select(Order).where(Order.doc_no == doc_no.strip()))
    if row is None:
        raise AppError("not_found", "발주를 찾을 수 없습니다.", 404)
    return row


def supplier_map(db: Session) -> dict[int, Supplier]:
    return {row.id: row for row in db.scalars(select(Supplier)).all()}


def item_map(db: Session) -> dict[int, Item]:
    return {row.id: row for row in db.scalars(select(Item)).all()}


def item_public(row: Item) -> dict[str, str]:
    return {
        "code": row.code,
        "name": row.name,
        "spec": row.spec or "",
        "unit": row.unit,
        "group": row.group_name,
        "department": row.department or "",
        "division": row.division or "",
        "use": row.use_status,
    }


def attachment_public(row: PriceAttachment | None) -> dict[str, str | int] | None:
    if row is None:
        return None
    return {
        "id": row.id,
        "name": row.original_name,
        "size": row.size_bytes,
        "by": row.uploaded_by,
    }


def history_public(rows: list[PriceHistory], attachments: dict[int, PriceAttachment] | None = None) -> list[dict]:
    linked = attachments or {}
    ordered = sorted(rows, key=lambda row: row.id, reverse=True)
    result = []
    for row in ordered:
        file = linked.get(row.id)
        after_amount = row.before_amount if row.entry_type == "반려" and row.before_amount is not None else row.after_amount
        result.append(
            {
                "date": row.entry_date.isoformat(),
                "type": row.entry_type,
                "before": "" if row.before_amount is None else row.before_amount,
                "after": "" if after_amount is None else after_amount,
                "by": row.actor,
                "note": row.note or "",
                "attachment": attachment_public(file),
            }
        )
    return result


def price_public(
    row: Price,
    item: Item,
    supplier: Supplier,
    histories: list[PriceHistory],
    *,
    attachment: PriceAttachment | None = None,
    history_attachments: dict[int, PriceAttachment] | None = None,
) -> dict:
    return {
        "id": row.doc_no,
        "code": item.code,
        "name": item.name,
        "spec": item.spec or "",
        "unit": item.unit,
        "vendor": supplier.name,
        "price": row.amount,
        "request": "" if row.request_amount is None else row.request_amount,
        "from": row.valid_from.isoformat(),
        "to": "" if row.valid_to is None else row.valid_to.isoformat(),
        "note": row.note or "",
        "status": row.status,
        "attachment": attachment_public(attachment),
        "history": history_public(histories, history_attachments),
    }


def line_public(row: OrderLine) -> dict:
    qty = row.qty
    if float(qty).is_integer():
        qty = int(qty)
    return {
        "code": row.item_code or "",
        "name": row.name or "",
        "spec": row.spec or "",
        "unit": row.unit or "",
        "qty": qty,
        "price": row.unit_price,
        "due": "" if row.due_date is None else row.due_date.isoformat(),
    }


def order_public(
    row: Order,
    supplier: Supplier,
    lines: list[OrderLine],
    *,
    has_pdf: bool = False,
    receipt: OrderReceipt | None = None,
) -> dict:
    ordered = sorted(lines, key=lambda line: line.line_no)
    return {
        "id": row.doc_no,
        "date": row.order_date.isoformat(),
        "due": row.due_date.isoformat(),
        "vendor": supplier.name,
        "vendorGroup": supplier.group_name or "",
        "buyer": row.buyer or "",
        "status": row.status,
        "currency": row.currency or "KRW",
        "vat": row.vat or "별도",
        "note": row.note or "",
        "hasPdf": has_pdf,
        "received": receipt is not None,
        "receivedDate": "" if receipt is None else receipt.received_date.isoformat(),
        "receivedBy": "" if receipt is None else (receipt.received_by or ""),
        "receivedAt": "" if receipt is None or receipt.received_at is None else receipt.received_at.isoformat(timespec="minutes"),
        "psiApplied": False if receipt is None else bool(receipt.psi_applied),
        "lines": [line_public(line) for line in ordered],
    }


def lines_for(db: Session, order_ids: list[int]) -> dict[int, list[OrderLine]]:
    grouped: dict[int, list[OrderLine]] = {order_id: [] for order_id in order_ids}
    if not order_ids:
        return grouped
    rows = db.scalars(select(OrderLine).where(OrderLine.order_id.in_(order_ids))).all()
    for row in rows:
        grouped.setdefault(row.order_id, []).append(row)
    return grouped


def histories_for(db: Session, price_ids: list[int]) -> dict[int, list[PriceHistory]]:
    grouped: dict[int, list[PriceHistory]] = {price_id: [] for price_id in price_ids}
    if not price_ids:
        return grouped
    rows = db.scalars(select(PriceHistory).where(PriceHistory.price_id.in_(price_ids))).all()
    for row in rows:
        grouped.setdefault(row.price_id, []).append(row)
    return grouped


def attachments_for(db: Session, price_ids: list[int]) -> dict[int, list[PriceAttachment]]:
    grouped: dict[int, list[PriceAttachment]] = {price_id: [] for price_id in price_ids}
    if not price_ids:
        return grouped
    rows = db.scalars(select(PriceAttachment).where(PriceAttachment.price_id.in_(price_ids))).all()
    for row in rows:
        grouped.setdefault(row.price_id, []).append(row)
    return grouped


def latest_request_attachment(rows: list[PriceAttachment]) -> PriceAttachment | None:
    linked = [row for row in rows if row.history_id is not None]
    if not linked:
        return None
    return max(linked, key=lambda row: row.id)


def history_attachment_map(rows: list[PriceAttachment]) -> dict[int, PriceAttachment]:
    mapped: dict[int, PriceAttachment] = {}
    for row in rows:
        if row.history_id is not None:
            mapped[row.history_id] = row
    return mapped


def traded_codes(db: Session, supplier: Supplier) -> set[str]:
    codes: set[str] = set()
    orders = db.scalars(
        select(Order).where(Order.supplier_id == supplier.id, Order.status != "작성")
    ).all()
    grouped = lines_for(db, [row.id for row in orders])
    for lines in grouped.values():
        for line in lines:
            if line.item_code:
                codes.add(line.item_code)
    prices = db.scalars(select(Price).where(Price.supplier_id == supplier.id)).all()
    items = item_map(db)
    for price in prices:
        item = items.get(price.item_id)
        if item is not None:
            codes.add(item.code)
    return codes


def envelope(record: dict, audit: AuditLog) -> dict:
    return {"record": record, "audit": audit_public(audit)}


def ensure_item_groups(db: Session) -> list[ItemGroup]:
    rows = list(db.scalars(select(ItemGroup).order_by(ItemGroup.sort_order.asc(), ItemGroup.id.asc())))
    existing = {row.name for row in rows}
    next_order = max((row.sort_order for row in rows), default=0)
    changed = False
    for name in ITEM_GROUPS:
        if name in existing:
            continue
        next_order += 1
        db.add(ItemGroup(name=name, sort_order=next_order))
        changed = True
    if changed:
        db.flush()
    return list(db.scalars(select(ItemGroup).order_by(ItemGroup.sort_order.asc(), ItemGroup.id.asc())))


def item_group_public(row: ItemGroup) -> dict:
    return {"id": row.id, "name": row.name}


def apply_item(db: Session, row: Item, body: ItemBody, *, code: str | None) -> None:
    name = body.name.strip()
    if not name or len(name) > 100:
        raise AppError("invalid_name", "품명을 입력하세요.")
    unit = body.unit.strip()
    group = body.group.strip()
    if not unit or len(unit) > 10:
        raise AppError("invalid_unit", "단위를 선택하세요.")
    allowed_groups = {item.name for item in ensure_item_groups(db)}
    if not group or group not in allowed_groups:
        raise AppError("invalid_group", "등록된 품목 분류를 선택하세요.")
    row.name = name
    row.spec = body.spec.strip()[:120]
    row.unit = unit
    row.group_name = group
    row.department = body.department.strip()[:40]
    row.division = body.division.strip()[:40]
    row.use_status = clean_use(body.use or "사용")
    if code is not None:
        row.code = code


def active_contract_amount(db: Session, supplier_id: int, item_code: str) -> tuple[Item, int] | None:
    code = item_code.strip().upper()
    if not code:
        return None
    item = db.scalar(select(Item).where(Item.code == code))
    if item is None:
        return None
    price = db.scalar(
        select(Price)
        .where(
            Price.item_id == item.id,
            Price.supplier_id == supplier_id,
            Price.status == "적용중",
        )
        .order_by(Price.id.desc())
    )
    if price is None:
        return None
    return item, int(price.amount)


def replace_lines(db: Session, order: Order, lines: list[LineBody]) -> None:
    existing = db.scalars(select(OrderLine).where(OrderLine.order_id == order.id)).all()
    for row in existing:
        db.delete(row)
    number = 1
    # 납기는 발주 헤더 납기일만 쓰고, 품목 행 단가는 적용중 계약단가만 쓴다.
    due = order.due_date
    for line in lines:
        code = line.code.strip().upper()
        if not code and not line.name.strip() and not line.qty:
            continue
        if not code:
            raise AppError("invalid_lines", "품목코드를 선택하세요.")
        contracted = active_contract_amount(db, order.supplier_id, code)
        if contracted is None:
            raise AppError("invalid_price", code + "는 해당 협력사 적용중 계약단가가 없습니다.")
        item, amount = contracted
        db.add(
            OrderLine(
                order_id=order.id,
                line_no=number,
                item_code=item.code[:20],
                name=(line.name.strip() or item.name)[:100],
                spec=(line.spec.strip() or (item.spec or ""))[:120],
                unit=(line.unit.strip() or item.unit)[:10],
                qty=float(line.qty or 0),
                unit_price=amount,
                due_date=due,
            )
        )
        number += 1


def apply_order(db: Session, row: Order, body: OrderBody) -> Supplier:
    supplier = active_supplier(db, body.vendor)
    start = parse_day(body.date, "발주일", required=True)
    due = parse_day(body.due, "납기일", required=True)
    assert start is not None and due is not None
    row.order_date = start
    row.due_date = due
    row.supplier_id = supplier.id
    row.buyer = (body.buyer or "김구매").strip()[:50]
    row.currency = (body.currency or "KRW").strip()[:10] or "KRW"
    row.vat = (body.vat or "별도").strip()[:10] or "별도"
    row.note = body.note.strip()[:200]
    return supplier


def next_order_no(db: Session) -> str:
    """작성일 기준 YYMMDD + 일별 연번 4자리. 예: 2611240001."""
    prefix = today_kst().strftime("%y%m%d")
    rows = db.scalars(select(Order.doc_no).where(Order.doc_no.like(prefix + "%"))).all()
    seq = 0
    for doc in rows:
        tail = doc[len(prefix) :]
        if len(doc) == 10 and doc.startswith(prefix) and tail.isdigit():
            seq = max(seq, int(tail))
    return prefix + f"{seq + 1:04d}"


def next_price_no(db: Session) -> str:
    rows = db.scalars(select(Price.doc_no)).all()
    seq = 0
    for doc in rows:
        digits = "".join(character for character in doc if character.isdigit())
        if digits:
            seq = max(seq, int(digits))
    return "PR-" + str(seq + 1)


def add_history(
    db: Session,
    price: Price,
    *,
    entry_type: str,
    before: int | None,
    after: int | None,
    actor: str,
    note: str = "",
) -> PriceHistory:
    row = PriceHistory(
        price_id=price.id,
        entry_date=today_kst(),
        entry_type=entry_type,
        before_amount=before,
        after_amount=after,
        actor=actor[:100],
        note=note.strip()[:200],
    )
    db.add(row)
    db.flush()
    return row


def published_order(db: Session, row: Order) -> dict:
    supplier = supplier_map(db)[row.supplier_id]
    lines = lines_for(db, [row.id]).get(row.id, [])
    has_pdf = db.scalar(select(OrderPdf.id).where(OrderPdf.order_id == row.id)) is not None
    receipt = db.scalar(select(OrderReceipt).where(OrderReceipt.order_id == row.id))
    return order_public(row, supplier, lines, has_pdf=has_pdf, receipt=receipt)


def published_price(db: Session, row: Price) -> dict:
    item = item_map(db)[row.item_id]
    supplier = supplier_map(db)[row.supplier_id]
    histories = histories_for(db, [row.id]).get(row.id, [])
    files = attachments_for(db, [row.id]).get(row.id, [])
    current = latest_request_attachment(files) if row.status in ("승인대기", "검토완료") else None
    return price_public(
        row,
        item,
        supplier,
        histories,
        attachment=current,
        history_attachments=history_attachment_map(files),
    )


@router.get("/items")
def list_items(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict[str, str]]:
    scope = scoped_supplier(db, authorization)
    rows = db.scalars(select(Item).order_by(Item.code)).all()
    if scope is not None:
        codes = traded_codes(db, scope)
        rows = [row for row in rows if row.code in codes]
    return [item_public(row) for row in rows]


@router.post("/items", status_code=201)
def create_item(
    body: ItemBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = require_trade_buyer(authorization)
    code = clean_code(body.code)
    if db.scalar(select(Item).where(Item.code == code)) is not None:
        raise AppError("duplicate_code", "이미 있는 품목코드입니다.", 409)
    row = Item(code=code, name="", spec="", unit="EA", group_name="일반구매", use_status="사용")
    apply_item(db, row, body, code=code)
    db.add(row)
    audit = add_audit(db, user=user, action="등록", target=row.code, after=row.name, note=row.spec)
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return envelope(item_public(row), audit)


@router.patch("/items/{code}")
def update_item(
    code: str,
    body: ItemBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = require_trade_buyer(authorization)
    row = find_item(db, code)
    before_use = row.use_status
    apply_item(db, row, body, code=None)
    if before_use != row.use_status:
        action = "사용중지" if row.use_status == "중지" else "사용재개"
        audit = add_audit(db, user=user, action=action, target=row.code, before=before_use, after=row.use_status)
    else:
        audit = add_audit(db, user=user, action="수정", target=row.code, after=row.name, note=row.spec)
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return envelope(item_public(row), audit)


@router.get("/item-groups")
def list_item_groups(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict]:
    require_buyer(authorization)
    rows = ensure_item_groups(db)
    db.commit()
    return [item_group_public(row) for row in rows]


@router.post("/item-groups", status_code=201)
def create_item_group(
    body: ItemGroupBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = require_trade_buyer(authorization)
    name = body.name.strip()
    if not name or len(name) > 20:
        raise AppError("invalid_group", "분류명은 1~20자로 입력하세요.")
    existing = ensure_item_groups(db)
    if any(row.name == name for row in existing):
        raise AppError("duplicate_group", "이미 있는 분류명입니다.", 409)
    next_order = max((row.sort_order for row in existing), default=0) + 1
    row = ItemGroup(name=name, sort_order=next_order)
    db.add(row)
    audit = add_audit(db, user=user, action="등록", target="품목분류", after=name)
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return envelope(item_group_public(row), audit)


@router.patch("/item-groups/{group_id}")
def update_item_group(
    group_id: int,
    body: ItemGroupBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = require_trade_buyer(authorization)
    ensure_item_groups(db)
    row = db.scalar(select(ItemGroup).where(ItemGroup.id == group_id))
    if row is None:
        raise AppError("not_found", "분류를 찾을 수 없습니다.", 404)
    name = body.name.strip()
    if not name or len(name) > 20:
        raise AppError("invalid_group", "분류명은 1~20자로 입력하세요.")
    if name != row.name:
        dup = db.scalar(select(ItemGroup).where(ItemGroup.name == name, ItemGroup.id != group_id))
        if dup is not None:
            raise AppError("duplicate_group", "이미 있는 분류명입니다.", 409)
    old_name = row.name
    row.name = name
    if old_name != name:
        items = list(db.scalars(select(Item).where(Item.group_name == old_name)))
        for item in items:
            item.group_name = name
    audit = add_audit(db, user=user, action="수정", target="품목분류", before=old_name, after=name)
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return envelope(item_group_public(row), audit)


@router.delete("/item-groups/{group_id}")
def delete_item_group(
    group_id: int,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = require_trade_buyer(authorization)
    all_rows = ensure_item_groups(db)
    row = next((item for item in all_rows if item.id == group_id), None)
    if row is None:
        raise AppError("not_found", "분류를 찾을 수 없습니다.", 404)
    if len(all_rows) <= 1:
        raise AppError("last_group", "분류는 최소 1개 이상 있어야 합니다.")
    in_use = db.scalar(select(Item).where(Item.group_name == row.name).limit(1))
    if in_use is not None:
        raise AppError("group_in_use", f"'{row.name}' 분류를 사용 중인 품목이 있어 삭제할 수 없습니다.", 409)
    old_name = row.name
    db.delete(row)
    audit = add_audit(db, user=user, action="삭제", target="품목분류", before=old_name)
    db.commit()
    db.refresh(audit)
    return envelope({"id": group_id, "name": old_name}, audit)


@router.get("/prices")
def list_prices(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict]:
    scope = scoped_supplier(db, authorization)
    rows = db.scalars(select(Price).order_by(Price.doc_no)).all()
    if scope is not None:
        rows = [row for row in rows if row.supplier_id == scope.id]
    items = item_map(db)
    suppliers = supplier_map(db)
    price_ids = [row.id for row in rows]
    histories = histories_for(db, price_ids)
    files = attachments_for(db, price_ids)
    result = []
    for row in rows:
        if row.item_id not in items or row.supplier_id not in suppliers:
            continue
        attached = files.get(row.id, [])
        current = latest_request_attachment(attached) if row.status in ("승인대기", "검토완료") else None
        result.append(
            price_public(
                row,
                items[row.item_id],
                suppliers[row.supplier_id],
                histories.get(row.id, []),
                attachment=current,
                history_attachments=history_attachment_map(attached),
            )
        )
    return result


@router.post("/prices", status_code=201)
def create_price(
    body: PriceBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = require_trade_buyer(authorization)
    item = find_item(db, body.code)
    if item.use_status != "사용":
        raise AppError("item_stopped", "사용 중인 품목만 계약단가를 등록할 수 있습니다.")
    supplier = active_supplier(db, body.vendor)
    if body.price <= 0:
        raise AppError("invalid_price", "계약단가는 1원 이상의 정수로 입력하세요.")
    start = parse_day(body.starts, "적용시작일", required=True)
    end = parse_day(body.to, "적용종료일", required=False)
    assert start is not None
    if end is not None and end < start:
        raise AppError("invalid_date", "적용종료일은 적용시작일 이후로 입력하세요.")
    row = Price(
        doc_no=next_price_no(db),
        item_id=item.id,
        supplier_id=supplier.id,
        amount=int(body.price),
        request_amount=None,
        valid_from=start,
        valid_to=end,
        note=body.note.strip()[:200],
        status="적용중",
    )
    db.add(row)
    db.flush()
    add_history(db, row, entry_type="등록", before=None, after=row.amount, actor=user, note=row.note)
    audit = add_audit(
        db,
        user=user,
        action="등록",
        target=item.code,
        after=money_text(row.amount),
        note=supplier.name,
    )
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return envelope(published_price(db, row), audit)


@router.post("/prices/{doc_no}/request")
async def request_price(
    doc_no: str,
    request: int = Form(...),
    file: UploadFile = File(...),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    identity = caller(authorization)
    row = find_price(db, doc_no)
    supplier = supplier_map(db)[row.supplier_id]
    if identity is not None:
        if identity.get("role") != "supplier":
            raise AppError("forbidden", "단가 변경요청은 협력사만 할 수 있습니다.", 403)
        if identity["username"].upper() != supplier.code.upper():
            raise AppError("forbidden", "자사 단가만 요청할 수 있습니다.", 403)
        user = supplier.name
    else:
        # 인증이 꺼진 로컬/테스트 환경에서만 구매 없이 요청을 허용한다.
        user = require_trade_buyer(authorization)
    if row.status != "적용중":
        raise AppError("invalid_status", "적용 중인 단가만 변경 요청할 수 있습니다.")
    if request <= 0 or request == row.amount:
        raise AppError("invalid_price", "현재단가와 다른 요청단가를 입력하세요.")
    original, stored, content_type, size_bytes = await save_price_attachment(file)
    row.request_amount = int(request)
    row.status = "승인대기"
    history = add_history(
        db,
        row,
        entry_type="변경요청",
        before=row.amount,
        after=row.request_amount,
        actor=user,
        note="공문 " + original,
    )
    db.add(
        PriceAttachment(
            price_id=row.id,
            history_id=history.id,
            original_name=original,
            stored_name=stored,
            content_type=content_type,
            size_bytes=size_bytes,
            uploaded_by=user[:100],
        )
    )
    audit = add_audit(
        db,
        user=user,
        action="변경요청",
        target=item_map(db)[row.item_id].code,
        before=money_text(row.amount),
        after=money_text(row.request_amount),
        note=original,
    )
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return envelope(published_price(db, row), audit)


@router.get("/prices/{doc_no}/attachments/{attachment_id}")
def download_price_attachment(
    doc_no: str,
    attachment_id: int,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> FileResponse:
    scope = scoped_supplier(db, authorization)
    row = find_price(db, doc_no)
    if scope is not None and row.supplier_id != scope.id:
        raise AppError("forbidden", "자사 단가 첨부만 받을 수 있습니다.", 403)
    if scope is None:
        require_buyer(authorization)
    attachment = db.scalar(
        select(PriceAttachment).where(
            PriceAttachment.id == attachment_id,
            PriceAttachment.price_id == row.id,
        )
    )
    if attachment is None:
        raise AppError("not_found", "첨부 파일을 찾을 수 없습니다.", 404)
    path = attachment_path(attachment.stored_name)
    return FileResponse(
        path,
        media_type=attachment.content_type or "application/octet-stream",
        filename=attachment.original_name,
    )


@router.post("/prices/{doc_no}/decide")
async def decide_price(
    doc_no: str,
    type: str = Form(...),
    file: UploadFile | None = File(None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    row = find_price(db, doc_no)
    if row.request_amount is None:
        raise AppError("invalid_status", "처리할 변경요청이 없습니다.")
    if type not in ("검토", "승인", "반려"):
        raise AppError("invalid_status", "검토, 승인 또는 반려만 처리할 수 있습니다.")
    before = row.amount
    after = row.request_amount
    if type == "검토":
        require_roles(authorization, "buyer")
        if row.status != "승인대기":
            raise AppError("invalid_status", "승인 대기 중인 단가만 검토할 수 있습니다.")
        user = actor_name(authorization)
        row.status = "검토완료"
        add_history(db, row, entry_type="검토", before=before, after=after, actor=user)
        audit = add_audit(
            db,
            user=user,
            action="검토",
            target=item_map(db)[row.item_id].code,
            before=money_text(before),
            after=money_text(after),
        )
        db.commit()
        db.refresh(row)
        db.refresh(audit)
        return envelope(published_price(db, row), audit)

    if type == "승인":
        identity = require_roles(authorization, "approver")
        if row.status != "검토완료":
            raise AppError("invalid_status", "검토 완료된 단가만 승인할 수 있습니다.")
        if file is None or not (file.filename or "").strip():
            raise AppError("invalid_file", "상부 결제 공문을 첨부하세요.")
        user = actor_name(authorization)
        if identity is not None:
            requester = latest_history_actor(db, row.id, "변경요청")
            if requester and requester == user:
                raise AppError("forbidden", "본인이 요청한 단가는 승인할 수 없습니다.", 403)
        original, stored, content_type, size_bytes = await save_price_attachment(file)
        row.amount = after
        row.request_amount = None
        row.status = "적용중"
        history = add_history(
            db,
            row,
            entry_type="승인",
            before=before,
            after=after,
            actor=user,
            note="결제 공문 " + original,
        )
        db.add(
            PriceAttachment(
                price_id=row.id,
                history_id=history.id,
                original_name=original,
                stored_name=stored,
                content_type=content_type,
                size_bytes=size_bytes,
                uploaded_by=user[:100],
            )
        )
        audit = add_audit(
            db,
            user=user,
            action="승인",
            target=item_map(db)[row.item_id].code,
            before=money_text(before),
            after=money_text(after),
            note=original,
        )
        db.commit()
        db.refresh(row)
        db.refresh(audit)
        return envelope(published_price(db, row), audit)

    # 반려는 승인자만, 검토완료 건만 처리한다. 담당은 검토만 한다.
    require_roles(authorization, "approver")
    if row.status != "검토완료":
        raise AppError("invalid_status", "검토 완료된 단가만 반려할 수 있습니다.")
    user = actor_name(authorization)
    rejected = after
    row.request_amount = None
    row.status = "적용중"
    # 반려는 단가를 바꾸지 않으므로 이전·이후 모두 현재 적용단가로 남긴다.
    add_history(
        db,
        row,
        entry_type="반려",
        before=before,
        after=before,
        actor=user,
        note="요청 " + money_text(rejected) + " 반려",
    )
    audit = add_audit(
        db,
        user=user,
        action="반려",
        target=item_map(db)[row.item_id].code,
        before=money_text(before),
        after=money_text(before),
        note="요청 " + money_text(rejected) + " 반려",
    )
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return envelope(published_price(db, row), audit)


def latest_history_actor(db: Session, price_id: int, entry_type: str) -> str:
    row = db.scalar(
        select(PriceHistory)
        .where(PriceHistory.price_id == price_id, PriceHistory.entry_type == entry_type)
        .order_by(PriceHistory.id.desc())
    )
    return (row.actor or "").strip() if row else ""


@router.get("/orders/next-no")
def peek_order_no(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    require_trade_buyer(authorization)
    return {"id": next_order_no(db)}


class ReceiveLineBody(BaseModel):
    code: str = ""
    qty: float = 0


class ReceiveOrderBody(BaseModel):
    receivedDate: str = ""
    lines: list[ReceiveLineBody] | None = None


def _normalize_order_doc_no(doc_no: str) -> str:
    clean = (doc_no or "").strip()
    if clean.upper().startswith("TS-"):
        clean = clean[3:].strip()
    return clean


@router.get("/orders")
def list_orders(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict]:
    scope = scoped_supplier(db, authorization)
    rows = db.scalars(select(Order).order_by(Order.doc_no.desc())).all()
    if scope is not None:
        rows = [row for row in rows if row.supplier_id == scope.id and row.status != "작성"]
    suppliers = supplier_map(db)
    order_ids = [row.id for row in rows]
    grouped = lines_for(db, order_ids)
    pdf_ids = set(db.scalars(select(OrderPdf.order_id).where(OrderPdf.order_id.in_(order_ids))).all()) if order_ids else set()
    receipts = (
        {r.order_id: r for r in db.scalars(select(OrderReceipt).where(OrderReceipt.order_id.in_(order_ids))).all()}
        if order_ids
        else {}
    )
    return [
        order_public(
            row,
            suppliers[row.supplier_id],
            grouped.get(row.id, []),
            has_pdf=row.id in pdf_ids,
            receipt=receipts.get(row.id),
        )
        for row in rows
        if row.supplier_id in suppliers
    ]


@router.get("/orders/{doc_no}")
def get_order_detail(
    doc_no: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    scope = scoped_supplier(db, authorization)
    key = _normalize_order_doc_no(doc_no)
    order = db.scalar(select(Order).where(Order.doc_no == key))
    if order is None:
        raise AppError("not_found", "발주서를 찾을 수 없습니다.", 404)
    if scope is not None and (order.supplier_id != scope.id or order.status == "작성"):
        raise AppError("forbidden", "접근 권한이 없습니다.", 403)
    return published_order(db, order)


def _execute_order_receive(
    db: Session,
    doc_no: str,
    body: ReceiveOrderBody | None,
    actor: str,
) -> dict:
    key = _normalize_order_doc_no(doc_no)
    order = db.scalar(select(Order).where(Order.doc_no == key))
    if order is None:
        raise AppError("not_found", "발주서를 찾을 수 없습니다.", 404)
    if order.status != "확정":
        raise AppError("invalid_status", "확정된 발주만 입고확인할 수 있습니다.", 409)
    existing = db.scalar(select(OrderReceipt).where(OrderReceipt.order_id == order.id))
    if existing is not None:
        raise AppError("already_received", "이미 입고확인된 발주입니다.", 409)

    raw_date = (body.receivedDate if body else "") or ""
    received_day = parse_day(raw_date, "입고일", required=True) if raw_date.strip() else date.today()
    supplier = db.get(Supplier, order.supplier_id)
    lines = lines_for(db, [order.id]).get(order.id, [])

    override_qty: dict[str, float] = {}
    if body and body.lines is not None:
        for item in body.lines:
            c = (item.code or "").strip()
            if c:
                override_qty[c] = max(0.0, float(item.qty or 0))

    psi_updated = 0
    is_yangsan = supplier is not None and (supplier.group_name or "").strip() == "양산품"
    if is_yangsan:
        for line in lines:
            code = (line.item_code or "").strip()
            if not code:
                continue
            qty_val = override_qty[code] if code in override_qty else float(line.qty or 0)
            if qty_val <= 0:
                continue
            psi_item = db.scalar(select(PsiItem).where(PsiItem.part_no == code).order_by(PsiItem.id.asc()))
            if psi_item is None:
                continue
            entry = db.scalar(
                select(PsiEntry).where(
                    PsiEntry.project == psi_item.project,
                    PsiEntry.part_no == psi_item.part_no,
                    PsiEntry.row_key == "inbound",
                    PsiEntry.day == received_day,
                )
            )
            if entry is None:
                db.add(
                    PsiEntry(
                        project=psi_item.project,
                        part_no=psi_item.part_no,
                        row_key="inbound",
                        day=received_day,
                        qty=qty_val,
                    )
                )
            else:
                entry.qty = float(entry.qty or 0) + qty_val
            psi_updated += 1

    db.add(
        OrderReceipt(
            order_id=order.id,
            received_date=received_day,
            received_by=actor,
            psi_applied=psi_updated > 0,
        )
    )
    note = f"입고일 {received_day.isoformat()}" + (f" · PSI 입고 {psi_updated}건 반영" if psi_updated else "")
    audit = add_audit(db, user=actor, action="입고확인", target=order.doc_no, before=order.status, after="입고완료", note=note)
    db.commit()
    db.refresh(audit)
    result = envelope(published_order(db, order), audit)
    result["psiUpdated"] = psi_updated
    return result


@router.post("/orders/{doc_no}/receive")
def receive_order(
    doc_no: str,
    body: ReceiveOrderBody | None = None,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    actor = require_trade_buyer(authorization)
    return _execute_order_receive(db, doc_no, body, actor)


@router.get("/public/orders/{doc_no}")
def get_public_order_detail(
    doc_no: str,
    db: Session = Depends(db_session),
) -> dict:
    key = _normalize_order_doc_no(doc_no)
    order = db.scalar(select(Order).where(Order.doc_no == key))
    if order is None or order.status == "작성":
        raise AppError("not_found", "발주서를 찾을 수 없습니다.", 404)
    return published_order(db, order)


@router.post("/public/orders/{doc_no}/receive")
def receive_public_order(
    doc_no: str,
    body: ReceiveOrderBody | None = None,
    db: Session = Depends(db_session),
) -> dict:
    return _execute_order_receive(db, doc_no, body, "모바일QR")


@router.get("/orders/{doc_no}/pdf")
def get_order_pdf(
    doc_no: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> Response:
    scope = scoped_supplier(db, authorization)
    order = db.scalar(select(Order).where(Order.doc_no == doc_no.strip()))
    if order is None:
        raise AppError("not_found", "발주서를 찾을 수 없습니다.", 404)
    if scope is not None and (order.supplier_id != scope.id or order.status == "작성"):
        raise AppError("forbidden", "접근 권한이 없습니다.", 403)
    pdf_row = db.scalar(select(OrderPdf).where(OrderPdf.order_id == order.id))
    if pdf_row is None:
        raise AppError("pdf_not_found", "발송된 발주서 PDF가 없습니다.", 404)
    fname = pdf_row.filename or f"구매발주서_{order.doc_no}.pdf"
    encoded = quote(fname)
    return Response(
        content=pdf_row.pdf_data,
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=\"po_{order.doc_no}.pdf\"; filename*=UTF-8''{encoded}"},
    )


@router.post("/orders", status_code=201)
def create_order(
    body: OrderBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    require_trade_buyer(authorization)
    row = Order(
        doc_no=next_order_no(db),
        order_date=today_kst(),
        due_date=today_kst(),
        supplier_id=0,
        buyer="",
        status="작성",
        currency="KRW",
        vat="별도",
        note="",
    )
    supplier = apply_order(db, row, body)
    db.add(row)
    db.flush()
    replace_lines(db, row, body.lines)
    db.commit()
    db.refresh(row)
    return {"record": published_order(db, row), "audit": None, "vendorId": supplier.id}


@router.patch("/orders/{doc_no}")
def update_order(
    doc_no: str,
    body: OrderBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    require_trade_buyer(authorization)
    row = find_order(db, doc_no)
    if row.status != "작성":
        raise AppError("invalid_status", "작성 중인 발주만 저장할 수 있습니다.")
    apply_order(db, row, body)
    replace_lines(db, row, body.lines)
    db.commit()
    db.refresh(row)
    return {"record": published_order(db, row), "audit": None}


@router.post("/orders/{doc_no}/confirm")
def confirm_order(
    doc_no: str,
    body: OrderBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = require_trade_buyer(authorization)
    row = find_order(db, doc_no)
    if row.status != "작성":
        raise AppError("invalid_status", "작성 중인 발주만 확정할 수 있습니다.")
    apply_order(db, row, body)
    replace_lines(db, row, body.lines)
    db.flush()
    lines = db.scalars(select(OrderLine).where(OrderLine.order_id == row.id)).all()
    if not any(line.item_code and line.qty and line.qty > 0 for line in lines):
        raise AppError("invalid_lines", "품목코드와 수량이 있는 행이 없습니다.")
    row.status = "확정"
    audit = add_audit(db, user=user, action="확정", target=row.doc_no, before="작성", after="확정")
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return envelope(published_order(db, row), audit)


@router.post("/orders/{doc_no}/cancel")
def cancel_order(
    doc_no: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = require_trade_buyer(authorization)
    row = find_order(db, doc_no)
    if row.status != "확정":
        raise AppError("invalid_status", "확정된 발주만 취소할 수 있습니다.")
    row.status = "취소"
    audit = add_audit(db, user=user, action="취소", target=row.doc_no, before="확정", after="취소")
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return envelope(published_order(db, row), audit)


@router.delete("/orders/{doc_no}")
def delete_order(
    doc_no: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = require_trade_buyer(authorization)
    row = find_order(db, doc_no)
    if row.status != "작성":
        raise AppError("invalid_status", "작성 중인 발주만 삭제할 수 있습니다.")
    target = row.doc_no
    audit = add_audit(db, user=user, action="삭제", target=target, before="작성", after="")
    db.delete(row)
    db.commit()
    db.refresh(audit)
    return {"record": None, "audit": audit_public(audit)}


PRICE_AUDIT_ACTIONS = ("변경요청", "검토", "승인", "반려")
PRICE_AMOUNT_TEXT = re.compile(r"\d{1,3}(?:,\d{3})*")


def is_price_audit(row: AuditLog) -> bool:
    """단가 관련 이력: 변경요청·검토·승인·반려, 또는 금액이 들어간 등록(단가 등록·일괄 등록)."""
    if row.action in PRICE_AUDIT_ACTIONS:
        return True
    return row.action == "등록" and bool(PRICE_AMOUNT_TEXT.fullmatch(row.after_text or ""))


@router.get("/audit")
def list_audit(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict[str, str]]:
    scope = scoped_supplier(db, authorization)
    rows = [
        row
        for row in db.scalars(
            select(AuditLog)
            .where(AuditLog.action.in_(PRICE_AUDIT_ACTIONS + ("등록",)))
            .order_by(AuditLog.id.desc())
        ).all()
        if is_price_audit(row)
    ]
    if scope is None:
        return [audit_public(row) for row in rows]
    order_ids = [
        row.doc_no
        for row in db.scalars(select(Order).where(Order.supplier_id == scope.id, Order.status != "작성")).all()
    ]
    codes = traded_codes(db, scope)
    visible = []
    for row in rows:
        if row.user_name == scope.name or row.target in order_ids or row.target in codes:
            visible.append(audit_public(row))
    return visible
