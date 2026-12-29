"""물품구매청구 API.

부서 담당이 작성하고 같은 부서 승인자가 승인하면 통합구매가 확인한다.
"""

from datetime import date

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.time import naive_now_kst, today_kst
from app.core.tokens import require_buyer
from app.models.buyer import BuyerAccount
from app.models.requisition import REQ_ALL, REQ_COMPANIES, REQ_DEPARTMENTS, PurchaseRequest, PurchaseRequestLine
from app.routers.suppliers import db_session
from app.services.audit import add_audit, audit_public
from app.services.buyers import find_buyer

router = APIRouter(tags=["requisitions"])


class LineBody(BaseModel):
    name: str = Field(default="", max_length=120)
    spec: str = Field(default="", max_length=120)
    purpose: str = Field(default="", max_length=120)
    qty: float = 0
    note: str = Field(default="", max_length=200)


class RequestBody(BaseModel):
    requestDate: str = ""
    dueDate: str = ""
    company: str = ""
    department: str = ""
    writer: str = Field(default="", max_length=100)
    lines: list[LineBody] = Field(default_factory=list)


class SignBody(BaseModel):
    name: str = Field(default="", max_length=100)


class RejectBody(BaseModel):
    note: str = Field(default="", max_length=200)
    name: str = Field(default="", max_length=100)


class PurchaseNoteBody(BaseModel):
    note: str = Field(default="", max_length=500)


def current_account(authorization: str | None, db: Session) -> BuyerAccount:
    identity = require_buyer(authorization)
    if identity is None:
        raise AppError("auth_not_configured", "인증 설정이 없습니다.", 503)
    return find_buyer(db, identity["username"])


def is_purchase_viewer(account: BuyerAccount) -> bool:
    group = (account.dept_group or "").strip() or "구매"
    return account.role == "admin" or group in ("구매", "ADMIN")


def is_shared_requisition_user(account: BuyerAccount) -> bool:
    return (
        (account.req_company or "").strip() == REQ_ALL
        and (account.req_dept or "").strip() == REQ_ALL
        and not is_purchase_viewer(account)
    )


def is_department_user(account: BuyerAccount) -> bool:
    if is_purchase_viewer(account):
        return False
    if is_shared_requisition_user(account):
        return True
    return bool((account.req_company or "").strip() and (account.req_dept or "").strip())


def can_access_request(account: BuyerAccount, row: PurchaseRequest) -> bool:
    if is_shared_requisition_user(account):
        return True
    return row.company == account.req_company and row.department == account.req_dept


def resolve_assignment(account: BuyerAccount, company: str, department: str) -> tuple[str, str]:
    if not is_shared_requisition_user(account):
        return account.req_company, account.req_dept
    company_name = (company or "").strip()
    dept_name = (department or "").strip()
    if company_name not in REQ_COMPANIES:
        raise AppError("invalid_company", "청구 회사를 선택하세요.")
    if dept_name not in REQ_DEPARTMENTS[company_name]:
        raise AppError("invalid_department", "해당 회사의 청구 부서를 선택하세요.")
    return company_name, dept_name


def person_name(value: str, fallback: str) -> str:
    name = (value or "").strip() or (fallback or "").strip()
    if not name:
        raise AppError("invalid_name", "이름을 입력하세요.")
    return name[:100]


def parse_day(value: str, label: str, *, required: bool) -> date | None:
    text = (value or "").strip()
    if not text:
        if required:
            raise AppError("invalid_date", label + "을 입력하세요.")
        return None
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise AppError("invalid_date", label + " 형식이 올바르지 않습니다.") from exc


def next_doc_no(db: Session) -> str:
    prefix = "PR" + today_kst().strftime("%Y%m%d")
    rows = db.scalars(select(PurchaseRequest.doc_no).where(PurchaseRequest.doc_no.like(prefix + "%"))).all()
    serial = 0
    for doc_no in rows:
        tail = doc_no[len(prefix) :]
        if tail.isdigit():
            serial = max(serial, int(tail))
    return prefix + f"{serial + 1:03d}"


def lines_of(db: Session, request_ids: list[int]) -> dict[int, list[PurchaseRequestLine]]:
    grouped: dict[int, list[PurchaseRequestLine]] = {request_id: [] for request_id in request_ids}
    if not request_ids:
        return grouped
    rows = db.scalars(select(PurchaseRequestLine).where(PurchaseRequestLine.request_id.in_(request_ids))).all()
    for row in rows:
        grouped.setdefault(row.request_id, []).append(row)
    return grouped


def public_request(row: PurchaseRequest, lines: list[PurchaseRequestLine]) -> dict:
    ordered = sorted(lines, key=lambda line: line.line_no)
    return {
        "id": row.doc_no,
        "company": row.company,
        "department": row.department,
        "requestDate": row.request_date.isoformat(),
        "dueDate": "" if row.due_date is None else row.due_date.isoformat(),
        "status": row.status,
        "writer": row.writer_name or "",
        "approver": row.approver_name or "",
        "approvedAt": "" if row.approved_at is None else row.approved_at.strftime("%Y-%m-%d %H:%M"),
        "rejectNote": row.reject_note or "",
        "purchaseNote": row.purchase_note or "",
        "lines": [
            {
                "name": line.item_name or "",
                "spec": line.spec or "",
                "purpose": line.purpose or "",
                "qty": line.qty,
                "note": line.note or "",
            }
            for line in ordered
        ],
    }


