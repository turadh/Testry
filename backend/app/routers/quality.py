"""Failure analysis, confirmed defects, and HTML reports."""

from __future__ import annotations

import html
import json
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user, owned_project
from app.failure_analysis import analyze_record, merge_model_notes
from app.llm import ModelError, chat_completion
from app.models.api import ApiEndpoint
from app.models.automation import TestRun, TestRunResult
from app.models.cases import AiConfig
from app.models.project import TestProject
from app.models.quality import Defect, FailureAnalysis, TestReport
from app.models.user import User
from app.openapi_parse import loads
from app.schemas.quality import (
    AnalysisPublic,
    AnalysisWrite,
    ComparePublic,
    DefectDraft,
    DefectPublic,
    DefectUpdate,
    DefectWrite,
    ReportPublic,
    ReportSummary,
)
from app.security import decrypt_secret

router = APIRouter()
OPEN_STATUSES = ("pending_confirm", "to_fix", "fixing", "retest")


def _lines(text: str) -> list[str]:
    return [line for line in text.split("\n") if line]


def _join(lines: list[str]) -> str:
    return "\n".join(lines)


def _path_of(request_text: str) -> str:
    loaded = loads(request_text, {})
    if isinstance(loaded, dict):
        return str(loaded.get("path") or "")
    return ""


def _owned_result(db: Session, user: User, project_id: int, result_id: int) -> tuple[TestRun, TestRunResult]:
    owned_project(db, user, project_id)
    result = db.get(TestRunResult, result_id)
    run = db.get(TestRun, result.run_id) if result is not None else None
    if result is None or run is None or run.project_id != project_id:
        raise HTTPException(status_code=404, detail="执行结果不存在")
    return run, result


def _public_analysis(row: FailureAnalysis) -> AnalysisPublic:
    return AnalysisPublic(
        id=row.id,
        result_id=row.result_id,
        facts=_lines(row.facts),
        inferences=_lines(row.inferences),
        confirmations=_lines(row.confirmations),
        source=row.source,
        created_at=row.created_at,
    )


