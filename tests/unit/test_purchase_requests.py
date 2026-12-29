from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.tokens import issue_token
from app.db.base import Base
from app.main import app
from app.models.buyer import BuyerAccount
from app.routers.suppliers import db_session


def _account(username: str, name: str, role: str, group: str, company: str = "", dept: str = "") -> BuyerAccount:
    return BuyerAccount(
        username=username,
        display_name=name,
        role=role,
        dept_group=group,
        req_company=company,
        req_dept=dept,
        password_hash="x",
        password_set_at=datetime(2026, 12, 29, 9, 0, 0),
        use_status="사용",
    )


def test_department_request_approval_is_visible_to_integrated_purchase(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret-key-for-purchase-request-32b")
    get_settings.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_db():
        with Session() as db:
            yield db

    app.dependency_overrides[db_session] = override_db
    try:
        with Session() as db:
            db.add_all(
                [
                    _account("gs_cast", "주조담당", "buyer", "생산", "(주)지에스테크", "주조"),
                    _account("gs_cast_ap", "주조승인", "approver", "생산", "(주)지에스테크", "주조"),
                    _account("gms_qc", "품질담당", "buyer", "생산", "지엠에스이모빌리티(주)", "품질"),
                    _account("buyer1", "구매담당", "buyer", "구매"),
                ]
            )
            db.commit()

        client = TestClient(app)
        writer = {"Authorization": "Bearer " + issue_token(get_settings(), "gs_cast", "주조담당", role="buyer")[0]}
        approver = {"Authorization": "Bearer " + issue_token(get_settings(), "gs_cast_ap", "주조승인", role="approver")[0]}
        other = {"Authorization": "Bearer " + issue_token(get_settings(), "gms_qc", "품질담당", role="buyer")[0]}
        purchase = {"Authorization": "Bearer " + issue_token(get_settings(), "buyer1", "구매담당", role="buyer")[0]}

        created = client.post(
            "/purchase-requests",
            headers=writer,
            json={
                "requestDate": "2026-12-29",
                "dueDate": "2027-01-10",
                "lines": [{"name": "베어링", "spec": "6204", "purpose": "설비", "qty": 4, "note": ""}],
            },
        )
        assert created.status_code == 201
        doc_no = created.json()["record"]["id"]
        assert created.json()["record"]["company"] == "(주)지에스테크"
        assert created.json()["record"]["department"] == "주조"

        assert client.get("/purchase-requests", headers=purchase).json() == []
        assert client.get("/purchase-requests", headers=other).json() == []

        submitted = client.post(f"/purchase-requests/{doc_no}/submit", headers=writer)
        assert submitted.status_code == 200
        assert submitted.json()["record"]["status"] == "결재중"

        approved = client.post(f"/purchase-requests/{doc_no}/approve", headers=approver)
        assert approved.status_code == 200
        assert approved.json()["record"]["status"] == "부서승인"
        assert approved.json()["record"]["approver"] == "주조승인"

        purchase_rows = client.get("/purchase-requests", headers=purchase).json()
        assert len(purchase_rows) == 1
        assert purchase_rows[0]["id"] == doc_no
        assert purchase_rows[0]["lines"][0]["name"] == "베어링"
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()


def test_shared_accounts_choose_company_and_department(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret-key-for-purchase-request-32b")
    get_settings.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_db():
        with Session() as db:
            yield db

    app.dependency_overrides[db_session] = override_db
    try:
        with Session() as db:
            db.add_all(
                [
                    _account("order", "구매청구담당", "buyer", "구매청구", "전체", "전체"),
                    _account("agree", "구매청구승인", "approver", "구매청구", "전체", "전체"),
                    _account("buyer1", "구매담당", "buyer", "구매"),
                ]
            )
            db.commit()

        client = TestClient(app)
        writer = {"Authorization": "Bearer " + issue_token(get_settings(), "order", "구매청구담당", role="buyer")[0]}
        approver = {"Authorization": "Bearer " + issue_token(get_settings(), "agree", "구매청구승인", role="approver")[0]}
        purchase = {"Authorization": "Bearer " + issue_token(get_settings(), "buyer1", "구매담당", role="buyer")[0]}

        missing = client.post(
            "/purchase-requests",
            headers=writer,
            json={"requestDate": "2026-12-29", "lines": [{"name": "필터", "qty": 1}]},
        )
        assert missing.status_code == 400

        created = client.post(
            "/purchase-requests",
            headers=writer,
            json={
                "requestDate": "2026-12-29",
                "company": "지엠에스이모빌리티(주)",
                "department": "가공3_BEV(GMS)",
                "writer": "김청구",
                "lines": [{"name": "필터", "spec": "A", "purpose": "집진", "qty": 2, "note": ""}],
            },
        )
        assert created.status_code == 201
        doc_no = created.json()["record"]["id"]
        assert created.json()["record"]["company"] == "지엠에스이모빌리티(주)"
        assert created.json()["record"]["department"] == "가공3_BEV(GMS)"
        assert created.json()["record"]["writer"] == "김청구"

        assert client.post(f"/purchase-requests/{doc_no}/submit", headers=writer).status_code == 200
        approved = client.post(f"/purchase-requests/{doc_no}/approve", headers=approver, json={"name": "박승인"})
        assert approved.status_code == 200
        assert approved.json()["record"]["status"] == "부서승인"
        assert approved.json()["record"]["writer"] == "김청구"
        assert approved.json()["record"]["approver"] == "박승인"
        assert client.get("/purchase-requests", headers=purchase).json()[0]["id"] == doc_no
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
