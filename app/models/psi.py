"""프로젝트별 PSI(부자재) 일별 정리.

자재 PART NO 단위로 소요·입고·재고를 기입한다.
BEV3는 양품/불량 소요를 분리하고, 그 외는 CSS50V식 단일 소요행을 쓴다.
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, Float, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PsiItem(Base):
    """프로젝트 PSI 보드에 올릴 자재(부자재) 메타."""

    __tablename__ = "psi_items"
    __table_args__ = (UniqueConstraint("project", "part_no", name="uq_psi_items_part"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    project: Mapped[str] = mapped_column(String(100))
    part_no: Mapped[str] = mapped_column(String(40))
    vendor_name: Mapped[str] = mapped_column(String(100), default="", server_default="")
    spec: Mapped[str] = mapped_column(String(120), default="", server_default="")
    opening_stock: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    note: Mapped[str] = mapped_column(String(200), default="", server_default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class PsiEntry(Base):
    """일자별 PSI 수량 셀."""

    __tablename__ = "psi_entries"
    __table_args__ = (
        UniqueConstraint("project", "part_no", "row_key", "day", name="uq_psi_entries_cell"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    project: Mapped[str] = mapped_column(String(100))
    part_no: Mapped[str] = mapped_column(String(40))
    row_key: Mapped[str] = mapped_column(String(40))
    day: Mapped[date] = mapped_column(Date)
    qty: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class PsiItemUsage(Base):
    """자재 소요 매핑.

    kind=good: 양품 소요 — ref_key=제품군(76C/77C/80C), qty_per=대당 소요
    kind=defect: 불량 소요 — ref_key=제품군_ST(76C_1ST 등), qty_per=불량 1건당 소요
    BEV3 PSI 정리 시트의 양품/불량 소요량 수식과 같다.
    """

    __tablename__ = "psi_item_usages"
    __table_args__ = (
        UniqueConstraint("project", "part_no", "kind", "ref_key", name="uq_psi_item_usages"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    project: Mapped[str] = mapped_column(String(100))
    part_no: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(10))  # good | defect
    ref_key: Mapped[str] = mapped_column(String(40))
    qty_per: Mapped[float] = mapped_column(Float, default=1, server_default="1")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class PsiItemExclusion(Base):
    """PSI에서 삭제한 부자재. BOM 불러오기 때 다시 넣지 않는다."""

    __tablename__ = "psi_item_exclusions"
    __table_args__ = (UniqueConstraint("project", "part_no", name="uq_psi_item_exclusions"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    project: Mapped[str] = mapped_column(String(100))
    part_no: Mapped[str] = mapped_column(String(40))
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
