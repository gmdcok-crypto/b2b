"""생산 제품 API. BOM 모품목용이며 회사(지에스테크·지엠에서모빌리티)에 속한다."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.tokens import require_buyer
from app.models.product import Company, Product
from app.routers.suppliers import db_session
from app.routers.trade import CODE_PATTERN, clean_code, clean_use
from app.services.audit import actor_name, add_audit, audit_public

router = APIRouter(tags=["products"])


class ProductBody(BaseModel):
    code: str = ""
    name: str = ""
    company: str = ""
    unit: str = "EA"
    note: str = ""
    use: str = "사용"


def company_public(row: Company) -> dict:
    return {"code": row.code, "name": row.name, "use": row.use_status}


def product_public(row: Product, company: Company) -> dict:
    return {
        "code": row.code,
        "name": row.name,
        "company": company.name,
        "companyCode": company.code,
        "unit": row.unit or "EA",
        "note": row.note or "",
        "use": row.use_status,
    }


def find_company(db: Session, value: str) -> Company:
    text = (value or "").strip()
    if not text:
        raise AppError("invalid_company", "소속 회사를 선택하세요.")
    row = db.scalar(select(Company).where((Company.code == text.upper()) | (Company.name == text)))
    if row is None:
        raise AppError("not_found", "회사를 찾을 수 없습니다.", 404)
    if row.use_status != "사용":
        raise AppError("company_stopped", "사용 중지된 회사입니다.")
    return row


def find_product(db: Session, code: str) -> Product:
    row = db.scalar(select(Product).where(Product.code == clean_code(code)))
    if row is None:
        raise AppError("not_found", "제품을 찾을 수 없습니다.", 404)
    return row


def ensure_companies(db: Session) -> list[Company]:
    rows = list(db.scalars(select(Company).order_by(Company.id.asc())))
    seeds = (("GST", "(주)지에스테크"), ("GMS", "(주)지엠에서모빌리티"))
    existing = {row.code for row in rows}
    changed = False
    for code, name in seeds:
        if code in existing:
            continue
        db.add(Company(code=code, name=name, use_status="사용"))
        changed = True
    if changed:
        db.flush()
        db.commit()
        rows = list(db.scalars(select(Company).order_by(Company.id.asc())))
    return rows


def apply_product(db: Session, row: Product, body: ProductBody, *, code: str | None) -> Company:
    name = body.name.strip()
    if not name or len(name) > 100:
        raise AppError("invalid_name", "제품명을 입력하세요.")
    unit = (body.unit or "EA").strip()[:10] or "EA"
    company = find_company(db, body.company)
    row.name = name
    row.company_id = company.id
    row.unit = unit
    row.note = body.note.strip()[:200]
    row.use_status = clean_use(body.use or "사용")
    if code is not None:
        if not CODE_PATTERN.fullmatch(code) or len(code) > 20:
            raise AppError("invalid_code", "제품코드는 영문 대문자, 숫자, 하이픈만 20자 이내로 입력하세요.")
        row.code = code
    return company


def published_product(db: Session, row: Product) -> dict:
    company = db.get(Company, row.company_id)
    if company is None:
        raise AppError("not_found", "소속 회사를 찾을 수 없습니다.", 404)
    return product_public(row, company)


@router.get("/companies")
def list_companies(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict]:
    require_buyer(authorization)
    return [company_public(row) for row in ensure_companies(db)]


@router.get("/products")
def list_products(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict]:
    require_buyer(authorization)
    ensure_companies(db)
    companies = {row.id: row for row in db.scalars(select(Company)).all()}
    rows = db.scalars(select(Product).order_by(Product.code.asc())).all()
    return [product_public(row, companies[row.company_id]) for row in rows if row.company_id in companies]


@router.post("/products", status_code=201)
def create_product(
    body: ProductBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    ensure_companies(db)
    code = clean_code(body.code)
    if db.scalar(select(Product).where(Product.code == code)):
        raise AppError("duplicate", "이미 있는 제품코드입니다.", 409)
    row = Product(code=code, name="", company_id=0, unit="EA", use_status="사용")
    company = apply_product(db, row, body, code=code)
    db.add(row)
    audit = add_audit(db, user=user, action="등록", target=code, after=row.name, note=company.name)
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return {"record": published_product(db, row), "audit": audit_public(audit)}


@router.patch("/products/{code}")
def update_product(
    code: str,
    body: ProductBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    row = find_product(db, code)
    before = row.use_status
    company = apply_product(db, row, body, code=None)
    action = "수정"
    if before != row.use_status:
        action = "사용중지" if row.use_status == "중지" else "사용재개"
    audit = add_audit(db, user=user, action=action, target=row.code, before=before, after=row.use_status if action != "수정" else row.name, note=company.name)
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return {"record": published_product(db, row), "audit": audit_public(audit)}
