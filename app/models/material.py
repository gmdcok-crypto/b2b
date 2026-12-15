"""프로젝트별 소재(제품) 일별 입출고.

설변 계보가 있으면 최신(말단) 제품코드만 보드에 올린다.
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, Float, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class MaterialProductMeta(Base):
    """보드에 표시되는 제품 메타(출하포장수량 등)."""

    __tablename__ = "material_product_meta"
    __table_args__ = (UniqueConstraint("project", "product_code", name="uq_material_product_meta"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    project: Mapped[str] = mapped_column(String(100))
    product_code: Mapped[str] = mapped_column(String(20))
    pack_qty: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    note: Mapped[str] = mapped_column(String(200), default="", server_default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class MaterialEntry(Base):
    """일자별 소재 수량 셀."""

    __tablename__ = "material_entries"
    __table_args__ = (
        UniqueConstraint("project", "product_code", "row_key", "day", name="uq_material_entries_cell"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    project: Mapped[str] = mapped_column(String(100))
    product_code: Mapped[str] = mapped_column(String(20))
    row_key: Mapped[str] = mapped_column(String(40))
    day: Mapped[date] = mapped_column(Date)
    qty: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
