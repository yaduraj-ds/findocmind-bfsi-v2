from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.main import app
from core.auth import seed_default_users
from core.database import Base, get_db


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    test_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestSessionLocal = sessionmaker(
        bind=test_engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    Base.metadata.create_all(bind=test_engine)

    with TestSessionLocal() as db:
        seed_default_users(db)

    def _override_get_db() -> Generator[Session, None, None]:
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _login(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def test_login_and_me(client: TestClient) -> None:
    token = _login(client, "admin@apexbfsi.local", "Admin@123")
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "admin@apexbfsi.local"
    assert data["role"] == "admin"


def test_login_invalid_password(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@apexbfsi.local", "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_rbac_blocks_non_admin_user_listing(client: TestClient) -> None:
    support_token = _login(client, "support@apexbfsi.local", "Support@123")
    response = client.get(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {support_token}"},
    )
    assert response.status_code == 403


def test_admin_can_create_and_update_user(client: TestClient) -> None:
    admin_token = _login(client, "admin@apexbfsi.local", "Admin@123")
    headers = {"Authorization": f"Bearer {admin_token}"}

    create_resp = client.post(
        "/api/v1/auth/users",
        headers=headers,
        json={
            "email": "new.auditor@apexbfsi.local",
            "full_name": "Neha Verma",
            "password": "Password@123",
            "role": "underwriter_analyst",
        },
    )
    assert create_resp.status_code == 201
    user_id = create_resp.json()["id"]

    update_resp = client.patch(
        f"/api/v1/auth/users/{user_id}",
        headers=headers,
        json={"role": "compliance_auditor", "is_active": True},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["role"] == "compliance_auditor"