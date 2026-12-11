"""영업 입고처·프로젝트·수주(EDI PDF) API."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, File, Form, Header, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.tokens import require_buyer
from app.models.product import Bom, BomLine, Company, Product
from app.models.sales import (
    ReceivingLocation,
    SalesOrderChange,
    SalesOrderLine,
    SalesOrderRelease,
    SalesProject,
)
from app.routers.products import (
    ensure_companies,
    find_company,
    find_product,
    product_lineage,
    published_product,
)
from app.routers.suppliers import db_session
from app.routers.trade import CODE_PATTERN, clean_code, clean_use
from app.services.audit import actor_name, add_audit, audit_public
from app.services.edi_pdf import parse_edi_sales_pdf
from app.services.uploads import save_edi_pdf

router = APIRouter(tags=["sales"])
PROJECT_CODE_RE = re.compile(r"^PJ-\d{4}$")


class ReceivingLocationBody(BaseModel):
    code: str = ""
    address: str = ""
    company: str = ""
    loc_type: str = "Ship To"
    note: str = ""
    use: str = "사용"


class SalesProjectBody(BaseModel):
    code: str = ""
    name: str = ""
    company: str = ""
    note: str = ""
    use: str = "사용"


class SalesRevisionBody(BaseModel):
    code: str = ""
    name: str = ""
    prev_code: str = ""
    company: str = ""
    project: str = ""
    unit: str = "EA"
    note: str = ""
    use: str = "사용"
    copy_bom: bool = True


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


def project_public(row: SalesProject, company: Company | None) -> dict:
    return {
        "code": row.code,
        "name": row.name,
        "company": company.name if company else "",
        "companyCode": company.code if company else "",
        "note": row.note or "",
        "use": row.use_status,
    }


def clean_location_code(value: str) -> str:
    code = (value or "").strip().upper()
    if not code or len(code) > 40:
        raise AppError("invalid_code", "입고처 코드는 40자 이내로 입력하세요.")
    return code


def clean_project_code(value: str) -> str:
    code = (value or "").strip().upper()
    if not PROJECT_CODE_RE.fullmatch(code):
        raise AppError("invalid_code", "프로젝트 코드는 PJ-0001 형식으로 입력하세요.")
    return code


def next_project_code(db: Session) -> str:
    codes = [row.code for row in db.scalars(select(SalesProject)).all() if row.code.startswith("PJ-")]
    max_num = 0
    for code in codes:
        tail = code[3:]
        if tail.isdigit():
            max_num = max(max_num, int(tail))
    return f"PJ-{max_num + 1:04d}"


def find_location(db: Session, code: str) -> ReceivingLocation:
    row = db.scalar(select(ReceivingLocation).where(ReceivingLocation.code == clean_location_code(code)))
    if row is None:
        raise AppError("not_found", "입고처를 찾을 수 없습니다.", 404)
    return row


def find_project(db: Session, code: str) -> SalesProject:
    row = db.scalar(select(SalesProject).where(SalesProject.code == clean_project_code(code)))
    if row is None:
        raise AppError("not_found", "프로젝트를 찾을 수 없습니다.", 404)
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


def apply_project(db: Session, row: SalesProject, body: SalesProjectBody, *, code: str | None) -> Company | None:
    name = body.name.strip()
    if not name or len(name) > 100:
        raise AppError("invalid_name", "프로젝트명을 입력하세요.")
    other = db.scalar(select(SalesProject).where(SalesProject.name == name, SalesProject.id != (row.id or 0)))
    if other is not None:
        raise AppError("duplicate", "이미 있는 프로젝트명입니다.", 409)
    company_text = body.company.strip() or "GMS"
    company = find_company(db, company_text)
    row.name = name
    row.company_id = company.id
    row.note = body.note.strip()[:200]
    row.use_status = clean_use(body.use or "사용")
    if code is not None:
        row.code = code
    return company


def published_location(db: Session, row: ReceivingLocation) -> dict:
    company = db.get(Company, row.company_id) if row.company_id else None
    return location_public(row, company)


def published_project(db: Session, row: SalesProject) -> dict:
    company = db.get(Company, row.company_id) if row.company_id else None
    return project_public(row, company)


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


@router.get("/sales-projects")
def list_sales_projects(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict]:
    require_buyer(authorization)
    ensure_companies(db)
    companies = {row.id: row for row in db.scalars(select(Company)).all()}
    rows = db.scalars(select(SalesProject).order_by(SalesProject.code.asc())).all()
    return [project_public(row, companies.get(row.company_id) if row.company_id else None) for row in rows]


@router.post("/sales-projects", status_code=201)
def create_sales_project(
    body: SalesProjectBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    ensure_companies(db)
    code = clean_project_code(body.code) if body.code.strip() else next_project_code(db)
    if db.scalar(select(SalesProject).where(SalesProject.code == code)):
        raise AppError("duplicate", "이미 있는 프로젝트 코드입니다.", 409)
    row = SalesProject(code=code, name="", use_status="사용")
    apply_project(db, row, body, code=code)
    db.add(row)
    audit = add_audit(db, user=user, action="등록", target=code, after=row.name, note="프로젝트")
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return {"record": published_project(db, row), "audit": audit_public(audit)}


@router.patch("/sales-projects/{code}")
def update_sales_project(
    code: str,
    body: SalesProjectBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    row = find_project(db, code)
    before = row.use_status
    apply_project(db, row, body, code=None)
    action = "수정"
    if before != row.use_status:
        action = "사용중지" if row.use_status == "중지" else "사용재개"
    audit = add_audit(
        db,
        user=user,
        action=action,
        target=row.code,
        before=before if action != "수정" else "",
        after=row.use_status if action != "수정" else row.name,
        note="프로젝트",
    )
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return {"record": published_project(db, row), "audit": audit_public(audit)}


@router.delete("/sales-projects/{code}")
def delete_sales_project(
    code: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    row = find_project(db, code)
    target = row.code
    name = row.name
    db.delete(row)
    audit = add_audit(db, user=user, action="삭제", target=target, before=name, after="", note="프로젝트")
    db.commit()
    db.refresh(audit)
    return {"record": None, "audit": audit_public(audit)}


def _target_bom_line_count(db: Session, product: Product) -> int:
    bom = db.scalar(select(Bom).where(Bom.product_id == product.id))
    if bom is None:
        return 0
    return len(list(db.scalars(select(BomLine).where(BomLine.bom_id == bom.id)).all()))


def _copy_product_bom(db: Session, *, source: Product, target: Product, only_if_empty: bool = True) -> int:
    """원제품 BOM을 설변품에 복사한다. only_if_empty면 기존 BOM이 있을 때 건너뛴다."""
    if only_if_empty and _target_bom_line_count(db, target) > 0:
        return 0
    src_bom = db.scalar(select(Bom).where(Bom.product_id == source.id))
    if src_bom is None:
        return 0
    lines = list(db.scalars(select(BomLine).where(BomLine.bom_id == src_bom.id)).all())
    if not lines:
        return 0
    bom = db.scalar(select(Bom).where(Bom.product_id == target.id))
    if bom is None:
        bom = Bom(product_id=target.id, note=src_bom.note or "")
        db.add(bom)
        db.flush()
    else:
        for existing in db.scalars(select(BomLine).where(BomLine.bom_id == bom.id)).all():
            db.delete(existing)
        bom.note = src_bom.note or ""
        db.flush()
    for line in sorted(lines, key=lambda item: item.line_no):
        db.add(
            BomLine(
                bom_id=bom.id,
                line_no=line.line_no,
                component_item_id=line.component_item_id,
                qty_per=line.qty_per,
                note=line.note or "",
            )
        )
    return len(lines)


@router.get("/sales-revisions")
def list_sales_revisions(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict]:
    """설변품(원제품코드가 있는 제품) 목록."""
    require_buyer(authorization)
    ensure_companies(db)
    rows = db.scalars(
        select(Product)
        .where(Product.prev_code != "")
        .order_by(Product.code.asc())
    ).all()
    return [published_product(db, row) for row in rows]


@router.post("/sales-revisions", status_code=201)
def create_sales_revision(
    body: SalesRevisionBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    """설변품 등록: 신제품 생성 + 원제품 연결 + 원제품 BOM 자동 복사."""
    user = actor_name(authorization)
    require_buyer(authorization)
    ensure_companies(db)
    code = clean_code(body.code)
    prev_code = clean_code(body.prev_code)
    if not code or not CODE_PATTERN.fullmatch(code) or len(code) > 20:
        raise AppError("invalid_code", "설변 제품코드는 영문 대문자, 숫자, 하이픈만 20자 이내로 입력하세요.")
    if not prev_code:
        raise AppError("invalid_prev", "원제품코드를 입력하세요.")
    if code == prev_code:
        raise AppError("invalid_prev", "설변 제품코드와 원제품코드가 같습니다.")
    if db.scalar(select(Product).where(Product.code == code)):
        raise AppError("duplicate", "이미 있는 제품코드입니다.", 409)
    source = find_product(db, prev_code)
    name = (body.name or "").strip() or source.name
    if len(name) > 100:
        raise AppError("invalid_name", "제품명은 100자 이내로 입력하세요.")
    company = find_company(db, body.company or (db.get(Company, source.company_id).name if source.company_id else ""))
    project = (body.project or "").strip()[:100] or (source.project or "")
    unit = (body.unit or source.unit or "EA").strip()[:10] or "EA"
    row = Product(
        code=code,
        name=name,
        company_id=company.id,
        project=project,
        prev_code=prev_code,
        unit=unit,
        note=(body.note or "").strip()[:200] or f"설변 ← {prev_code}",
        use_status=clean_use(body.use or "사용"),
    )
    db.add(row)
    db.flush()
    copied = _copy_product_bom(db, source=source, target=row)
    lineage = " → ".join(product_lineage(db, row))
    audit = add_audit(
        db,
        user=user,
        action="등록",
        target=code,
        after=f"{name} / {lineage}",
        note=f"설변관리 BOM {copied}라인",
    )
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return {"record": published_product(db, row), "audit": audit_public(audit)}


@router.patch("/sales-revisions/{code}")
def update_sales_revision(
    code: str,
    body: SalesRevisionBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    row = find_product(db, code)
    if not (row.prev_code or "").strip():
        raise AppError("invalid_prev", "설변품이 아닙니다. 원제품코드가 있는 제품만 수정할 수 있습니다.")
    before = row.use_status
    name = (body.name or "").strip()
    if not name or len(name) > 100:
        raise AppError("invalid_name", "제품명을 입력하세요.")
    prev_code = clean_code(body.prev_code) if (body.prev_code or "").strip() else row.prev_code
    if not prev_code:
        raise AppError("invalid_prev", "원제품코드를 입력하세요.")
    if prev_code == row.code:
        raise AppError("invalid_prev", "원제품코드는 자기 자신일 수 없습니다.")
    parent = find_product(db, prev_code)
    company = find_company(db, body.company or (db.get(Company, row.company_id).name if row.company_id else ""))
    row.name = name
    row.prev_code = prev_code
    row.company_id = company.id
    row.project = (body.project or "").strip()[:100] or (parent.project or "")
    row.unit = (body.unit or row.unit or "EA").strip()[:10] or "EA"
    row.note = (body.note or "").strip()[:200]
    row.use_status = clean_use(body.use or row.use_status or "사용")
    # 설변품에 BOM이 없을 때만 원제품 BOM을 채운다. 기존 BOM은 유지.
    copied = _copy_product_bom(db, source=parent, target=row, only_if_empty=True)
    action = "수정"
    if before != row.use_status:
        action = "사용중지" if row.use_status == "중지" else "사용재개"
    audit = add_audit(
        db,
        user=user,
        action=action,
        target=row.code,
        before=before if action != "수정" else "",
        after=row.use_status if action != "수정" else row.name,
        note=f"설변관리 BOM {copied}라인" if copied else "설변관리",
    )
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return {"record": published_product(db, row), "audit": audit_public(audit)}


def _sales_order_year(parsed: dict) -> str:
    """릴리즈일·오늘 기준 연도 4자리."""
    raw = (parsed.get("release_date") or "").strip()
    # MM/DD/YY
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2})$", raw)
    if m:
        yy = int(m.group(3))
        return str(2000 + yy if yy < 100 else yy)
    m = re.match(r"^(\d{4})", raw)
    if m:
        return m.group(1)
    from app.core.time import today_kst

    return str(today_kst().year)


def sales_order_doc_no_from_parsed(parsed: dict) -> str:
    """문서번호: 2026G{Release} / 2026D{Delivery schedule} / 2026H{Delivery schedule}."""
    year = _sales_order_year(parsed)
    seq = re.sub(r"\D", "", str(parsed.get("release_number") or "")) or "0"
    fmt = (parsed.get("format") or "").lower()
    if fmt == "dmax_delfor":
        letter = "D"
    elif fmt == "hengst_delfor":
        letter = "H"
    else:
        letter = "G"
    return f"{year}{letter}{seq}"[:20]


def next_sales_order_doc_no(db: Session, parsed: dict | None = None) -> str:
    """파싱 결과 기반 문서번호. 충돌 시 Ship To·일련으로 구분."""
    if parsed is None:
        # 하위 호환: 구 SO- 채번
        codes = [row.doc_no for row in db.scalars(select(SalesOrderRelease)).all() if row.doc_no.startswith("SO-")]
        max_num = 0
        for code in codes:
            tail = code[3:]
            if tail.isdigit():
                max_num = max(max_num, int(tail))
        return f"SO-{max_num + 1:04d}"

    base = sales_order_doc_no_from_parsed(parsed)
    existing = {row.doc_no.upper() for row in db.scalars(select(SalesOrderRelease)).all()}
    if base.upper() not in existing:
        return base
    ship = re.sub(r"[^A-Z0-9]", "", (parsed.get("ship_to_code") or "").upper())[:8]
    if ship:
        candidate = f"{base}-{ship}"[:20]
        if candidate.upper() not in existing:
            return candidate
    for index in range(2, 100):
        candidate = f"{base}-{index}"[:20]
        if candidate.upper() not in existing:
            return candidate
    raise AppError("conflict", "문서번호를 만들 수 없습니다.")


def guess_company_for_release(db: Session, parsed: dict) -> Company | None:
    blob = " ".join(
        [
            str(parsed.get("ship_from_name") or ""),
            str(parsed.get("ship_from_code") or ""),
            str(parsed.get("ship_to_address") or ""),
            str(parsed.get("format") or ""),
        ]
    ).upper()
    if "GMS" in blob or "E-MOBILITY" in blob or "EMOBILITY" in blob or "DMAX" in blob or "HENGST" in blob:
        return db.scalar(select(Company).where(Company.code == "GMS"))
    if "GS TECH" in blob or "GST" in blob or "지에스" in blob:
        return db.scalar(select(Company).where(Company.code == "GST"))
    return db.scalar(select(Company).where(Company.code == "GMS"))


def ensure_location_from_release(db: Session, *, code: str, address: str, loc_type: str, company: Company | None, note: str) -> None:
    if not code:
        return
    row = db.scalar(select(ReceivingLocation).where(ReceivingLocation.code == code.upper()))
    if row is None:
        row = ReceivingLocation(code=code.upper(), address="", use_status="사용")
        db.add(row)
    row.address = (address or row.address or code)[:200]
    row.loc_type = loc_type[:40]
    row.company_id = company.id if company else row.company_id
    row.note = note[:200]
    row.use_status = "사용"


def product_name_by_code(db: Session) -> dict[str, str]:
    names: dict[str, str] = {}
    for row in db.scalars(select(Product)).all():
        code = (row.code or "").strip().upper()
        name = (row.name or "").strip()
        if code and name:
            names[code] = name
    return names


def matched_part_name(part_number: str, fallback: str = "", names: dict[str, str] | None = None) -> str:
    key = (part_number or "").strip().upper()
    if names and key and names.get(key):
        return names[key]
    return (fallback or "").strip()


def line_public(row: SalesOrderLine, product_names: dict[str, str] | None = None) -> dict:
    return {
        "part_number": row.part_number,
        "part_name": matched_part_name(row.part_number, row.part_name or "", product_names),
        "po_number": row.po_number or "",
        "week_start": row.week_start,
        "forecast_type": row.forecast_type or "Planning",
        "qty": int(row.qty or 0),
    }


def change_public(row: SalesOrderChange) -> dict:
    return {
        "part_number": row.part_number,
        "ship_to_code": row.ship_to_code,
        "week_start": row.week_start,
        "change_type": row.change_type,
        "before_qty": row.before_qty,
        "after_qty": row.after_qty,
        "before_forecast": row.before_forecast or "",
        "after_forecast": row.after_forecast or "",
    }


def release_public(
    row: SalesOrderRelease,
    company: Company | None,
    lines: list[SalesOrderLine] | None = None,
    changes: list[SalesOrderChange] | None = None,
    product_names: dict[str, str] | None = None,
) -> dict:
    line_rows = lines or []
    return {
        "id": row.id,
        "doc_no": row.doc_no,
        "release_number": row.release_number or "",
        "release_date": row.release_date or "",
        "horizon_from": row.horizon_from or "",
        "horizon_to": row.horizon_to or "",
        "ship_from_code": row.ship_from_code or "",
        "ship_from_name": row.ship_from_name or "",
        "ship_to_code": row.ship_to_code or "",
        "ship_to_address": row.ship_to_address or "",
        "company": company.name if company else "",
        "companyCode": company.code if company else "",
        "original_name": row.original_name or "",
        "note": row.note or "",
        "created_by": row.created_by or "",
        "created_at": row.created_at.isoformat(sep=" ", timespec="seconds") if row.created_at else "",
        "line_count": len(line_rows),
        "part_count": len({line.part_number for line in line_rows}),
        "lines": [
            line_public(line, product_names)
            for line in sorted(line_rows, key=lambda item: (item.part_number, item.week_start))
        ],
        "changes": [change_public(change) for change in (changes or [])],
    }


def build_release_changes(
    db: Session,
    *,
    previous: SalesOrderRelease | None,
    current: SalesOrderRelease,
    current_lines: list[dict],
) -> list[SalesOrderChange]:
    if previous is None:
        return []
    prev_lines = list(db.scalars(select(SalesOrderLine).where(SalesOrderLine.release_id == previous.id)).all())
    prev_map = {(line.part_number, line.week_start): line for line in prev_lines}
    curr_map = {(line["part_number"], line["week_start"]): line for line in current_lines}
    changes: list[SalesOrderChange] = []
    for key, curr in curr_map.items():
        prev = prev_map.get(key)
        if prev is None:
            changes.append(
                SalesOrderChange(
                    from_release_id=previous.id,
                    to_release_id=current.id,
                    part_number=curr["part_number"],
                    ship_to_code=current.ship_to_code,
                    week_start=curr["week_start"],
                    change_type="신규",
                    before_qty=None,
                    after_qty=curr["qty"],
                    before_forecast="",
                    after_forecast=curr["forecast_type"],
                )
            )
        elif int(prev.qty or 0) != int(curr["qty"]) or (prev.forecast_type or "") != curr["forecast_type"]:
            change_type = "수량변경" if int(prev.qty or 0) != int(curr["qty"]) else "속성변경"
            changes.append(
                SalesOrderChange(
                    from_release_id=previous.id,
                    to_release_id=current.id,
                    part_number=curr["part_number"],
                    ship_to_code=current.ship_to_code,
                    week_start=curr["week_start"],
                    change_type=change_type,
                    before_qty=int(prev.qty or 0),
                    after_qty=curr["qty"],
                    before_forecast=prev.forecast_type or "",
                    after_forecast=curr["forecast_type"],
                )
            )
    for key, prev in prev_map.items():
        if key not in curr_map:
            changes.append(
                SalesOrderChange(
                    from_release_id=previous.id,
                    to_release_id=current.id,
                    part_number=prev.part_number,
                    ship_to_code=current.ship_to_code,
                    week_start=prev.week_start,
                    change_type="삭제",
                    before_qty=int(prev.qty or 0),
                    after_qty=None,
                    before_forecast=prev.forecast_type or "",
                    after_forecast="",
                )
            )
    return changes


@router.get("/sales-orders")
def list_sales_orders(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict]:
    require_buyer(authorization)
    ensure_companies(db)
    companies = {row.id: row for row in db.scalars(select(Company)).all()}
    product_names = product_name_by_code(db)
    releases = list(db.scalars(select(SalesOrderRelease).order_by(SalesOrderRelease.id.desc())).all())
    lines = list(db.scalars(select(SalesOrderLine)).all())
    by_release: dict[int, list[SalesOrderLine]] = {}
    for line in lines:
        by_release.setdefault(line.release_id, []).append(line)
    return [
        release_public(
            row,
            companies.get(row.company_id) if row.company_id else None,
            by_release.get(row.id, []),
            product_names=product_names,
        )
        for row in releases
    ]


@router.get("/sales-orders/{doc_no}")
def get_sales_order(
    doc_no: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    require_buyer(authorization)
    row = db.scalar(select(SalesOrderRelease).where(SalesOrderRelease.doc_no == doc_no.strip().upper()))
    if row is None:
        raise AppError("not_found", "수주를 찾을 수 없습니다.", 404)
    company = db.get(Company, row.company_id) if row.company_id else None
    lines = list(db.scalars(select(SalesOrderLine).where(SalesOrderLine.release_id == row.id)).all())
    changes = list(db.scalars(select(SalesOrderChange).where(SalesOrderChange.to_release_id == row.id)).all())
    return release_public(row, company, lines, changes, product_names=product_name_by_code(db))


@router.post("/sales-orders/upload", status_code=201)
async def upload_sales_order(
    file: UploadFile = File(...),
    note: str = Form(""),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    ensure_companies(db)
    original, stored, _content_type, _size, raw = await save_edi_pdf(file)
    parsed = parse_edi_sales_pdf(raw)
    products = {(row.code or "").strip().upper(): row for row in db.scalars(select(Product)).all() if (row.code or "").strip()}
    product_names = {code: (row.name or "").strip() for code, row in products.items() if (row.name or "").strip()}
    for item in parsed["lines"]:
        # EDI 품번 = 제품코드 매칭 시 제품정보 제품명 사용
        matched = matched_part_name(item.get("part_number") or "", item.get("part_name") or "", product_names)
        item["part_name"] = matched
    company = guess_company_for_release(db, parsed)

    ensure_location_from_release(
        db,
        code=parsed["ship_to_code"],
        address=parsed["ship_to_address"],
        loc_type="Ship To",
        company=company,
        note="EDI 수주 PDF",
    )
    if parsed.get("material_issuer"):
        ensure_location_from_release(
            db,
            code=parsed["material_issuer"],
            address=f"Material Issuer {parsed['material_issuer']}",
            loc_type="Material Issuer",
            company=company,
            note="EDI 수주 PDF",
        )

    previous = None
    if parsed["ship_to_code"]:
        previous = db.scalar(
            select(SalesOrderRelease)
            .where(SalesOrderRelease.ship_to_code == parsed["ship_to_code"])
            .order_by(SalesOrderRelease.id.desc())
            .limit(1)
        )

    doc_no = next_sales_order_doc_no(db, parsed)
    release = SalesOrderRelease(
        doc_no=doc_no,
        release_number=parsed["release_number"],
        release_date=parsed["release_date"],
        horizon_from=parsed["horizon_from"],
        horizon_to=parsed["horizon_to"],
        ship_from_code=parsed["ship_from_code"],
        ship_from_name=parsed["ship_from_name"],
        ship_to_code=parsed["ship_to_code"],
        ship_to_address=parsed["ship_to_address"],
        company_id=company.id if company else None,
        original_name=original,
        stored_name=stored,
        note=(note or "").strip()[:200] or "EDI PDF 수주등록",
        created_by=user[:100],
    )
    db.add(release)
    db.flush()

    line_rows = [
        SalesOrderLine(
            release_id=release.id,
            part_number=item["part_number"],
            part_name=item["part_name"],
            po_number=item["po_number"],
            week_start=item["week_start"],
            forecast_type=item["forecast_type"],
            qty=item["qty"],
        )
        for item in parsed["lines"]
    ]
    for line in line_rows:
        db.add(line)

    changes = build_release_changes(db, previous=previous, current=release, current_lines=parsed["lines"])
    for change in changes:
        db.add(change)

    audit = add_audit(
        db,
        user=user,
        action="등록",
        target=doc_no,
        after=f"{parsed['ship_to_code']} / {parsed['parts']}품번 / {len(parsed['lines'])}라인",
        note="수주 PDF",
    )
    db.commit()
    db.refresh(release)
    db.refresh(audit)
    company = db.get(Company, release.company_id) if release.company_id else None
    lines = list(db.scalars(select(SalesOrderLine).where(SalesOrderLine.release_id == release.id)).all())
    change_rows = list(db.scalars(select(SalesOrderChange).where(SalesOrderChange.to_release_id == release.id)).all())
    return {
        "record": release_public(release, company, lines, change_rows, product_names=product_names),
        "audit": audit_public(audit),
    }


@router.delete("/sales-orders/{doc_no}")
def delete_sales_order(
    doc_no: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    user = actor_name(authorization)
    require_buyer(authorization)
    row = db.scalar(select(SalesOrderRelease).where(SalesOrderRelease.doc_no == doc_no.strip().upper()))
    if row is None:
        raise AppError("not_found", "수주를 찾을 수 없습니다.", 404)
    target = row.doc_no
    before = row.original_name
    db.delete(row)
    audit = add_audit(db, user=user, action="삭제", target=target, before=before, after="", note="수주 PDF")
    db.commit()
    db.refresh(audit)
    return {"record": None, "audit": audit_public(audit)}