def visible_query(account: BuyerAccount):
    stmt = select(PurchaseRequest).order_by(PurchaseRequest.doc_no.desc())
    if is_purchase_viewer(account):
        return stmt.where(PurchaseRequest.status == "부서승인") if account.role != "admin" else stmt
    if not is_department_user(account):
        raise AppError("forbidden", "구매청구 권한이 없습니다.", 403)
    if is_shared_requisition_user(account):
        return stmt
    return stmt.where(
        PurchaseRequest.company == account.req_company,
        PurchaseRequest.department == account.req_dept,
    )


def get_visible(db: Session, account: BuyerAccount, doc_no: str) -> PurchaseRequest:
    row = db.scalar(select(PurchaseRequest).where(PurchaseRequest.doc_no == doc_no.strip()))
    if row is None:
        raise AppError("not_found", "청구서를 찾을 수 없습니다.", 404)
    if is_purchase_viewer(account):
        if account.role != "admin" and row.status != "부서승인":
            raise AppError("forbidden", "승인된 청구서만 확인할 수 있습니다.", 403)
        return row
    if not is_department_user(account) or not can_access_request(account, row):
        raise AppError("forbidden", "접근 권한이 없습니다.", 403)
    return row


def replace_lines(db: Session, row: PurchaseRequest, lines: list[LineBody]) -> None:
    db.execute(delete(PurchaseRequestLine).where(PurchaseRequestLine.request_id == row.id))
    kept = 0
    for item in lines[:10]:
        name = (item.name or "").strip()
        spec = (item.spec or "").strip()
        purpose = (item.purpose or "").strip()
        note = (item.note or "").strip()
        qty = float(item.qty or 0)
        if not name and not spec and not purpose and not note and qty <= 0:
            continue
        kept += 1
        db.add(
            PurchaseRequestLine(
                request_id=row.id,
                line_no=kept,
                item_name=name[:120],
                spec=spec[:120],
                purpose=purpose[:120],
                qty=qty,
                note=note[:200],
            )
        )


def require_writer(account: BuyerAccount, row: PurchaseRequest) -> None:
    if account.role != "buyer" or not is_department_user(account):
        raise AppError("forbidden", "부서 담당만 청구서를 작성할 수 있습니다.", 403)
    if not can_access_request(account, row):
        raise AppError("forbidden", "접근 권한이 없습니다.", 403)
    if row.status not in ("작성", "반려"):
        raise AppError("invalid_status", "작성 또는 반려 상태만 수정할 수 있습니다.", 409)


