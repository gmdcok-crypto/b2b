"""협력사 발주서의 일별 발주수량.

품번·품명은 품목 마스터를 쓰고, 이 테이블에는 직접 입력한 발주 수량만 둔다.
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, Float, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PoSheetEntry(Base):
    __tablename__ = "po_sheet_entries"
    __table_args__ = (UniqueConstraint("item_code", "day", name="uq_po_sheet_entries_cell"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    item_code: Mapped[str] = mapped_column(String(20))
    day: Mapped[date] = mapped_column(Date)
    qty: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
