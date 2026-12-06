"""Owners are isolated, and a broken Pytest run is recorded instead of crashing the API."""

import time

from fastapi.testclient import TestClient

from tests.conftest import login, register
from tests.test_cases import SAMPLE
import json


def _headers(client: TestClient, email: str) -> dict[str, str]:
    register(client, email)
    return {"Authorization": f"Bearer {login(client, email)}"}


def _wait(client: TestClient, headers: dict[str, str], project_id: int, run_id: int) -> dict:
    for _ in range(40):
        response = client.get(f"/projects/{project_id}/runs/{run_id}", headers=headers)
        body = response.json()
        if body["status"] != "running":
            return body
        time.sleep(0.1)
    raise AssertionError("执行任务没有结束")


def test_other_user_cannot_read_scripts_runs_or_reports(client: TestClient) -> None:
    owner = _headers(client, "owner@example.com")
    project = client.post(
        "/projects",
        headers=owner,
        json={"name": "SmartKB", "slug": "smartkb", "base_url": "http://127.0.0.1:8000", "system_type": "web_api"},
    )
    project_id = project.json()["id"]
    other = _headers(client, "other@example.com")
    for path in ("scripts", "runs", "defects", "reports"):
        response = client.get(f"/projects/{project_id}/{path}", headers=other)
        assert response.status_code == 404


def test_pytest_startup_failure_is_saved_and_can_be_retried(client: TestClient, monkeypatch) -> None:
    headers = _headers(client, "runner@example.com")
    project = client.post(
        "/projects",
        headers=headers,
        json={"name": "SmartKB", "slug": "smartkb", "base_url": "http://127.0.0.1:8000", "system_type": "web_api"},
    )
    project_id = project.json()["id"]
    environment = client.post(
        f"/projects/{project_id}/environments",
        headers=headers,
        json={"name": "本地", "base_url": "http://127.0.0.1:8000", "is_default": True},
    )
    uploaded = client.post(
        f"/projects/{project_id}/specs/upload",
        headers=headers,
        files={"file": ("openapi.json", json.dumps(SAMPLE), "application/json")},
    )
    endpoint_id = client.get(f"/projects/{project_id}/endpoints", headers=headers).json()[0]["id"]
    created = client.post(
        f"/projects/{project_id}/endpoints/{endpoint_id}/generate",
        headers=headers,
        json={"mode": "contract"},
    )
    case_id = created.json()[0]["id"]
    client.post(
        f"/projects/{project_id}/cases/{case_id}/review",
        headers=headers,
        json={"status": "approved"},
    )
    script = client.post(f"/projects/{project_id}/scripts/generate", headers=headers)
    client.post(
        f"/projects/{project_id}/scripts/{script.json()['id']}/review",
        headers=headers,
        json={"status": "approved"},
    )

    def cannot_start(*args, **kwargs):
        raise OSError("pytest 无法启动")

    monkeypatch.setattr("app.runner.subprocess.Popen", cannot_start)
    started = client.post(
        f"/projects/{project_id}/runs",
        headers=headers,
        json={"environment_id": environment.json()["id"], "script_id": script.json()["id"]},
    )
    assert started.status_code == 201
    assert uploaded.status_code == 201
    failed = _wait(client, headers, project_id, started.json()["id"])
    assert failed["status"] == "failed"
    assert "pytest 无法启动" in failed["log"]
    retried = client.post(f"/projects/{project_id}/runs/{started.json()['id']}/retry", headers=headers)
    assert retried.status_code == 201
    assert retried.json()["id"] != started.json()["id"]
    again = _wait(client, headers, project_id, retried.json()["id"])
    assert again["status"] == "failed"
    assert client.get("/health").status_code == 200
