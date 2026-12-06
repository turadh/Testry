"""Login is required before any project data can be read."""

from fastapi.testclient import TestClient

from tests.conftest import login, register


def test_register_and_me(client: TestClient) -> None:
    register(client)
    token = login(client)
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["email"] == "tester@example.com"


def test_duplicate_email(client: TestClient) -> None:
    register(client)
    response = client.post(
        "/auth/register",
        json={
            "email": "tester@example.com",
            "display_name": "另一个人",
            "password": "testpass1",
        },
    )
    assert response.status_code == 409


def test_weak_password_rejected(client: TestClient) -> None:
    response = client.post(
        "/auth/register",
        json={
            "email": "weak@example.com",
            "display_name": "弱密码",
            "password": "longpassword",
        },
    )
    assert response.status_code == 422


def test_projects_require_login(client: TestClient) -> None:
    assert client.get("/projects").status_code == 401
