"""영업 입고처 API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.tokens import require_buyer
from app.models.product import Company
from app.models.sales import ReceivingLocation
from app.routers.products import ensure_companies, find_company
from app.routers.suppliers import db_session
from app.routers.trade import clean_use
from app.services.audit import actor_name, add_audit, audit_public

router = APIRouter(tags=["sales"])


class ReceivingLocationBody(BaseModel):
    code: str = ""
    address: str = ""
    company: str = ""
    loc_type: str = "Ship To"
    note: str = ""
    use: str = "사용"


def location_public(row: ReceivingLocation, company: Company | None) -> dict:
    return {
        "code": row.code,
        "address": row.address or "",
        "company": company.name if company else "",
        "companyCode": company.code if company else "",
        "loc_type": row.loc_type or "Ship To",
        "note": row.note or "",
        "use": row.use_status,
    }


def clean_location_code(value: str) -> str:
    code = (value or "").strip().upper()
    if not code or len(code) > 40:
        raise AppError("invalid_code", "입고처 코드는 40자 이내로 입력하세요.")
    return code


def find_location(db: Session, code: str) -> ReceivingLocation:
    row = db.scalar(select(ReceivingLocation).where(ReceivingLocation.code == clean_location_code(code)))
    if row is None:
        raise AppError("not_found", "입고처를 찾을 수 없습니다.", 404)
    return row


def apply_location(db: Session, row: ReceivingLocation, body: ReceivingLocationBody, *, code: str | None) -> Company | None:
    address = body.address.strip()
    if not address:
        raise AppError("invalid_address", "주소를 입력하세요.")
    company_text = body.company.strip() or "GMS"
    company = find_company(db, company_text)
    row.company_id = company.id
    row.address = address[:200]
    row.loc_type = (body.loc_type or "Ship To").strip()[:40] or "Ship To"
    row.note = body.note.strip()[:200]
    row.use_status = clean_use(body.use or "사용")
    if code is not None:
        row.code = code
    return company


def published_location(db: Session, row: ReceivingLocation) -> dict:
    company = db.get(Company, row.company_id) if row.company_id else None
    return location_public(row, company)


@router.get("/receiving-locations")
def list_receiving_locations(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict]:
    require_buyer(authorization)
    ensure_companies(db)
    companies = {row.id: row for row in db.scalars(select(Company)).all()}
    rows = db.scalars(select(ReceivingLocation).order_by(ReceivingLocation.code.asc())).all()
    return [location_public(row, companies.get(row.company_id) if row.company_id else None) for row in rows]


@router.post("/receiving-locations", status_code=201)
def create_receiving_location(
    body: ReceivingLocationBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    ensure_companies(db)
    code = clean_location_code(body.code)
    if db.scalar(select(ReceivingLocation).where(ReceivingLocation.code == code)):
        raise AppError("duplicate", "이미 있는 입고처 코드입니다.", 409)
    row = ReceivingLocation(code=code, address="", use_status="사용")
    apply_location(db, row, body, code=code)
    db.add(row)
    audit = add_audit(db, user=user, action="등록", target=code, after=row.address, note="입고처")
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return {"record": published_location(db, row), "audit": audit_public(audit)}


@router.patch("/receiving-locations/{code}")
def update_receiving_location(
    code: str,
    body: ReceivingLocationBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    row = find_location(db, code)
    before = row.use_status
    apply_location(db, row, body, code=None)
    action = "수정"
    if before != row.use_status:
        action = "사용중지" if row.use_status == "중지" else "사용재개"
    audit = add_audit(
        db,
        user=user,
        action=action,
        target=row.code,
        before=before if action != "수정" else "",
        after=row.use_status if action != "수정" else row.address,
        note="입고처",
    )
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return {"record": published_location(db, row), "audit": audit_public(audit)}


@router.delete("/receiving-locations/{code}")
def delete_receiving_location(
    code: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    row = find_location(db, code)
    target = row.code
    address = row.address
    db.delete(row)
    audit = add_audit(db, user=user, action="삭제", target=target, before=address, after="", note="입고처")
    db.commit()
    db.refresh(audit)
    return {"record": None, "audit": audit_public(audit)}
