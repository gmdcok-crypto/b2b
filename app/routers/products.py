"""생산 제품·BOM API. BOM 모품목은 제품, 자재는 품목(items)이다."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.tokens import require_buyer
from app.models.catalog import Item
from app.models.product import Bom, BomLine, Company, Product
from app.routers.suppliers import db_session
from app.routers.trade import CODE_PATTERN, clean_code, clean_use
from app.services.audit import actor_name, add_audit, audit_public

router = APIRouter(tags=["products"])


class ProductBody(BaseModel):
    code: str = ""
    name: str = ""
    company: str = ""
    project: str = ""
    prev_code: str = ""
    unit: str = "EA"
    note: str = ""
    use: str = "사용"


class BomLineBody(BaseModel):
    code: str = ""
    qty_per: float = 1
    note: str = ""


class BomBody(BaseModel):
    note: str = ""
    lines: list[BomLineBody] = []


def company_public(row: Company) -> dict:
    return {"code": row.code, "name": row.name, "use": row.use_status}


def _blank_if_null(value: str | None) -> str:
    """DB/엑셀에서 들어온 NULL·빈값을 공백으로 통일한다."""
    text = (value or "").strip()
    if not text or text.upper() == "NULL":
        return ""
    return text


def product_public(row: Product, company: Company, *, bom_lines: int = 0, lineage: list[str] | None = None) -> dict:
    prev_code = _blank_if_null(row.prev_code)
    name = _blank_if_null(row.name)
    project = _blank_if_null(row.project)
    return {
        "code": row.code,
        "name": name,
        "company": company.name,
        "companyCode": company.code,
        "project": project,
        "prev_code": prev_code,
        "lineage": lineage or ([prev_code, row.code] if prev_code else [row.code]),
        "unit": row.unit or "EA",
        "note": row.note or "",
        "use": row.use_status,
        "bomLines": bom_lines,
    }


def product_lineage(db: Session, row: Product) -> list[str]:
    """설변 계보: 최초 → … → 직전 → 현재."""
    chain = [row.code]
    seen = {row.code.upper()}
    current = _blank_if_null(row.prev_code).upper()
    guard = 0
    while current and current not in seen and guard < 30:
        seen.add(current)
        chain.insert(0, current)
        parent = db.scalar(select(Product).where(Product.code == current))
        current = _blank_if_null(parent.prev_code if parent else "").upper()
        guard += 1
    return chain


def bom_public(product: Product, company: Company, bom: Bom | None, lines: list[tuple[BomLine, Item]]) -> dict:
    return {
        "product": product.code,
        "productName": product.name,
        "company": company.name,
        "note": (bom.note if bom else "") or "",
        "lines": [
            {
                "code": item.code,
                "name": item.name,
                "spec": item.spec or "",
                "unit": item.unit,
                "qty_per": line.qty_per,
                "note": line.note or "",
            }
            for line, item in sorted(lines, key=lambda pair: pair[0].line_no)
        ],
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
    seeds = (("GST", "(주)지에스테크"), ("GMS", "지엠에스이모빌리티(주)"))
    by_code = {row.code: row for row in rows}
    changed = False
    for code, name in seeds:
        row = by_code.get(code)
        if row is None:
            db.add(Company(code=code, name=name, use_status="사용"))
            changed = True
        elif row.name != name:
            row.name = name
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
    project = body.project.strip()[:100]
    raw_prev = _blank_if_null(body.prev_code)
    prev_code = clean_code(raw_prev) if raw_prev else ""
    if prev_code:
        if prev_code == (code or row.code):
            raise AppError("invalid_prev", "원제품코드는 자기 자신일 수 없습니다.")
        parent = db.scalar(select(Product).where(Product.code == prev_code))
        if parent is None:
            raise AppError("not_found", f"원제품 {prev_code} 를 찾을 수 없습니다.", 404)
    company = find_company(db, body.company)
    row.name = name
    row.company_id = company.id
    row.project = project
    row.prev_code = prev_code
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
    bom = db.scalar(select(Bom).where(Bom.product_id == row.id))
    bom_lines = 0
    if bom is not None:
        bom_lines = len(db.scalars(select(BomLine).where(BomLine.bom_id == bom.id)).all())
    return product_public(row, company, bom_lines=bom_lines, lineage=product_lineage(db, row))


def published_bom(db: Session, product: Product) -> dict:
    company = db.get(Company, product.company_id)
    if company is None:
        raise AppError("not_found", "소속 회사를 찾을 수 없습니다.", 404)
    bom = db.scalar(select(Bom).where(Bom.product_id == product.id))
    pairs: list[tuple[BomLine, Item]] = []
    if bom is not None:
        items = {row.id: row for row in db.scalars(select(Item)).all()}
        for line in db.scalars(select(BomLine).where(BomLine.bom_id == bom.id)).all():
            item = items.get(line.component_item_id)
            if item is not None:
                pairs.append((line, item))
    return bom_public(product, company, bom, pairs)


def replace_bom_lines(db: Session, product: Product, body: BomBody) -> Bom:
    bom = db.scalar(select(Bom).where(Bom.product_id == product.id))
    if bom is None:
        bom = Bom(product_id=product.id, note=body.note.strip()[:200])
        db.add(bom)
        db.flush()
    else:
        bom.note = body.note.strip()[:200]
        for existing in db.scalars(select(BomLine).where(BomLine.bom_id == bom.id)).all():
            db.delete(existing)
        db.flush()
    seen: set[int] = set()
    number = 1
    for line in body.lines:
        if not line.code.strip():
            continue
        code = clean_code(line.code)
        item = db.scalar(select(Item).where(Item.code == code))
        if item is None:
            raise AppError("not_found", f"품목 {code} 가 없습니다. 먼저 품목에 등록하세요.", 404)
        if item.id in seen:
            raise AppError("duplicate", f"자재 {code} 가 중복됩니다.")
        if float(line.qty_per or 0) <= 0:
            raise AppError("invalid_qty", "소요량은 0보다 커야 합니다.")
        seen.add(item.id)
        db.add(
            BomLine(
                bom_id=bom.id,
                line_no=number,
                component_item_id=item.id,
                qty_per=float(line.qty_per),
                note=line.note.strip()[:200],
            )
        )
        number += 1
    return bom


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
    boms = {row.product_id: row for row in db.scalars(select(Bom)).all()}
    line_counts: dict[int, int] = {}
    for line in db.scalars(select(BomLine)).all():
        line_counts[line.bom_id] = line_counts.get(line.bom_id, 0) + 1
    result = []
    for row in rows:
        if row.company_id not in companies:
            continue
        bom = boms.get(row.id)
        count = line_counts.get(bom.id, 0) if bom else 0
        result.append(
            product_public(
                row,
                companies[row.company_id],
                bom_lines=count,
                lineage=product_lineage(db, row),
            )
        )
    return result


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
    row = Product(code=code, name="", company_id=0, project="", prev_code="", unit="EA", use_status="사용")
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


@router.get("/boms")
def list_boms(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict]:
    require_buyer(authorization)
    ensure_companies(db)
    products = db.scalars(select(Product).order_by(Product.code.asc())).all()
    return [published_bom(db, row) for row in products]


@router.get("/products/{code}/bom")
def get_product_bom(
    code: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    require_buyer(authorization)
    return published_bom(db, find_product(db, code))


@router.put("/products/{code}/bom")
def put_product_bom(
    code: str,
    body: BomBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    product = find_product(db, code)
    replace_bom_lines(db, product, body)
    audit = add_audit(
        db,
        user=user,
        action="수정",
        target=product.code,
        after=str(len([line for line in body.lines if line.code.strip()])),
        note="BOM",
    )
    db.commit()
    db.refresh(audit)
    return {"record": published_bom(db, product), "audit": audit_public(audit)}


@router.delete("/products/{code}/bom")
def delete_product_bom(
    code: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    product = find_product(db, code)
    bom = db.scalar(select(Bom).where(Bom.product_id == product.id))
    if bom is None:
        raise AppError("not_found", "BOM이 없습니다.", 404)
    db.delete(bom)
    audit = add_audit(db, user=user, action="삭제", target=product.code, before="BOM", after="", note="BOM")
    db.commit()
    db.refresh(audit)
    return {"record": None, "audit": audit_public(audit)}
