import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db.base import Base
from app.main import app
from app.routers.suppliers import db_session

SECRET = "test-secret-value-with-32-bytes!!"


@pytest.fixture
def buyer_client(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[db_session] = override
    monkeypatch.setenv("JWT_SECRET", SECRET)
    monkeypatch.setenv("AUTH_USERNAME", "gstec")
    monkeypatch.setenv("AUTH_PASSWORD", "secret-pass")
    monkeypatch.setenv("AUTH_DISPLAY_NAME", "지에스관리")
    monkeypatch.setenv("AUTH_STAFF_USERNAME", "buyer")
    monkeypatch.setenv("AUTH_STAFF_PASSWORD", "staff-pass")
    monkeypatch.setenv("AUTH_STAFF_DISPLAY_NAME", "김구매")
    get_settings.cache_clear()
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()
    get_settings.cache_clear()


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def _ensure_approver(client: TestClient, headers: dict[str, str]) -> None:
    created = client.post(
        "/buyers",
        headers=headers,
        json={"username": "approver", "name": "이승인", "role": "승인자", "password": "approve-pass"},
    )
    assert created.status_code == 201


def test_gstec_is_admin(buyer_client: TestClient) -> None:
    response = buyer_client.post("/auth/login", json={"username": "gstec", "password": "secret-pass"})
    assert response.status_code == 200
    assert response.json()["role"] == "admin"
    assert response.json()["roleLabel"] == "관리자"


def test_list_seeded_buyers(buyer_client: TestClient) -> None:
    headers = _login(buyer_client, "gstec", "secret-pass")
    rows = buyer_client.get("/buyers", headers=headers).json()
    assert {row["username"] for row in rows} == {"gstec", "buyer"}
    assert {row["role"] for row in rows} == {"관리자", "담당"}


def test_staff_cannot_manage_accounts(buyer_client: TestClient) -> None:
    headers = _login(buyer_client, "buyer", "staff-pass")
    denied = buyer_client.get("/buyers", headers=headers)
    assert denied.status_code == 403


def test_create_approver_in_db(buyer_client: TestClient) -> None:
    headers = _login(buyer_client, "gstec", "secret-pass")
    _ensure_approver(buyer_client, headers)
    login = buyer_client.post("/auth/login", json={"username": "approver", "password": "approve-pass"})
    assert login.status_code == 200
    assert login.json()["role"] == "approver"


def test_create_and_login_new_buyer(buyer_client: TestClient) -> None:
    headers = _login(buyer_client, "gstec", "secret-pass")
    created = buyer_client.post(
        "/buyers",
        headers=headers,
        json={"username": "staff2", "name": "박담당", "role": "담당", "use": "사용", "password": "password1"},
    )
    assert created.status_code == 201
    assert created.json()["record"]["name"] == "박담당"
    login = buyer_client.post("/auth/login", json={"username": "staff2", "password": "password1"})
    assert login.status_code == 200
    assert login.json()["role"] == "buyer"


def test_cannot_stop_last_approver(buyer_client: TestClient) -> None:
    headers = _login(buyer_client, "gstec", "secret-pass")
    _ensure_approver(buyer_client, headers)
    denied = buyer_client.patch(
        "/buyers/approver",
        headers=headers,
        json={"username": "approver", "name": "이승인", "role": "승인자", "use": "중지", "password": ""},
    )
    assert denied.status_code == 400
    assert denied.json()["code"] == "invalid_role"


def test_cannot_stop_last_admin(buyer_client: TestClient) -> None:
    headers = _login(buyer_client, "gstec", "secret-pass")
    denied = buyer_client.patch(
        "/buyers/gstec",
        headers=headers,
        json={"username": "gstec", "name": "지에스관리", "role": "담당", "use": "사용", "password": ""},
    )
    assert denied.status_code == 400
    assert denied.json()["code"] == "invalid_role"


def test_change_password_and_role(buyer_client: TestClient) -> None:
    headers = _login(buyer_client, "gstec", "secret-pass")
    _ensure_approver(buyer_client, headers)
    buyer_client.post(
        "/buyers",
        headers=headers,
        json={"username": "boss2", "name": "최승인", "role": "승인자", "password": "password1"},
    )
    changed = buyer_client.post(
        "/buyers/boss2/password",
        headers=headers,
        json={"password": "password2"},
    )
    assert changed.status_code == 200
    assert buyer_client.post("/auth/login", json={"username": "boss2", "password": "password1"}).status_code == 401
    assert buyer_client.post("/auth/login", json={"username": "boss2", "password": "password2"}).status_code == 200
    updated = buyer_client.patch(
        "/buyers/boss2",
        headers=headers,
        json={"username": "boss2", "name": "최승인", "role": "담당", "use": "사용", "password": ""},
    )
    assert updated.status_code == 200
    assert updated.json()["record"]["role"] == "담당"


def test_env_password_does_not_overwrite_managed_password(buyer_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    headers = _login(buyer_client, "gstec", "secret-pass")
    buyer_client.post(
        "/buyers/gstec/password",
        headers=headers,
        json={"password": "changed-pass"},
    )
    monkeypatch.setenv("AUTH_PASSWORD", "secret-pass")
    monkeypatch.setenv("AUTH_USERNAME", "")
    get_settings.cache_clear()
    assert buyer_client.post("/auth/login", json={"username": "gstec", "password": "secret-pass"}).status_code == 401
    again = buyer_client.post("/auth/login", json={"username": "gstec", "password": "changed-pass"})
    assert again.status_code == 200
    assert again.json()["role"] == "admin"

def test_admin_can_rename_other_account_and_login_with_new_id(buyer_client: TestClient) -> None:
    headers = _login(buyer_client, "gstec", "secret-pass")
    created = buyer_client.post(
        "/buyers",
        headers=headers,
        json={"username": "staff3", "name": "최담당", "role": "담당", "use": "사용", "password": "password1"},
    )
    assert created.status_code == 201

    dup = buyer_client.patch(
        "/buyers/staff3",
        headers=headers,
        json={"username": "buyer", "name": "최담당", "role": "담당", "use": "사용", "password": ""},
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "duplicate_username"

    renamed = buyer_client.patch(
        "/buyers/staff3",
        headers=headers,
        json={"username": "staff4", "name": "최담당", "role": "담당", "use": "사용", "password": ""},
    )
    assert renamed.status_code == 200
    assert renamed.json()["record"]["username"] == "staff4"

    old_login = buyer_client.post("/auth/login", json={"username": "staff3", "password": "password1"})
    assert old_login.status_code == 401
    new_login = buyer_client.post("/auth/login", json={"username": "staff4", "password": "password1"})
    assert new_login.status_code == 200


def test_requisition_group_can_be_saved(buyer_client: TestClient) -> None:
    headers = _login(buyer_client, "gstec", "secret-pass")
    created = buyer_client.post(
        "/buyers",
        headers=headers,
        json={
            "username": "order",
            "name": "구매청구담당",
            "role": "담당",
            "group": "구매청구",
            "reqCompany": "전체",
            "reqDept": "전체",
            "use": "사용",
            "password": "password1",
        },
    )
    assert created.status_code == 201
    assert created.json()["record"]["group"] == "구매청구"
    login = buyer_client.post("/auth/login", json={"username": "order", "password": "password1"})
    assert login.status_code == 200
    assert login.json()["group"] == "구매청구"

    rejected = buyer_client.post(
        "/buyers",
        headers=headers,
        json={"username": "badgroup", "name": "잘못된그룹", "role": "담당", "group": "없는그룹", "password": "password1"},
    )
    assert rejected.status_code == 400
    assert rejected.json()["code"] == "invalid_group"


def test_admin_cannot_rename_own_account(buyer_client: TestClient) -> None:
    headers = _login(buyer_client, "gstec", "secret-pass")
    denied = buyer_client.patch(
        "/buyers/gstec",
        headers=headers,
        json={"username": "gstec2", "name": "지에스관리", "role": "admin", "use": "사용", "password": ""},
    )
    assert denied.status_code == 409
