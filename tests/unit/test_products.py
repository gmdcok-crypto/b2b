"""제품·회사 API."""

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
def product_client():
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
    client = TestClient(app)
    yield client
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


def test_companies_and_product_roundtrip(product_client: TestClient, auth_env: None) -> None:
    headers = _login(product_client)
    companies = product_client.get("/companies", headers=headers)
    assert companies.status_code == 200
    names = [row["name"] for row in companies.json()]
    assert "(주)지에스테크" in names
    assert "지엠에스이모빌리티(주)" in names

    created = product_client.post(
        "/products",
        headers=headers,
        json={"code": "96518396", "name": "OIL PAN", "company": "(주)지에스테크", "unit": "EA"},
    )
    assert created.status_code == 201
    assert created.json()["record"]["company"] == "(주)지에스테크"
    assert created.json()["record"]["code"] == "96518396"

    listed = product_client.get("/products", headers=headers)
    assert any(row["code"] == "96518396" for row in listed.json())

    assert product_client.post(
        "/items",
        headers=headers,
        json={"code": "86518396", "name": "BRACKET ASM-RAD", "unit": "EA", "group": "양산품"},
    ).status_code == 201
    bom = product_client.put(
        "/products/96518396/bom",
        headers=headers,
        json={"note": "test", "lines": [{"code": "86518396", "qty_per": 1}]},
    )
    assert bom.status_code == 200
    assert bom.json()["record"]["lines"][0]["code"] == "86518396"
    assert bom.json()["record"]["lines"][0]["qty_per"] == 1
    got = product_client.get("/products/96518396/bom", headers=headers)
    assert got.status_code == 200
    assert len(got.json()["lines"]) == 1
