"""SMD 양품·불량 일별 기입.

1차: 제품별 조립수량·불량유형
2차: BEV3 전용 ST별 부자재 소요
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, Float, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SmdEntry(Base):
    __tablename__ = "smd_entries"
    __table_args__ = (
        UniqueConstraint(
            "project",
            "stage",
            "product_code",
            "row_key",
            "day",
            name="uq_smd_entries_cell",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    project: Mapped[str] = mapped_column(String(100))
    stage: Mapped[int] = mapped_column(Integer)  # 1 or 2
    product_code: Mapped[str] = mapped_column(String(40))  # tip PN or group key(76C)
    row_key: Mapped[str] = mapped_column(String(40))
    day: Mapped[date] = mapped_column(Date)
    qty: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
