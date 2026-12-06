"""OpenAPI import stays inside the project's configured address."""

import json

from fastapi.testclient import TestClient

from tests.conftest import login, register

SAMPLE = {
    "openapi": "3.0.3",
    "paths": {
        "/health": {
            "get": {
                "summary": "健康检查",
                "tags": ["system"],
                "responses": {"200": {"description": "正常", "content": {"application/json": {"schema": {"type": "object"}}}}},
            }
        },
        "/knowledge-bases": {
            "post": {
                "summary": "创建知识库",
                "tags": ["knowledge"],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["name"],
                                "properties": {"name": {"type": "string"}},
                            }
                        }
                    },
                },
                "responses": {"201": {"description": "已创建"}},
            }
        },
    },
}


def _auth(client: TestClient) -> dict[str, str]:
    register(client)
    return {"Authorization": f"Bearer {login(client)}"}


def _project(client: TestClient, headers: dict[str, str]) -> int:
    response = client.post(
        "/projects",
        headers=headers,
        json={
            "name": "SmartKB",
            "slug": "smartkb",
            "base_url": "http://127.0.0.1:8000",
            "system_type": "web_api",
        },
    )
    assert response.status_code == 201
    project_id = response.json()["id"]
    environment = client.post(
        f"/projects/{project_id}/environments",
        headers=headers,
        json={"name": "本地", "base_url": "http://127.0.0.1:8000", "is_default": True},
    )
    assert environment.status_code == 201
    return project_id


def test_upload_and_filter(client: TestClient) -> None:
    headers = _auth(client)
    project_id = _project(client, headers)
    uploaded = client.post(
        f"/projects/{project_id}/specs/upload",
        headers=headers,
        files={"file": ("openapi.json", json.dumps(SAMPLE), "application/json")},
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["endpoint_count"] == 2
    listed = client.get(
        f"/projects/{project_id}/endpoints",
        headers=headers,
        params={"method": "POST", "tag": "knowledge"},
    )
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["path"] == "/knowledge-bases"
    assert listed.json()[0]["parameters"][0]["location"] == "body"
    summary = client.get("/dashboard/summary", headers=headers)
    assert summary.json()["endpoint_count"] == 2


def test_bad_document(client: TestClient) -> None:
    headers = _auth(client)
    project_id = _project(client, headers)
    response = client.post(
        f"/projects/{project_id}/specs/upload",
        headers=headers,
        files={"file": ("notes.txt", b"not-json", "text/plain")},
    )
    assert response.status_code == 400


def test_url_outside_project_is_rejected(client: TestClient, monkeypatch) -> None:
    headers = _auth(client)
    project_id = _project(client, headers)

    def fail_download(url: str, timeout: float = 10):
        raise AssertionError("should not download")

    monkeypatch.setattr("app.routers.apis.download_json", fail_download)
    response = client.post(
        f"/projects/{project_id}/specs/url",
        headers=headers,
        json={"url": "http://example.com/openapi.json"},
    )
    assert response.status_code == 400


def test_url_import_and_debug(client: TestClient, monkeypatch) -> None:
    headers = _auth(client)
    project_id = _project(client, headers)
    monkeypatch.setattr("app.routers.apis.download_json", lambda url, timeout=10: SAMPLE)
    imported = client.post(
        f"/projects/{project_id}/specs/url",
        headers=headers,
        json={"url": "http://127.0.0.1:8000/openapi.json", "name": "SmartKB"},
    )
    assert imported.status_code == 201
    endpoint_id = client.get(f"/projects/{project_id}/endpoints", headers=headers, params={"q": "health"}).json()[0]["id"]
    environment_id = client.get(f"/projects/{project_id}/environments", headers=headers).json()[0]["id"]

    def fake_send(url, method, headers, query, body, timeout):
        assert url == "http://127.0.0.1:8000/health"
        assert method == "GET"
        return 200, {"content-type": "application/json"}, '{"status":"ok"}', None, 12

    monkeypatch.setattr("app.routers.apis.send_request", fake_send)
    result = client.post(
        f"/projects/{project_id}/endpoints/{endpoint_id}/debug",
        headers=headers,
        json={"environment_id": environment_id},
    )
    assert result.status_code == 200
    assert result.json()["status_code"] == 200
    assert result.json()["body"] == '{"status":"ok"}'
