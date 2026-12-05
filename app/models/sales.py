"""영업 공통 마스터.

입고처(receiving locations)는 GM/GMS 발주서 Location 테이블의 Code·Address를 관리한다.
프로젝트(sales_projects)는 해외출하 스케줄의 프로젝트명 헤더를 관리한다.
"""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ReceivingLocation(Base):
    __tablename__ = "receiving_locations"
    __table_args__ = (CheckConstraint("use_status IN ('사용', '중지')", name="ck_receiving_locations_use_status"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    address: Mapped[str] = mapped_column(String(200), default="", server_default="")
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    loc_type: Mapped[str] = mapped_column(String(40), default="Ship To", server_default="Ship To")
    note: Mapped[str] = mapped_column(String(200), default="", server_default="")
    use_status: Mapped[str] = mapped_column(String(10), default="사용", server_default="사용")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SalesProject(Base):
    __tablename__ = "sales_projects"
    __table_args__ = (CheckConstraint("use_status IN ('사용', '중지')", name="ck_sales_projects_use_status"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    note: Mapped[str] = mapped_column(String(200), default="", server_default="")
    use_status: Mapped[str] = mapped_column(String(10), default="사용", server_default="사용")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SalesOrderRelease(Base):
    """GM Material Release PDF 수주(릴리즈) 스냅샷."""

    __tablename__ = "sales_order_releases"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    doc_no: Mapped[str] = mapped_column(String(20), unique=True)
    release_number: Mapped[str] = mapped_column(String(40), default="", server_default="")
    release_date: Mapped[str] = mapped_column(String(20), default="", server_default="")
    horizon_from: Mapped[str] = mapped_column(String(20), default="", server_default="")
    horizon_to: Mapped[str] = mapped_column(String(20), default="", server_default="")
    ship_from_code: Mapped[str] = mapped_column(String(40), default="", server_default="")
    ship_from_name: Mapped[str] = mapped_column(String(120), default="", server_default="")
    ship_to_code: Mapped[str] = mapped_column(String(40), default="", server_default="")
    ship_to_address: Mapped[str] = mapped_column(String(200), default="", server_default="")
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    original_name: Mapped[str] = mapped_column(String(200), default="", server_default="")
    stored_name: Mapped[str] = mapped_column(String(240), unique=True)
    note: Mapped[str] = mapped_column(String(200), default="", server_default="")
    created_by: Mapped[str] = mapped_column(String(100), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SalesOrderLine(Base):
    """수주 릴리즈의 제품·주차별 수량 라인."""

    __tablename__ = "sales_order_lines"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    release_id: Mapped[int] = mapped_column(ForeignKey("sales_order_releases.id", ondelete="CASCADE"))
    part_number: Mapped[str] = mapped_column(String(40))
    part_name: Mapped[str] = mapped_column(String(120), default="", server_default="")
    po_number: Mapped[str] = mapped_column(String(40), default="", server_default="")
    week_start: Mapped[str] = mapped_column(String(20))
    forecast_type: Mapped[str] = mapped_column(String(20), default="Planning", server_default="Planning")
    qty: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class SalesOrderChange(Base):
    """수주 릴리즈 간 변경 이력."""

    __tablename__ = "sales_order_changes"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    from_release_id: Mapped[int | None] = mapped_column(ForeignKey("sales_order_releases.id", ondelete="SET NULL"))
    to_release_id: Mapped[int] = mapped_column(ForeignKey("sales_order_releases.id", ondelete="CASCADE"))
    part_number: Mapped[str] = mapped_column(String(40), default="", server_default="")
    ship_to_code: Mapped[str] = mapped_column(String(40), default="", server_default="")
    week_start: Mapped[str] = mapped_column(String(20), default="", server_default="")
    change_type: Mapped[str] = mapped_column(String(20))
    before_qty: Mapped[int | None] = mapped_column(Integer)
    after_qty: Mapped[int | None] = mapped_column(Integer)
    before_forecast: Mapped[str] = mapped_column(String(20), default="", server_default="")
    after_forecast: Mapped[str] = mapped_column(String(20), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
