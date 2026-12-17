"""협력사 발주서의 일별 발주·입고 수량.

품번·품명·협력사는 화면에서 품목과 계약단가로 보여주고, 여기에는 직접 입력한 수량만 둔다.
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, Float, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PoVendor(Base):
    """발주에 포함하는 협력사. 코드와 업체명은 협력사 마스터에 있는 값을 쓴다."""

    __tablename__ = "po_vendors"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    supplier_id: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)
    code: Mapped[str] = mapped_column(String(20), default="", server_default="")
    name: Mapped[str] = mapped_column(String(100), unique=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class PoSheetLine(Base):
    """발주서에 올라가는 업체·품번·품명."""

    __tablename__ = "po_sheet_lines"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    vendor: Mapped[str] = mapped_column(String(100), default="", server_default="")
    item_code: Mapped[str] = mapped_column(String(40), default="", server_default="")
    item_name: Mapped[str] = mapped_column(String(120), default="", server_default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class PoNumber(Base):
    """발주서 문서 번호. 년월일 8자리와 그날 일련번호 3자리."""

    __tablename__ = "po_numbers"
    __table_args__ = (
        UniqueConstraint("issued_on", "seq", name="uq_po_numbers_day_seq"),
        UniqueConstraint("issued_on", "vendor", "period_from", "period_to", name="uq_po_numbers_doc"),
        UniqueConstraint("number", name="uq_po_numbers_number"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    issued_on: Mapped[date] = mapped_column(Date)
    seq: Mapped[int] = mapped_column(Integer)
    vendor: Mapped[str] = mapped_column(String(100), default="", server_default="")
    period_from: Mapped[date] = mapped_column(Date)
    period_to: Mapped[date] = mapped_column(Date)
    number: Mapped[str] = mapped_column(String(11))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class PoSheetEntry(Base):
    __tablename__ = "po_sheet_entries"
    __table_args__ = (UniqueConstraint("item_code", "kind", "day", name="uq_po_sheet_entries_cell"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    item_code: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(10), default="발주", server_default="발주")
    day: Mapped[date] = mapped_column(Date)
    qty: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
