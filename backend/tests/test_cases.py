"""Generated cases stay inside the documented status codes and fields."""

import json

from fastapi.testclient import TestClient

from tests.conftest import login, register

SAMPLE = {
    "openapi": "3.0.3",
    "paths": {
        "/knowledge-bases": {
            "post": {
                "summary": "创建知识库",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["name"],
                                "properties": {
                                    "name": {"type": "string", "minLength": 1, "maxLength": 100}
                                },
                            }
                        }
                    },
                },
                "responses": {
                    "201": {"description": "已创建"},
                    "422": {"description": "参数不正确"},
                },
            }
        }
    },
}


def _headers(client: TestClient) -> dict[str, str]:
    register(client)
    return {"Authorization": f"Bearer {login(client)}"}


def _endpoint(client: TestClient, headers: dict[str, str]) -> tuple[int, int]:
    project = client.post(
        "/projects",
        headers=headers,
        json={
            "name": "SmartKB",
            "slug": "smartkb",
            "base_url": "http://127.0.0.1:8000",
            "system_type": "web_api",
        },
    )
    project_id = project.json()["id"]
    uploaded = client.post(
        f"/projects/{project_id}/specs/upload",
        headers=headers,
        files={"file": ("openapi.json", json.dumps(SAMPLE), "application/json")},
    )
    assert uploaded.status_code == 201
    endpoint_id = client.get(f"/projects/{project_id}/endpoints", headers=headers).json()[0]["id"]
    return project_id, endpoint_id


def test_contract_cases_use_documented_statuses(client: TestClient) -> None:
    headers = _headers(client)
    project_id, endpoint_id = _endpoint(client, headers)
    created = client.post(
        f"/projects/{project_id}/endpoints/{endpoint_id}/generate",
        headers=headers,
        json={"mode": "contract"},
    )
    assert created.status_code == 200
    statuses = {item["expected_status"] for item in created.json()}
    assert statuses <= {201, 422}
    assert all(item["status"] == "pending_review" for item in created.json())
    assert all(item["basis"] == "fact" for item in created.json())
    titles = [item["title"] for item in created.json()]
    assert any("成功" in title for title in titles)
    assert any("缺少必填字段" in title for title in titles)
    assert any("超过" in title for title in titles)
    points = client.get(
        f"/projects/{project_id}/endpoints/{endpoint_id}/test-points",
        headers=headers,
    )
    assert any(point["source"] == "inference" for point in points.json())


def test_ai_cases_outside_the_document_are_rejected(client: TestClient, monkeypatch) -> None:
    headers = _headers(client)
    project_id, endpoint_id = _endpoint(client, headers)
    saved = client.put(
        "/ai-config",
        headers=headers,
        json={"base_url": "http://127.0.0.1:9/v1", "api_key": "secret-key", "model_name": "demo"},
    )
    assert saved.status_code == 200
    assert saved.json()["has_key"] is True
    assert "secret-key" not in saved.text

    def fake_chat(*args, **kwargs):
        return json.dumps(
            {"cases": [{"title": "未登录", "test_type": "auth", "expected_status": 401, "request": {}}]}
        )

    monkeypatch.setattr("app.routers.cases.chat_completion", fake_chat)
    response = client.post(
        f"/projects/{project_id}/endpoints/{endpoint_id}/generate",
        headers=headers,
        json={"mode": "ai"},
    )
    assert response.status_code == 400


def test_edit_and_approve(client: TestClient) -> None:
    headers = _headers(client)
    project_id, endpoint_id = _endpoint(client, headers)
    created = client.post(
        f"/projects/{project_id}/endpoints/{endpoint_id}/generate",
        headers=headers,
        json={"mode": "contract"},
    )
    case_id = created.json()[0]["id"]
    updated = client.patch(
        f"/projects/{project_id}/cases/{case_id}",
        headers=headers,
        json={
            "title": "人工修改后的标题",
            "steps": "按修改后的步骤执行",
            "assertion": "状态码符合文档",
            "expected_status": 201,
            "priority": "p1",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "人工修改后的标题"
    reviewed = client.post(
        f"/projects/{project_id}/cases/{case_id}/review",
        headers=headers,
        json={"status": "approved"},
    )
    assert reviewed.json()["status"] == "approved"
