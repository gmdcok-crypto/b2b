"""영업 입고처 API."""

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
def client():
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
    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def auth_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)
    monkeypatch.setenv("AUTH_USERNAME", "gstec")
    monkeypatch.setenv("AUTH_PASSWORD", "secret-pass")
    monkeypatch.setenv("AUTH_DISPLAY_NAME", "지에스관리")
    monkeypatch.setenv("AUTH_STAFF_USERNAME", "buyer")
    monkeypatch.setenv("AUTH_STAFF_PASSWORD", "secret-pass")
    monkeypatch.setenv("AUTH_STAFF_DISPLAY_NAME", "김구매")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _login(client: TestClient) -> dict[str, str]:
    response = client.post("/auth/login", json={"username": "buyer", "password": "secret-pass"})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_receiving_location_crud(client: TestClient, auth_env: None) -> None:
    headers = _login(client)
    # ensure companies exist
    assert client.get("/companies", headers=headers).status_code == 200

    created = client.post(
        "/receiving-locations",
        headers=headers,
        json={
            "code": "23016",
            "address": "RAMOS ARIZPE ENGINE#2 (23016)",
            "company": "GMS",
            "loc_type": "Ship To",
        },
    )
    assert created.status_code == 201
    assert created.json()["record"]["code"] == "23016"
    assert "RAMOS" in created.json()["record"]["address"]

    listed = client.get("/receiving-locations", headers=headers)
    assert any(row["code"] == "23016" for row in listed.json())

    updated = client.patch(
        "/receiving-locations/23016",
        headers=headers,
        json={
            "address": "RAMOS ARIZPE ENGINE#2",
            "company": "지엠에스이모빌리티(주)",
            "loc_type": "Ship To",
            "use": "사용",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["record"]["address"] == "RAMOS ARIZPE ENGINE#2"

    deleted = client.delete("/receiving-locations/23016", headers=headers)
    assert deleted.status_code == 200
    assert client.get("/receiving-locations", headers=headers).json() == []
