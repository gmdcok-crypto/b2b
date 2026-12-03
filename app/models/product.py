"""생산 제품과 소속 회사.

BOM 모품목으로 쓰며, 통합구매 포털의 회사((주)지에스테크, (주)지엠에서모빌리티)에 연결한다.
"""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (CheckConstraint("use_status IN ('사용', '중지')", name="ck_companies_use_status"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    use_status: Mapped[str] = mapped_column(String(10), default="사용", server_default="사용")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (CheckConstraint("use_status IN ('사용', '중지')", name="ck_products_use_status"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    unit: Mapped[str] = mapped_column(String(10), default="EA", server_default="EA")
    note: Mapped[str] = mapped_column(String(200), default="", server_default="")
    use_status: Mapped[str] = mapped_column(String(10), default="사용", server_default="사용")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
