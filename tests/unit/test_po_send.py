import base64
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.tokens import issue_token
from app.db.base import Base
from app.main import app
from app.models.catalog import Item, Order, OrderLine, Price
from app.models.po_sheet import PoSheetEntry, PoSheetLine, PoVendor
from app.models.supplier import Supplier
from app.routers.suppliers import db_session


def _client_and_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        with SessionLocal() as db:
            yield db

    app.dependency_overrides[db_session] = override_db
    return TestClient(app), SessionLocal


def test_send_po_sheet_creates_confirmed_order_for_supplier(monkeypatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "test-secret-key")
    get_settings.cache_clear()
    client, SessionLocal = _client_and_session()
    try:
        with SessionLocal() as db:
            sup = Supplier(code="AT", name="대한오토텍", use_status="사용")
            item = Item(code="40009429-2", name="RIVET", spec="M6", unit="EA", group_name="양산품", use_status="사용")
            db.add_all([sup, item])
            db.flush()
            db.add(
                Price(
                    doc_no="PR-1",
                    item_id=item.id,
                    supplier_id=sup.id,
                    amount=120,
                    valid_from=date(2026, 1, 1),
                    status="적용중",
                )
            )
            db.add(PoVendor(supplier_id=sup.id, code="AT", name="대한오토텍", sort_order=1))
            db.add(PoSheetLine(vendor="대한오토텍", item_code="40009429-2", item_name="RIVET", sort_order=1))
            db.add(PoSheetEntry(item_code="40009429-2", kind="발주", day=date(2026, 12, 10), qty=50))
            db.add(PoSheetEntry(item_code="40009429-2", kind="발주", day=date(2026, 12, 15), qty=70))
            db.commit()

        buyer_token, _ = issue_token(get_settings(), "admin", "배종완", role="admin")
        supplier_token, _ = issue_token(get_settings(), "AT", "대한오토텍", role="supplier")

        fake_pdf = b"%PDF-1.4\n%fake-po-pdf\n%%EOF\n"
        res = client.post(
            "/po-sheet/send",
            headers={"Authorization": f"Bearer {buyer_token}"},
            json={
                "issued_on": "2026-12-21",
                "start": "2026-12-01",
                "end": "2026-12-31",
                "vendors": ["대한오토텍"],
                "pdfs": [
                    {
                        "vendor": "대한오토텍",
                        "filename": "구매발주서_대한오토텍_2026-12-01_2026-12-31.pdf",
                        "data_base64": base64.b64encode(fake_pdf).decode("ascii"),
                    }
                ],
            },
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert len(body["sent"]) == 1
        assert body["sent"][0]["hasPdf"] is True
        doc_no = body["sent"][0]["number"]
        assert doc_no == "20261221001"

        orders_res = client.get("/orders", headers={"Authorization": f"Bearer {supplier_token}"})
        assert orders_res.status_code == 200, orders_res.text
        orders = orders_res.json()
        assert len(orders) == 1
        assert orders[0]["id"] == doc_no
        assert orders[0]["status"] == "확정"
        assert orders[0]["vendor"] == "대한오토텍"
        assert orders[0]["hasPdf"] is True
        assert orders[0]["lines"][0]["code"] == "40009429-2"
        assert orders[0]["lines"][0]["qty"] == 120
        assert orders[0]["lines"][0]["price"] == 120

        pdf_res = client.get(f"/orders/{doc_no}/pdf", headers={"Authorization": f"Bearer {supplier_token}"})
        assert pdf_res.status_code == 200, pdf_res.text
        assert pdf_res.headers["content-type"] == "application/pdf"
        assert pdf_res.content == fake_pdf

        # Re-sending updates the same order without duplicating
        res2 = client.post(
            "/po-sheet/send",
            headers={"Authorization": f"Bearer {buyer_token}"},
            json={
                "issued_on": "2026-12-21",
                "start": "2026-12-01",
                "end": "2026-12-31",
                "vendors": ["대한오토텍"],
            },
        )
        assert res2.status_code == 200
        with SessionLocal() as db:
            assert len(db.scalars(select(Order)).all()) == 1
            assert len(db.scalars(select(OrderLine)).all()) == 1
    finally:
        app.dependency_overrides.clear()
