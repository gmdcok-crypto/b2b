from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.tokens import issue_token
from app.db.base import Base
from app.routers.suppliers import db_session
from app.main import app
from app.models.catalog import Order, OrderLine
from app.models.psi import PsiEntry, PsiItem
from app.models.supplier import Supplier


def _setup(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret-key-for-order-receive-32bytes")
    get_settings.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_db():
        with Session() as db:
            yield db

    app.dependency_overrides[db_session] = override_db
    token, _ = issue_token(get_settings(), "admin", "구매 담당", role="admin")
    return Session, token


def test_receive_yangsan_updates_psi_once_and_non_yangsan_skips_psi(monkeypatch):
    Session, token = _setup(monkeypatch)
    try:
        with Session() as db:
            sup_ys = Supplier(code="P001", name="대한오토텍", group_name="양산품", use_status="사용")
            sup_tool = Supplier(code="T001", name="와이엠_창원", group_name="치공구", use_status="사용")
            db.add_all([sup_ys, sup_tool])
            db.flush()

            db.add(PsiItem(project="BEV3", part_no="40009429-2"))
            db.add(PsiItem(project="BEV3", part_no="TOOL-001"))

            o1 = Order(
                doc_no="20261221001",
                supplier_id=sup_ys.id,
                order_date=date(2026, 12, 21),
                due_date=date(2026, 12, 31),
                status="확정",
                buyer="구매 담당",
            )
            o2 = Order(
                doc_no="20261221002",
                supplier_id=sup_tool.id,
                order_date=date(2026, 12, 21),
                due_date=date(2026, 12, 31),
                status="확정",
                buyer="구매 담당",
            )
            db.add_all([o1, o2])
            db.flush()
            db.add(OrderLine(order_id=o1.id, line_no=1, item_code="40009429-2", name="케이스", qty=120, unit_price=100))
            db.add(OrderLine(order_id=o2.id, line_no=1, item_code="TOOL-001", name="지그", qty=5, unit_price=1000))
            db.commit()

        client = TestClient(app)
        headers = {"Authorization": f"Bearer {token}"}

        # 1) Public QR lookup works without login
        res = client.get("/public/orders/TS-20261221001")
        assert res.status_code == 200
        assert res.json()["id"] == "20261221001"
        assert res.json()["received"] is False

        # 2) Public 양산품 receive with edited qty (100 instead of 120) -> PSI inbound updated with 100
        res = client.post(
            "/public/orders/20261221001/receive",
            json={"receivedDate": "2026-12-21", "lines": [{"code": "40009429-2", "qty": 100}]},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["record"]["received"] is True
        assert body["record"]["psiApplied"] is True
        assert body["psiUpdated"] == 1

        # 3) Duplicate receive blocked (409)
        dup = client.post(
            "/orders/20261221001/receive",
            json={"receivedDate": "2026-12-21"},
            headers=headers,
        )
        assert dup.status_code == 409

        # 4) 치공구 receive -> received=True, psiApplied=False
        res2 = client.post(
            "/orders/20261221002/receive",
            json={"receivedDate": "2026-12-21"},
            headers=headers,
        )
        assert res2.status_code == 200
        body2 = res2.json()
        assert body2["record"]["received"] is True
        assert body2["record"]["psiApplied"] is False
        assert body2["psiUpdated"] == 0

        with Session() as db:
            ys_entry = db.scalar(
                select(PsiEntry).where(
                    PsiEntry.project == "BEV3",
                    PsiEntry.part_no == "40009429-2",
                    PsiEntry.row_key == "inbound",
                    PsiEntry.day == date(2026, 12, 21),
                )
            )
            assert ys_entry is not None
            assert ys_entry.qty == 100

            tool_entry = db.scalar(
                select(PsiEntry).where(
                    PsiEntry.project == "BEV3",
                    PsiEntry.part_no == "TOOL-001",
                    PsiEntry.row_key == "inbound",
                )
            )
            assert tool_entry is None
    finally:
        app.dependency_overrides.clear()
