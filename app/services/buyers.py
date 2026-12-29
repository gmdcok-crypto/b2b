"""구매 계정 시드와 조회.

일상 계정·비밀번호·역할은 DB와 계정 메뉴에서만 다룬다.
환경 변수 시드는 buyer_accounts가 비어 있을 때만 한 번 넣는다.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.passwords import hash_password, verify_password
from app.core.time import naive_now_kst
from app.models.buyer import BUYER_GROUPS, BUYER_ROLES, BuyerAccount
from app.models.requisition import REQ_ALL, REQ_COMPANIES, REQ_DEPARTMENTS

MIN_PASSWORD = 8
USERNAME_PATTERN_MSG = "아이디는 영문·숫자·._- 만 2~80자로 입력하세요."


def role_label(role: str) -> str:
    if role == "admin":
        return "관리자"
    if role == "approver":
        return "승인자"
    return "담당"


def role_key(label: str) -> str:
    value = (label or "").strip()
    if value in ("관리자", "admin"):
        return "admin"
    if value in ("승인자", "approver"):
        return "approver"
    if value in ("담당", "buyer"):
        return "buyer"
    raise AppError("invalid_role", "역할은 관리자, 담당 또는 승인자입니다.")


def clean_group(value: str) -> str:
    group = (value or "").strip()
    if group not in BUYER_GROUPS:
        raise AppError("invalid_group", "그룹은 ADMIN, 영업, 회계, 생산, SMD, 구매, 구매청구 중 하나여야 합니다.")
    return group


def clean_req_assignment(company: str, department: str) -> tuple[str, str]:
    company_name = (company or "").strip()
    dept_name = (department or "").strip()
    if not company_name and not dept_name:
        return "", ""
    if company_name == REQ_ALL or dept_name == REQ_ALL:
        if company_name == REQ_ALL and dept_name == REQ_ALL:
            return REQ_ALL, REQ_ALL
        raise AppError("invalid_department", "공통 계정은 청구회사와 청구부서를 모두 전체로 선택하세요.")
    if company_name not in REQ_COMPANIES:
        raise AppError("invalid_company", "청구 회사는 (주)지에스테크 또는 지엠에스이모빌리티(주)입니다.")
    if dept_name not in REQ_DEPARTMENTS[company_name]:
        raise AppError("invalid_department", "해당 회사의 청구 부서를 선택하세요.")
    return company_name, dept_name


def buyer_public(row: BuyerAccount) -> dict[str, str]:
    group = (row.dept_group or "").strip() or "구매"
    if group not in BUYER_GROUPS:
        group = "구매"
    return {
        "username": row.username,
        "name": row.display_name,
        "role": role_label(row.role),
        "roleKey": row.role,
        "group": group,
        "reqCompany": (row.req_company or "").strip(),
        "reqDept": (row.req_dept or "").strip(),
        "use": row.use_status,
    }


def account_count(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(BuyerAccount)) or 0)


def ensure_buyer_accounts(db: Session, settings: Settings | None = None) -> None:
    cfg = settings or get_settings()
    if not cfg.auth_ready():
        return
    changed = False
    if account_count(db) == 0:
        if not cfg.bootstrap_ready():
            return
        if _create_if_missing(
            db,
            username=cfg.auth_username.strip(),
            display_name=(cfg.auth_display_name.strip() or cfg.auth_username.strip()),
            role="admin",
            password=cfg.auth_password,
        ):
            changed = True
        staff_user = cfg.auth_staff_username.strip()
        if staff_user and _create_if_missing(
            db,
            username=staff_user,
            display_name=(cfg.auth_staff_display_name.strip() or staff_user),
            role="buyer",
            password=cfg.auth_staff_password,
        ):
            changed = True
    if _promote_admin(db, "gstec"):
        changed = True
    if changed:
        db.commit()


def _promote_admin(db: Session, username: str) -> bool:
    if not username:
        return False
    row = db.scalar(select(BuyerAccount).where(func.lower(BuyerAccount.username) == username.lower()))
    if row is None or row.role == "admin":
        return False
    row.role = "admin"
    row.use_status = "사용"
    row.updated_at = naive_now_kst()
    return True


def _create_if_missing(db: Session, *, username: str, display_name: str, role: str, password: str) -> bool:
    if not username or not password or role not in BUYER_ROLES:
        return False
    exists = db.scalar(select(BuyerAccount.id).where(BuyerAccount.username == username))
    if exists is not None:
        return False
    now = naive_now_kst()
    db.add(
        BuyerAccount(
            username=username[:80],
            display_name=display_name[:100],
            role=role,
            dept_group="구매",
            password_hash=hash_password(password),
            password_set_at=now,
            use_status="사용",
        )
    )
    return True


def authenticate_buyer(db: Session, username: str, password: str) -> BuyerAccount:
    settings = get_settings()
    ensure_buyer_accounts(db, settings)
    if account_count(db) == 0:
        raise AppError(
            "no_accounts",
            "구매 계정이 없습니다. Railway에 최초 관리자 시드 변수(AUTH_USERNAME, AUTH_PASSWORD)를 한 번만 넣으세요.",
            503,
        )
    row = db.scalar(select(BuyerAccount).where(BuyerAccount.username == username.strip()))
    if row is None or row.use_status != "사용":
        raise AppError("unauthorized", "아이디 또는 비밀번호가 올바르지 않습니다.", 401)
    if not verify_password(password, row.password_hash):
        raise AppError("unauthorized", "아이디 또는 비밀번호가 올바르지 않습니다.", 401)
    return row


def find_buyer(db: Session, username: str) -> BuyerAccount:
    row = db.scalar(select(BuyerAccount).where(BuyerAccount.username == username.strip()))
    if row is None or row.use_status != "사용":
        raise AppError("unauthorized", "로그인이 필요합니다.", 401)
    return row


def clean_username(value: str) -> str:
    username = value.strip()
    if len(username) < 2 or len(username) > 80:
        raise AppError("invalid_username", USERNAME_PATTERN_MSG)
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")
    if any(ch not in allowed for ch in username):
        raise AppError("invalid_username", USERNAME_PATTERN_MSG)
    return username


def clean_display_name(value: str) -> str:
    name = value.strip()
    if not name or len(name) > 100:
        raise AppError("invalid_name", "이름을 입력하세요.")
    return name


def clean_password(value: str) -> str:
    password = value.strip()
    if len(password) < MIN_PASSWORD:
        raise AppError("invalid_password", "비밀번호는 8자 이상으로 입력하세요.")
    return password


def clean_use(value: str) -> str:
    if value not in ("사용", "중지"):
        raise AppError("invalid_use", "사용 여부는 사용 또는 중지입니다.")
    return value


def set_password(row: BuyerAccount, password: str) -> None:
    row.password_hash = hash_password(clean_password(password))
    row.password_set_at = naive_now_kst()
    row.updated_at = row.password_set_at


def active_role_count(db: Session, role: str, *, exclude_id: int | None = None) -> int:
    stmt = select(func.count()).select_from(BuyerAccount).where(
        BuyerAccount.role == role,
        BuyerAccount.use_status == "사용",
    )
    if exclude_id is not None:
        stmt = stmt.where(BuyerAccount.id != exclude_id)
    return int(db.scalar(stmt) or 0)


def ensure_role_coverage(
    db: Session,
    *,
    row: BuyerAccount | None = None,
    next_role: str | None = None,
    next_use: str | None = None,
) -> None:
    role = next_role if next_role is not None else (row.role if row else None)
    use = next_use if next_use is not None else (row.use_status if row else "사용")
    exclude = row.id if row is not None else None
    had_approver = active_role_count(db, "approver") > 0
    admin_count = active_role_count(db, "admin", exclude_id=exclude)
    approver_count = active_role_count(db, "approver", exclude_id=exclude)
    if use == "사용" and role == "admin":
        admin_count += 1
    if use == "사용" and role == "approver":
        approver_count += 1
    if account_count(db) == 0 and use == "사용" and role == "admin":
        return
    if admin_count < 1:
        raise AppError("invalid_role", "사용 중인 관리자 계정이 하나 이상 있어야 합니다.")
    # 승인자가 생긴 뒤에는 최소 1명을 유지한다. 최초에는 관리자만 있어도 된다.
    if had_approver and approver_count < 1:
        raise AppError("invalid_role", "사용 중인 승인자 계정이 하나 이상 있어야 합니다.")
