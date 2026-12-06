"""A failed call is explained as fact, inference, and something a person must confirm."""

import json

from fastapi.testclient import TestClient

from app.failure_analysis import analyze_record, merge_model_notes
from tests.conftest import login, register


def test_one_failure_is_not_called_a_code_defect() -> None:
    notes = analyze_record(422, None, '{"detail":"未登录"}', "AssertionError", 0)
    text = "\n".join(notes["facts"])
    assert "未登录" in text
    assert "代码缺陷" not in text
    assert any("推测" in line for line in notes["inferences"])
    assert any("不能认定代码缺陷" in line for line in notes["confirmations"])


def test_model_cannot_declare_a_confirmed_defect() -> None:
    record = analyze_record(422, 401, "{}", "", 0)
    merged = merge_model_notes(
        record,
        json.dumps(
            {"inferences": ["确认存在缺陷"], "confirmations": ["再确认登录要求"]},
            ensure_ascii=False,
        ),
    )
    assert merged["facts"] == record["facts"]
    assert all("确认存在缺陷" not in line for line in merged["inferences"])
    assert any("再确认登录要求" in line for line in merged["confirmations"])


def test_defect_stays_unconfirmed_until_a_person_updates_it(client: TestClient, db) -> None:
    register(client)
    headers = {"Authorization": f"Bearer {login(client)}"}
    project = client.post(
        "/projects",
        headers=headers,
        json={"name": "SmartKB", "slug": "smartkb", "base_url": "http://127.0.0.1:8000", "system_type": "web_api"},
    )
    project_id = project.json()["id"]
    from app.models.automation import TestRun, TestRunResult

    run = TestRun(
        project_id=project_id,
        environment_id=1,
        environment_name="本地",
        script_id=1,
        script_name="脚本",
        status="completed",
        log="1 failed",
        passed_count=0,
        failed_count=1,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    result = TestRunResult(
        run_id=run.id,
        case_code="TC-2",
        title="缺少必填字段 name",
        status="failed",
        request_text='{"method": "POST", "path": "/knowledge-bases", "body": {}}',
        response_text='{"detail":"未登录"}',
        error_text="AssertionError",
        duration_ms=20,
        actual_status=401,
        expected_status=422,
    )
    db.add(result)
    db.commit()
    db.refresh(result)

    analysis = client.post(
        f"/projects/{project_id}/results/{result.id}/analysis",
        headers=headers,
        json={"mode": "record"},
    )
    assert analysis.status_code == 201
    assert any("未登录" in line for line in analysis.json()["facts"])
    assert "代码缺陷" not in "\n".join(analysis.json()["facts"])

    draft = client.post(
        f"/projects/{project_id}/results/{result.id}/defect-draft",
        headers=headers,
    )
    assert draft.status_code == 200
    created = client.post(
        f"/projects/{project_id}/defects",
        headers=headers,
        json={
            "result_id": result.id,
            "title": draft.json()["title"],
            "description": draft.json()["description"],
            "steps": draft.json()["steps"],
            "severity": "medium",
            "priority": "p2",
        },
    )
    assert created.status_code == 201
    assert created.json()["status"] == "pending_confirm"
    assert created.json()["endpoint_path"] == "/knowledge-bases"
    summary = client.get("/dashboard/summary", headers=headers)
    assert summary.json()["open_defect_count"] == 1

    report = client.post(f"/projects/{project_id}/runs/{run.id}/report", headers=headers)
    assert report.status_code == 201
    assert "未登录" in report.json()["html"]
    assert report.json()["snapshot"]["failed"] == 1

    closed = client.patch(
        f"/projects/{project_id}/defects/{created.json()['id']}",
        headers=headers,
        json={
            "title": created.json()["title"],
            "description": "登录行为与文档不一致，先标成非缺陷，等确认后再开。",
            "steps": created.json()["steps"],
            "severity": "medium",
            "priority": "p2",
            "assignee": "",
            "status": "not_defect",
        },
    )
    assert closed.json()["status"] == "not_defect"
    assert client.get("/dashboard/summary", headers=headers).json()["open_defect_count"] == 0
    later = client.post(f"/projects/{project_id}/runs/{run.id}/report", headers=headers)
    compared = client.get(
        f"/projects/{project_id}/reports/compare",
        headers=headers,
        params={"left": report.json()["id"], "right": later.json()["id"]},
    )
    assert compared.status_code == 200
    assert compared.json()["open_defects_left"] == 1
    assert compared.json()["open_defects_right"] == 0
    found = client.get(f"/projects/{project_id}/defects", headers=headers, params={"q": "knowledge-bases"})
    assert found.json()[0]["code"] == "DF-1"
