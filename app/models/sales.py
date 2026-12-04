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
