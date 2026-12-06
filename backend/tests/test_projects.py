"""Projects stay isolated, and secret variables are not returned."""

from fastapi.testclient import TestClient

from tests.conftest import login, register


def _auth(client: TestClient, email: str = "tester@example.com") -> dict[str, str]:
    register(client, email)
    token = login(client, email)
    return {"Authorization": f"Bearer {token}"}


def _project(client: TestClient, headers: dict[str, str], slug: str = "smartkb") -> int:
    response = client.post(
        "/projects",
        headers=headers,
        json={
            "name": "SmartKB",
            "slug": slug,
            "description": "被测知识库",
            "system_type": "web_api",
            "base_url": "http://127.0.0.1:8000",
            "status": "active",
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_project_environment_and_secret(client: TestClient) -> None:
    headers = _auth(client)
    project_id = _project(client, headers)
    created = client.post(
        f"/projects/{project_id}/environments",
        headers=headers,
        json={
            "name": "本地环境",
            "base_url": "http://127.0.0.1:8000",
            "timeout_seconds": 10,
            "default_headers": {},
            "is_default": True,
        },
    )
    assert created.status_code == 201
    environment_id = created.json()["id"]
    secret = client.post(
        f"/projects/{project_id}/environments/{environment_id}/variables",
        headers=headers,
        json={"key": "API_TOKEN", "value": "super-secret", "is_secret": True},
    )
    assert secret.status_code == 201
    assert secret.json()["value"] is None
    listed = client.get(
        f"/projects/{project_id}/environments/{environment_id}/variables",
        headers=headers,
    )
    assert listed.json()[0]["value"] is None
    summary = client.get("/dashboard/summary", headers=headers)
    assert summary.json()["project_count"] == 1
    assert summary.json()["environment_count"] == 1
    assert summary.json()["case_count"] == 0


def test_other_user_cannot_see_project(client: TestClient) -> None:
    owner = _auth(client, "owner@example.com")
    project_id = _project(client, owner)
    other = _auth(client, "other@example.com")
    response = client.get(f"/projects/{project_id}", headers=other)
    assert response.status_code == 404


def test_bad_url_rejected(client: TestClient) -> None:
    headers = _auth(client)
    response = client.post(
        "/projects",
        headers=headers,
        json={
            "name": "Bad",
            "slug": "bad",
            "base_url": "not-a-url",
            "system_type": "web_api",
        },
    )
    assert response.status_code == 422
