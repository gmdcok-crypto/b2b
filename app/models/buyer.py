"""구매사 로그인 계정.

관리자(admin), 담당(buyer), 승인자(approver)를 나눈다.
조직 그룹(ADMIN/영업/회계/생산/SMD/구매/구매청구)으로 소속을 관리한다.
ADMIN은 포털 전체 관리 그룹이다.
비밀번호는 해시로만 저장한다. 최초 계정은 환경 변수로 시드한다.
"""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

BUYER_ROLES = ("admin", "buyer", "approver")
BUYER_GROUPS = ("ADMIN", "영업", "회계", "생산", "SMD", "구매", "구매청구")


class BuyerAccount(Base):
    __tablename__ = "buyer_accounts"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'buyer', 'approver')", name="ck_buyer_accounts_role"),
        CheckConstraint(
            "dept_group IN ('ADMIN', '영업', '회계', '생산', 'SMD', '구매', '구매청구')",
            name="ck_buyer_accounts_dept_group",
        ),
        CheckConstraint("use_status IN ('사용', '중지')", name="ck_buyer_accounts_use_status"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20))
    dept_group: Mapped[str] = mapped_column(String(20), default="구매", server_default="구매")
    req_company: Mapped[str] = mapped_column(String(100), default="", server_default="")
    req_dept: Mapped[str] = mapped_column(String(40), default="", server_default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    password_set_at: Mapped[datetime] = mapped_column(DateTime)
    use_status: Mapped[str] = mapped_column(String(10), default="사용", server_default="사용")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
