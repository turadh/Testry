"""Approved cases become a Pytest script and run only against the selected environment."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fastapi.testclient import TestClient

from tests.conftest import login, register
from tests.test_cases import SAMPLE


def _headers(client: TestClient) -> dict[str, str]:
    register(client)
    return {"Authorization": f"Bearer {login(client)}"}


def _wait(client: TestClient, headers: dict[str, str], project_id: int, run_id: int) -> dict:
    for _ in range(80):
        response = client.get(f"/projects/{project_id}/runs/{run_id}", headers=headers)
        assert response.status_code == 200
        body = response.json()
        if body["status"] != "running":
            return body
        time.sleep(0.25)
    raise AssertionError("执行任务没有结束")


def test_unsafe_script_cannot_be_approved(client: TestClient) -> None:
    headers = _headers(client)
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
    assert environment.status_code == 201
    uploaded = client.post(
        f"/projects/{project_id}/specs/upload",
        headers=headers,
        files={"file": ("openapi.json", json.dumps(SAMPLE), "application/json")},
    )
    assert uploaded.status_code == 201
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
    assert script.status_code == 201
    assert script.json()["status"] == "pending_review"
    saved = client.put(
        f"/projects/{project_id}/scripts/{script.json()['id']}",
        headers=headers,
        json={"source": "import os\n\ndef test_bad(client):\n    os.system('echo no')\n"},
    )
    assert saved.json()["status"] == "pending_review"
    reviewed = client.post(
        f"/projects/{project_id}/scripts/{script.json()['id']}/review",
        headers=headers,
        json={"status": "approved"},
    )
    assert reviewed.status_code == 400
    blocked = client.post(
        f"/projects/{project_id}/runs",
        headers=headers,
        json={"environment_id": environment.json()["id"], "script_id": script.json()["id"]},
    )
    assert blocked.status_code == 400


def test_pytest_run_records_pass_and_failure(client: TestClient) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                payload = {}
            name = payload.get("name") if isinstance(payload, dict) else None
            code = 201 if isinstance(name, str) and 1 <= len(name) <= 100 else 422
            body = b"{}"
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        headers = _headers(client)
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
        environment = client.post(
            f"/projects/{project_id}/environments",
            headers=headers,
            json={
                "name": "本地",
                "base_url": f"http://127.0.0.1:{port}",
                "timeout_seconds": 5,
                "is_default": True,
            },
        )
        assert environment.status_code == 201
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
        assert uploaded.status_code == 201
        for case in created.json():
            approved = client.post(
                f"/projects/{project_id}/cases/{case['id']}/review",
                headers=headers,
                json={"status": "approved"},
            )
            assert approved.status_code == 200
        script = client.post(f"/projects/{project_id}/scripts/generate", headers=headers)
        assert script.status_code == 201
        script_id = script.json()["id"]
        changed = script.json()["source"].replace("'expected_status': 201", "'expected_status': 500", 1)
        saved = client.put(
            f"/projects/{project_id}/scripts/{script_id}",
            headers=headers,
            json={"source": changed},
        )
        assert saved.json()["version"] == 2
        reviewed = client.post(
            f"/projects/{project_id}/scripts/{script_id}/review",
            headers=headers,
            json={"status": "approved"},
        )
        assert reviewed.status_code == 200
        started = client.post(
            f"/projects/{project_id}/runs",
            headers=headers,
            json={"environment_id": environment.json()["id"], "script_id": script_id},
        )
        assert started.status_code == 201
        finished = _wait(client, headers, project_id, started.json()["id"])
        assert finished["status"] == "completed"
        assert finished["passed_count"] >= 1
        assert finished["failed_count"] == 1
        failed = next(item for item in finished["results"] if item["status"] == "failed")
        assert failed["error_text"]
        assert failed["response_text"]
        summary = client.get("/dashboard/summary", headers=headers)
        assert summary.json()["run_count"] == 1
        assert summary.json()["failed_count"] == 1
        assert summary.json()["automated_case_count"] >= 1
        assert summary.json()["open_defect_count"] == 0
    finally:
        server.shutdown()