def _public_defect(row: Defect) -> DefectPublic:
    return DefectPublic(
        id=row.id,
        project_id=row.project_id,
        code=row.code,
        title=row.title,
        endpoint_path=row.endpoint_path,
        case_code=row.case_code,
        result_id=row.result_id,
        description=row.description,
        steps=row.steps,
        request_text=row.request_text,
        actual_result=row.actual_result,
        expected_result=row.expected_result,
        error_log=row.error_log,
        severity=row.severity,
        priority=row.priority,
        creator_name=row.creator_name,
        assignee=row.assignee,
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _same_path_count(db: Session, project_id: int, path: str) -> int:
    if not path:
        return 0
    return (
        db.scalar(
            select(func.count())
            .select_from(Defect)
            .where(
                Defect.project_id == project_id,
                Defect.endpoint_path == path,
                Defect.status.in_(OPEN_STATUSES),
            )
        )
        or 0
    )


def _notes_for(result: TestRunResult, historical_count: int) -> dict[str, list[str]]:
    return analyze_record(
        result.expected_status,
        result.actual_status,
        result.response_text,
        result.error_text,
        historical_count,
    )


@router.post(
    "/projects/{project_id}/results/{result_id}/analysis",
    response_model=AnalysisPublic,
    status_code=201,
)
def create_analysis(
    project_id: int,
    result_id: int,
    body: AnalysisWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> AnalysisPublic:
    _run, result = _owned_result(db, user, project_id, result_id)
    if result.status not in {"failed", "error"}:
        raise HTTPException(status_code=400, detail="只有失败或错误的结果可以分析")
    path = _path_of(result.request_text)
    notes = _notes_for(result, _same_path_count(db, project_id, path))
    source = "record"
    if body.mode == "ai":
        config = db.scalar(select(AiConfig).where(AiConfig.owner_id == user.id))
        if config is None or not config.api_key_stored:
            raise HTTPException(status_code=400, detail="还没有配置模型")
        prompt = {
            "facts": notes["facts"],
            "instruction": "只补充推测和待确认事项。不要断言存在代码缺陷。",
        }
        try:
            content = chat_completion(
                config.base_url,
                decrypt_secret(config.api_key_stored),
                config.model_name,
                config.timeout_seconds,
                config.temperature,
                config.max_tokens,
                [
                    {"role": "system", "content": "返回 JSON，键为 inferences 和 confirmations，值是字符串数组。"},
                    {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
                ],
            )
            notes = merge_model_notes(notes, content)
        except (ModelError, ValueError) as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        source = "ai"
    db.execute(delete(FailureAnalysis).where(FailureAnalysis.result_id == result.id))
    row = FailureAnalysis(
        project_id=project_id,
        result_id=result.id,
        facts=_join(notes["facts"]),
        inferences=_join(notes["inferences"]),
        confirmations=_join(notes["confirmations"]),
        source=source,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _public_analysis(row)


@router.get("/projects/{project_id}/results/{result_id}/analysis", response_model=AnalysisPublic)
def get_analysis(
    project_id: int,
    result_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> AnalysisPublic:
    _owned_result(db, user, project_id, result_id)
    row = db.scalar(
        select(FailureAnalysis)
        .where(FailureAnalysis.project_id == project_id, FailureAnalysis.result_id == result_id)
        .order_by(FailureAnalysis.id.desc())
    )
    if row is None:
        raise HTTPException(status_code=404, detail="还没有分析结果")
    return _public_analysis(row)


@router.post("/projects/{project_id}/results/{result_id}/defect-draft", response_model=DefectDraft)
def defect_draft(
    project_id: int,
    result_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> DefectDraft:
    _run, result = _owned_result(db, user, project_id, result_id)
    path = _path_of(result.request_text)
    saved = db.scalar(
        select(FailureAnalysis)
        .where(FailureAnalysis.result_id == result.id)
        .order_by(FailureAnalysis.id.desc())
    )
    notes = (
        {
            "facts": _lines(saved.facts),
            "inferences": _lines(saved.inferences),
            "confirmations": _lines(saved.confirmations),
        }
        if saved is not None
        else _notes_for(result, _same_path_count(db, project_id, path))
    )
    similar = []
    if path:
        rows = db.scalars(
            select(Defect)
            .where(Defect.project_id == project_id, Defect.endpoint_path == path)
            .order_by(Defect.id.desc())
            .limit(5)
        )
        similar = [{"code": row.code, "title": row.title, "status": row.status} for row in rows]
    expected = f"状态码 {result.expected_status}" if result.expected_status is not None else "见用例"
    actual = result.response_text.strip() or "没有响应正文"
    if result.actual_status is not None:
        actual = f"状态码 {result.actual_status}。{actual}"
    return DefectDraft(
        title=f"{result.case_code} {result.title}".strip()[:200],
        description="待确认。\n" + _join(notes["facts"] + notes["confirmations"]),
        steps="按下面的请求再执行一次。推测内容需要人工确认后才能写成缺陷原因。\n" + result.request_text[:2000],
        endpoint_path=path,
        case_code=result.case_code,
        request_text=result.request_text,
        actual_result=actual[:4000],
        expected_result=expected,
        error_log=result.error_text[:4000],
        similar=similar,
    )


@router.get("/projects/{project_id}/defects", response_model=list[DefectPublic])
def list_defects(
    project_id: int,
    q: str = "",
    status: str = "",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[DefectPublic]:
    owned_project(db, user, project_id)
    query = select(Defect).where(Defect.project_id == project_id)
    if status:
        query = query.where(Defect.status == status)
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.where(or_(Defect.title.like(like), Defect.code.like(like), Defect.endpoint_path.like(like)))
    rows = db.scalars(query.order_by(Defect.id.desc()))
    return [_public_defect(row) for row in rows]


@router.post("/projects/{project_id}/defects", response_model=DefectPublic, status_code=201)
def create_defect(
    project_id: int,
    body: DefectWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> DefectPublic:
    owned_project(db, user, project_id)
    path = ""
    case_code = ""
    request_text = ""
    actual = ""
    expected = ""
    error_log = ""
    if body.result_id is not None:
        _run, result = _owned_result(db, user, project_id, body.result_id)
        path = _path_of(result.request_text)
        case_code = result.case_code
        request_text = result.request_text
        actual = result.response_text
        if result.actual_status is not None:
            actual = f"状态码 {result.actual_status}\n{actual}"
        expected = f"状态码 {result.expected_status}" if result.expected_status is not None else ""
        error_log = result.error_text
    count = db.scalar(select(func.count()).select_from(Defect).where(Defect.project_id == project_id)) or 0
    row = Defect(
        project_id=project_id,
        code=f"DF-{int(count) + 1}",
        title=body.title.strip(),
        endpoint_path=path,
        case_code=case_code,
        result_id=body.result_id,
        description=body.description.strip(),
        steps=body.steps.strip(),
        request_text=request_text,
        actual_result=actual,
        expected_result=expected,
        error_log=error_log,
        severity=body.severity,
        priority=body.priority,
        creator_name=user.display_name,
        assignee=body.assignee,
        status="pending_confirm",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _public_defect(row)


@router.patch("/projects/{project_id}/defects/{defect_id}", response_model=DefectPublic)
def update_defect(
    project_id: int,
    defect_id: int,
    body: DefectUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> DefectPublic:
    owned_project(db, user, project_id)
    row = db.get(Defect, defect_id)
    if row is None or row.project_id != project_id:
        raise HTTPException(status_code=404, detail="缺陷不存在")
    row.title = body.title.strip()
    row.description = body.description.strip()
    row.steps = body.steps.strip()
    row.severity = body.severity
    row.priority = body.priority
    row.assignee = body.assignee.strip()
    row.status = body.status
    row.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(row)
    return _public_defect(row)


def _snapshot(db: Session, project: TestProject, run: TestRun, user: User) -> dict:
    results = list(db.scalars(select(TestRunResult).where(TestRunResult.run_id == run.id).order_by(TestRunResult.id)))
    paths = {_path_of(item.request_text) for item in results if _path_of(item.request_text)}
    endpoint_total = (
        db.scalar(select(func.count()).select_from(ApiEndpoint).where(ApiEndpoint.project_id == project.id)) or 0
    )
    failures = [
        {
            "code": item.case_code,
            "title": item.title,
            "request": item.request_text[:2000],
            "response": item.response_text[:2000],
            "error": item.error_text[:2000],
        }
        for item in results
        if item.status in {"failed", "error"}
    ]
    analyses = []
    for item in results:
        row = db.scalar(
            select(FailureAnalysis)
            .where(FailureAnalysis.result_id == item.id)
            .order_by(FailureAnalysis.id.desc())
        )
        if row is not None:
            analyses.append(
                {
                    "code": item.case_code,
                    "facts": _lines(row.facts),
                    "inferences": _lines(row.inferences),
                    "confirmations": _lines(row.confirmations),
                }
            )
    total = len(results)
    passed = sum(1 for item in results if item.status == "passed")
    open_defects = (
        db.scalar(
            select(func.count())
            .select_from(Defect)
            .where(Defect.project_id == project.id, Defect.status.in_(OPEN_STATUSES))
        )
        or 0
    )
    return {
        "project_name": project.name,
        "environment_name": run.environment_name,
        "started_at": run.started_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else "",
        "executor": user.display_name,
        "total": total,
        "passed": passed,
        "failed": sum(1 for item in results if item.status == "failed"),
        "errors": sum(1 for item in results if item.status == "error"),
        "skipped": sum(1 for item in results if item.status == "skipped"),
        "pass_rate": round(passed / total, 4) if total else 0,
        "endpoint_total": int(endpoint_total),
        "endpoint_hit": len(paths),
        "failures": failures,
        "open_defects": int(open_defects),
        "analyses": analyses,
    }


def _html(snapshot: dict) -> str:
    def cell(value: object) -> str:
        return html.escape(str(value))

    failure_rows = "".join(
        "<tr><td>{code}</td><td>{title}</td><td><pre>{response}</pre></td><td><pre>{error}</pre></td></tr>".format(
            code=cell(item.get("code")),
            title=cell(item.get("title")),
            response=cell(item.get("response")),
            error=cell(item.get("error")),
        )
        for item in snapshot["failures"]
    )
    analysis_blocks = "".join(
        "<section><h3>{code}</h3><p>事实</p><ul>{facts}</ul><p>推测</p><ul>{guesses}</ul><p>待确认</p><ul>{confirm}</ul></section>".format(
            code=cell(item.get("code")),
            facts="".join(f"<li>{cell(line)}</li>" for line in item.get("facts") or []),
            guesses="".join(f"<li>{cell(line)}</li>" for line in item.get("inferences") or []),
            confirm="".join(f"<li>{cell(line)}</li>" for line in item.get("confirmations") or []),
        )
        for item in snapshot["analyses"]
    )
    rate = round(float(snapshot["pass_rate"]) * 100, 1)
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>{cell(snapshot["project_name"])} 测试报告</title></head>
<body>
<h1>{cell(snapshot["project_name"])} 测试报告</h1>
<p>环境：{cell(snapshot["environment_name"])}</p>
<p>执行人：{cell(snapshot["executor"])}</p>
<p>开始：{cell(snapshot["started_at"])}，结束：{cell(snapshot["finished_at"])}</p>
<p>总计 {cell(snapshot["total"])}，通过 {cell(snapshot["passed"])}，失败 {cell(snapshot["failed"])}，错误 {cell(snapshot["errors"])}，跳过 {cell(snapshot["skipped"])}，通过率 {rate}% 。</p>
<p>请求涉及 {cell(snapshot["endpoint_hit"])} 个路径，项目共有 {cell(snapshot["endpoint_total"])} 个接口。未关闭缺陷 {cell(snapshot["open_defects"])} 条。</p>
<h2>失败详情</h2>
<table>{failure_rows}</table>
<h2>结果分析</h2>
{analysis_blocks or "<p>这次执行还没有保存分析。</p>"}
</body></html>"""


def _public_report(row: TestReport) -> ReportPublic:
    return ReportPublic(
        id=row.id,
        project_id=row.project_id,
        run_id=row.run_id,
        title=row.title,
        environment_name=row.environment_name,
        snapshot=loads(row.snapshot_json, {}),
        html=row.html,
        created_by=row.created_by,
        created_at=row.created_at,
    )


@router.post("/projects/{project_id}/runs/{run_id}/report", response_model=ReportPublic, status_code=201)
def create_report(
    project_id: int,
    run_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ReportPublic:
    project = owned_project(db, user, project_id)
    run = db.get(TestRun, run_id)
    if run is None or run.project_id != project_id:
        raise HTTPException(status_code=404, detail="执行任务不存在")
    if run.status == "running":
        raise HTTPException(status_code=400, detail="任务还在执行")
    snapshot = _snapshot(db, project, run, user)
    row = TestReport(
        project_id=project_id,
        run_id=run.id,
        title=f"{project.name} 执行 #{run.id}",
        environment_name=run.environment_name,
        snapshot_json=json.dumps(snapshot, ensure_ascii=False),
        html=_html(snapshot),
        created_by=user.display_name,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _public_report(row)


@router.get("/projects/{project_id}/reports", response_model=list[ReportSummary])
def list_reports(
    project_id: int,
    environment: str = "",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[ReportSummary]:
    owned_project(db, user, project_id)
    query = select(TestReport).where(TestReport.project_id == project_id)
    if environment.strip():
        query = query.where(TestReport.environment_name == environment.strip())
    rows = db.scalars(query.order_by(TestReport.id.desc()))
    return [
        ReportSummary(
            id=row.id,
            run_id=row.run_id,
            title=row.title,
            environment_name=row.environment_name,
            created_by=row.created_by,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.get("/projects/{project_id}/reports/compare", response_model=ComparePublic)
def compare_reports(
    project_id: int,
    left: int,
    right: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ComparePublic:
    owned_project(db, user, project_id)
    first = db.get(TestReport, left)
    second = db.get(TestReport, right)
    if first is None or second is None or first.project_id != project_id or second.project_id != project_id:
        raise HTTPException(status_code=404, detail="报告不存在")
    left_snapshot = loads(first.snapshot_json, {})
    right_snapshot = loads(second.snapshot_json, {})
    return ComparePublic(
        left_id=first.id,
        right_id=second.id,
        pass_rate_left=float(left_snapshot.get("pass_rate") or 0),
        pass_rate_right=float(right_snapshot.get("pass_rate") or 0),
        failed_left=int(left_snapshot.get("failed") or 0),
        failed_right=int(right_snapshot.get("failed") or 0),
        open_defects_left=int(left_snapshot.get("open_defects") or 0),
        open_defects_right=int(right_snapshot.get("open_defects") or 0),
    )


@router.get("/projects/{project_id}/reports/{report_id}", response_model=ReportPublic)
def get_report(
    project_id: int,
    report_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ReportPublic:
    owned_project(db, user, project_id)
    row = db.get(TestReport, report_id)
    if row is None or row.project_id != project_id:
        raise HTTPException(status_code=404, detail="报告不存在")
    return _public_report(row)


def remove_project_quality(db: Session, project_id: int) -> None:
    db.execute(delete(FailureAnalysis).where(FailureAnalysis.project_id == project_id))
    db.execute(delete(Defect).where(Defect.project_id == project_id))
    db.execute(delete(TestReport).where(TestReport.project_id == project_id))


def open_defect_count(db: Session, user: User) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Defect)
            .join(TestProject, Defect.project_id == TestProject.id)
            .where(TestProject.owner_id == user.id, Defect.status.in_(OPEN_STATUSES))
        )
        or 0
    )