@router.get("/purchase-request-meta")
def purchase_request_meta(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    current_account(authorization, db)
    return {
        "companies": list(REQ_COMPANIES),
        "departments": {company: list(depts) for company, depts in REQ_DEPARTMENTS.items()},
    }


@router.get("/purchase-requests")
def list_purchase_requests(
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> list[dict]:
    account = current_account(authorization, db)
    try:
        rows = db.scalars(visible_query(account)).all()
    except AppError as exc:
        if exc.status_code == 403:
            return []
        raise
    grouped = lines_of(db, [row.id for row in rows])
    return [public_request(row, grouped.get(row.id, [])) for row in rows]


@router.post("/purchase-requests", status_code=201)
def create_purchase_request(
    body: RequestBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    account = current_account(authorization, db)
    if account.role != "buyer" or not is_department_user(account):
        raise AppError("forbidden", "부서 담당만 청구서를 작성할 수 있습니다.", 403)
    request_date = parse_day(body.requestDate, "청구일", required=True) or today_kst()
    due_date = parse_day(body.dueDate, "납기일", required=False)
    company, department = resolve_assignment(account, body.company, body.department)
    row = PurchaseRequest(
        doc_no=next_doc_no(db),
        company=company,
        department=department,
        request_date=request_date,
        due_date=due_date,
        status="작성",
        writer_username=account.username,
        writer_name=person_name(body.writer, account.display_name),
    )
    db.add(row)
    db.flush()
    replace_lines(db, row, body.lines)
    audit = add_audit(db, user=account.display_name, action="등록", target=row.doc_no, after="작성", note=row.company + " / " + row.department)
    db.commit()
    db.refresh(row)
    db.refresh(audit)
    return {"record": public_request(row, lines_of(db, [row.id]).get(row.id, [])), "audit": audit_public(audit)}


@router.patch("/purchase-requests/{doc_no}")
def update_purchase_request(
    doc_no: str,
    body: RequestBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    account = current_account(authorization, db)
    row = get_visible(db, account, doc_no)
    require_writer(account, row)
    row.request_date = parse_day(body.requestDate, "청구일", required=True) or row.request_date
    row.due_date = parse_day(body.dueDate, "납기일", required=False)
    if is_shared_requisition_user(account):
        row.company, row.department = resolve_assignment(account, body.company or row.company, body.department or row.department)
    row.writer_username = account.username
    row.writer_name = person_name(body.writer, row.writer_name or account.display_name)
    row.updated_at = naive_now_kst()
    replace_lines(db, row, body.lines)
    audit = add_audit(db, user=account.display_name, action="수정", target=row.doc_no, after=row.status)
    db.commit()
    db.refresh(audit)
    return {"record": public_request(row, lines_of(db, [row.id]).get(row.id, [])), "audit": audit_public(audit)}


@router.delete("/purchase-requests/{doc_no}")
def delete_purchase_request(
    doc_no: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    account = current_account(authorization, db)
    row = get_visible(db, account, doc_no)
    require_writer(account, row)
    db.execute(delete(PurchaseRequestLine).where(PurchaseRequestLine.request_id == row.id))
    db.delete(row)
    audit = add_audit(db, user=account.display_name, action="삭제", target=doc_no, before=row.status)
    db.commit()
    db.refresh(audit)
    return {"record": {"id": doc_no}, "audit": audit_public(audit)}


@router.post("/purchase-requests/{doc_no}/submit")
def submit_purchase_request(
    doc_no: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    account = current_account(authorization, db)
    row = get_visible(db, account, doc_no)
    require_writer(account, row)
    lines = lines_of(db, [row.id]).get(row.id, [])
    if not any((line.item_name or "").strip() and float(line.qty or 0) > 0 for line in lines):
        raise AppError("empty_request", "품명과 수량이 있는 품목을 한 줄 이상 입력하세요.")
    before = row.status
    row.status = "결재중"
    row.reject_note = ""
    row.writer_username = account.username
    row.writer_name = person_name(row.writer_name, account.display_name)
    row.updated_at = naive_now_kst()
    audit = add_audit(db, user=row.writer_name, action="결재요청", target=row.doc_no, before=before, after="결재중")
    db.commit()
    db.refresh(audit)
    return {"record": public_request(row, lines), "audit": audit_public(audit)}


@router.post("/purchase-requests/{doc_no}/approve")
def approve_purchase_request(
    doc_no: str,
    body: SignBody | None = None,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    account = current_account(authorization, db)
    row = get_visible(db, account, doc_no)
    if account.role != "approver" or not is_department_user(account):
        raise AppError("forbidden", "부서 승인자만 승인할 수 있습니다.", 403)
    if row.status != "결재중":
        raise AppError("invalid_status", "결재중인 청구서만 승인할 수 있습니다.", 409)
    row.status = "부서승인"
    row.approver_username = account.username
    row.approver_name = person_name(body.name if body else "", account.display_name)
    row.approved_at = naive_now_kst()
    row.reject_note = ""
    row.updated_at = row.approved_at
    audit = add_audit(db, user=row.approver_name, action="승인", target=row.doc_no, before="결재중", after="부서승인")
    db.commit()
    db.refresh(audit)
    return {"record": public_request(row, lines_of(db, [row.id]).get(row.id, [])), "audit": audit_public(audit)}


@router.post("/purchase-requests/{doc_no}/reject")
def reject_purchase_request(
    doc_no: str,
    body: RejectBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    account = current_account(authorization, db)
    row = get_visible(db, account, doc_no)
    if account.role != "approver" or not is_department_user(account):
        raise AppError("forbidden", "부서 승인자만 반려할 수 있습니다.", 403)
    if row.status != "결재중":
        raise AppError("invalid_status", "결재중인 청구서만 반려할 수 있습니다.", 409)
    note = (body.note or "").strip()
    if not note:
        raise AppError("invalid_note", "반려 사유를 입력하세요.")
    row.status = "반려"
    row.reject_note = note[:200]
    row.approver_username = account.username
    row.approver_name = person_name(body.name, account.display_name)
    row.approved_at = None
    row.updated_at = naive_now_kst()
    audit = add_audit(db, user=row.approver_name, action="반려", target=row.doc_no, before="결재중", after="반려", note=note[:200])
    db.commit()
    db.refresh(audit)
    return {"record": public_request(row, lines_of(db, [row.id]).get(row.id, [])), "audit": audit_public(audit)}


@router.patch("/purchase-requests/{doc_no}/purchase-note")
def save_purchase_note(
    doc_no: str,
    body: PurchaseNoteBody,
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_session),
) -> dict:
    account = current_account(authorization, db)
    if not is_purchase_viewer(account):
        raise AppError("forbidden", "구매부서만 구매확인란을 저장할 수 있습니다.", 403)
    row = get_visible(db, account, doc_no)
    if row.status != "부서승인":
        raise AppError("invalid_status", "승인된 청구서만 구매확인란을 저장할 수 있습니다.", 409)
    row.purchase_note = (body.note or "").strip()[:500]
    row.updated_at = naive_now_kst()
    audit = add_audit(db, user=account.display_name, action="구매확인", target=row.doc_no, after="부서승인")
    db.commit()
    db.refresh(audit)
    return {"record": public_request(row, lines_of(db, [row.id]).get(row.id, [])), "audit": audit_public(audit)}
