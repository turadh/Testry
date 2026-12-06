"""SQLite app for API tests. The real app uses PostgreSQL."""

from __future__ import annotations

import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret-at-least-32-characters-long"

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import Base, SessionLocal, engine, get_db
from app.main import app

get_settings.cache_clear()


@pytest.fixture()
def db() -> Generator[Session, None, None]:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db: Session) -> Generator[TestClient, None, None]:
    def override_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def register(client: TestClient, email: str = "tester@example.com") -> dict:
    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "display_name": "测试员",
            "password": "testpass1",
        },
    )
    assert response.status_code == 201
    return response.json()


def login(client: TestClient, email: str = "tester@example.com") -> str:
    response = client.post(
        "/auth/login",
        json={"email": email, "password": "testpass1"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]
