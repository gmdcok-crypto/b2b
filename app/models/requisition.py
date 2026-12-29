"""부서 물품구매청구서."""

from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

REQ_STATUSES = ("작성", "결재중", "부서승인", "반려")
REQ_ALL = "전체"
REQ_COMPANIES = ("(주)지에스테크", "지엠에스이모빌리티(주)")
REQ_DEPARTMENTS = {
    "(주)지에스테크": (
        "주조",
        "가공1_HIGH",
        "가공2_LOW",
        "설비보전",
        "품질",
        "해외영업 / 구매",
        "영업물류",
        "총무회계",
    ),
    "지엠에스이모빌리티(주)": (
        "주조",
        "가공2_LOW",
        "가공3_BEV(GMS)",
        "설비보전",
        "품질",
        "해외영업 / 구매",
        "영업물류",
        "총무회계",
    ),
}


class PurchaseRequest(Base):
    __tablename__ = "purchase_requests"
    __table_args__ = (
        CheckConstraint("status IN ('작성', '결재중', '부서승인', '반려')", name="ck_purchase_requests_status"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    doc_no: Mapped[str] = mapped_column(String(20), unique=True)
    company: Mapped[str] = mapped_column(String(100))
    department: Mapped[str] = mapped_column(String(40))
    request_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default="작성", server_default="작성")
    writer_username: Mapped[str] = mapped_column(String(80), default="", server_default="")
    writer_name: Mapped[str] = mapped_column(String(100), default="", server_default="")
    approver_username: Mapped[str] = mapped_column(String(80), default="", server_default="")
    approver_name: Mapped[str] = mapped_column(String(100), default="", server_default="")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    reject_note: Mapped[str] = mapped_column(String(200), default="", server_default="")
    purchase_note: Mapped[str] = mapped_column(String(500), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class PurchaseRequestLine(Base):
    __tablename__ = "purchase_request_lines"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("purchase_requests.id", ondelete="CASCADE"))
    line_no: Mapped[int] = mapped_column(Integer)
    item_name: Mapped[str] = mapped_column(String(120), default="", server_default="")
    spec: Mapped[str] = mapped_column(String(120), default="", server_default="")
    purpose: Mapped[str] = mapped_column(String(120), default="", server_default="")
    qty: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    note: Mapped[str] = mapped_column(String(200), default="", server_default="")
