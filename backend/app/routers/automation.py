"""Generate, review, and execute Pytest scripts."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user, owned_environment, owned_project
from app.models.automation import ScriptVersion, TestRun, TestRunResult, TestScript
from app.models.cases import TestCaseRecord
from app.models.project import EnvironmentVariable, TestProject
from app.models.user import User
from app.openapi_parse import loads
from app.runner import cancel, is_busy, launch
from app.schemas.automation import (
    ResultPublic,
    RunCreate,
    RunPublic,
    ScriptPublic,
    ScriptSummary,
    ScriptUpdate,
    VersionPublic,
)
from app.schemas.cases import ReviewWrite
from app.schemas.project import loads_headers
from app.script_gen import render_script
from app.script_safety import ScriptError, check_script
from app.security import decrypt_secret

router = APIRouter()


def _ids(raw: str) -> list[int]:
    loaded = loads(raw, [])
    if not isinstance(loaded, list):
        return []
    return [int(item) for item in loaded if isinstance(item, int)]


def _public_script(script: TestScript) -> ScriptPublic:
    return ScriptPublic(
        id=script.id,
        project_id=script.project_id,
        name=script.name,
        source=script.source,
        status=script.status,
        version=script.version,
        case_ids=_ids(script.case_ids),
        updated_at=script.updated_at,
    )


def _owned_script(db: Session, user: User, project_id: int, script_id: int) -> TestScript:
    owned_project(db, user, project_id)
    script = db.get(TestScript, script_id)
    if script is None or script.project_id != project_id:
        raise HTTPException(status_code=404, detail="脚本不存在")
    return script


def _runnable(case: TestCaseRecord) -> bool:
    path = case.path or ""
    return case.method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"} and path.startswith("/") and "{" not in path and "}" not in path


def _headers(db: Session, environment_id: int, default_headers: str) -> dict[str, str]:
    headers = loads_headers(default_headers)
    variables = list(
        db.scalars(select(EnvironmentVariable).where(EnvironmentVariable.environment_id == environment_id))
    )
    values = {
        item.key: decrypt_secret(item.stored_value) if item.is_secret else item.stored_value
        for item in variables
    }
    resolved = {}
    for key, value in headers.items():
        for name, stored in values.items():
            value = value.replace("{{" + name + "}}", stored)
        resolved[key] = value
    return resolved


@router.get("/projects/{project_id}/scripts", response_model=list[ScriptSummary])
def list_scripts(
    project_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[ScriptSummary]:
    owned_project(db, user, project_id)
    rows = db.scalars(
        select(TestScript).where(TestScript.project_id == project_id).order_by(TestScript.id.desc())
    )
    return [
        ScriptSummary(
            id=row.id,
            name=row.name,
            status=row.status,
            version=row.version,
            updated_at=row.updated_at,
        )
        for row in rows
    ]


@router.post("/projects/{project_id}/scripts/generate", response_model=ScriptPublic, status_code=201)
def generate_script(
    project_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ScriptPublic:
    owned_project(db, user, project_id)
    cases = [
        case
        for case in db.scalars(
            select(TestCaseRecord)
            .where(
                TestCaseRecord.project_id == project_id,
                TestCaseRecord.status == "approved",
            )
            .order_by(TestCaseRecord.id)
        )
        if _runnable(case)
    ]
    payload = [
        {
            "code": case.code,
            "title": case.title,
            "method": case.method,
            "path": case.path,
            "request": loads(case.request_json, {}),
            "expected_status": case.expected_status,
        }
        for case in cases
    ]
    try:
        source = render_script(payload)
    except (ScriptError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    count = db.scalar(select(func.count()).select_from(TestScript).where(TestScript.project_id == project_id))
    script = TestScript(
        project_id=project_id,
        name=f"已审核用例脚本 {int(count or 0) + 1}",
        source=source,
        status="pending_review",
        version=1,
        case_ids=json.dumps([case.id for case in cases]),
    )
    db.add(script)
    db.flush()
    db.add(ScriptVersion(script_id=script.id, version=1, source=source))
    db.commit()
    db.refresh(script)
    return _public_script(script)


@router.get("/projects/{project_id}/scripts/{script_id}", response_model=ScriptPublic)
def get_script(
    project_id: int,
    script_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ScriptPublic:
    return _public_script(_owned_script(db, user, project_id, script_id))


@router.put("/projects/{project_id}/scripts/{script_id}", response_model=ScriptPublic)
def save_script(
    project_id: int,
    script_id: int,
    body: ScriptUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ScriptPublic:
    script = _owned_script(db, user, project_id, script_id)
    if body.source == script.source:
        return _public_script(script)
    script.source = body.source
    script.version += 1
    script.status = "pending_review"
    script.updated_at = datetime.now(UTC)
    db.add(ScriptVersion(script_id=script.id, version=script.version, source=body.source))
    db.commit()
    db.refresh(script)
    return _public_script(script)


@router.post("/projects/{project_id}/scripts/{script_id}/review", response_model=ScriptPublic)
def review_script(
    project_id: int,
    script_id: int,
    body: ReviewWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ScriptPublic:
    script = _owned_script(db, user, project_id, script_id)
    if body.status == "approved":
        try:
            check_script(script.source)
        except ScriptError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    script.status = body.status
    script.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(script)
    return _public_script(script)


@router.get("/projects/{project_id}/scripts/{script_id}/versions", response_model=list[VersionPublic])
def list_versions(
    project_id: int,
    script_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[ScriptVersion]:
    script = _owned_script(db, user, project_id, script_id)
    return list(
        db.scalars(
            select(ScriptVersion)
            .where(ScriptVersion.script_id == script.id)
            .order_by(ScriptVersion.version.desc())
        )
    )


def _public_run(run: TestRun, results: list[TestRunResult] | None = None) -> RunPublic:
    return RunPublic(
        id=run.id,
        project_id=run.project_id,
        environment_id=run.environment_id,
        environment_name=run.environment_name,
        script_id=run.script_id,
        script_name=run.script_name,
        status=run.status,
        log=run.log,
        passed_count=run.passed_count,
        failed_count=run.failed_count,
        error_count=run.error_count,
        skipped_count=run.skipped_count,
        started_at=run.started_at,
        finished_at=run.finished_at,
        results=[
            ResultPublic(
                id=item.id,
                case_code=item.case_code,
                title=item.title,
                status=item.status,
                request_text=item.request_text,
                response_text=item.response_text,
                error_text=item.error_text,
                duration_ms=item.duration_ms,
                actual_status=item.actual_status,
                expected_status=item.expected_status,
            )
            for item in (results or [])
        ],
    )


@router.get("/projects/{project_id}/runs", response_model=list[RunPublic])
def list_runs(
    project_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[RunPublic]:
    owned_project(db, user, project_id)
    rows = db.scalars(
        select(TestRun).where(TestRun.project_id == project_id).order_by(TestRun.id.desc())
    )
    return [_public_run(row) for row in rows]


@router.post("/projects/{project_id}/runs", response_model=RunPublic, status_code=201)
def start_run(
    project_id: int,
    body: RunCreate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> RunPublic:
    project = owned_project(db, user, project_id)
    environment = owned_environment(db, user, project_id, body.environment_id)
    script = _owned_script(db, user, project_id, body.script_id)
    if script.status != "approved":
        raise HTTPException(status_code=400, detail="脚本还没有审核通过")
    try:
        check_script(script.source)
    except ScriptError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if is_busy():
        raise HTTPException(status_code=409, detail="已有任务在执行")
    run = TestRun(
        project_id=project_id,
        environment_id=environment.id,
        environment_name=environment.name,
        script_id=script.id,
        script_name=script.name,
        status="running",
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    allowed = [project.base_url, environment.base_url]
    try:
        launch(
            run.id,
            script.source,
            environment.base_url.rstrip("/"),
            _headers(db, environment.id, environment.default_headers),
            environment.timeout_seconds,
            allowed,
        )
    except RuntimeError as exc:
        run.status = "failed"
        run.log = str(exc)
        run.finished_at = datetime.now(UTC)
        db.commit()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _public_run(run)


@router.get("/projects/{project_id}/runs/{run_id}", response_model=RunPublic)
def get_run(
    project_id: int,
    run_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> RunPublic:
    owned_project(db, user, project_id)
    run = db.get(TestRun, run_id)
    if run is None or run.project_id != project_id:
        raise HTTPException(status_code=404, detail="执行任务不存在")
    db.refresh(run)
    results = list(
        db.scalars(select(TestRunResult).where(TestRunResult.run_id == run.id).order_by(TestRunResult.id))
    )
    return _public_run(run, results)


@router.post("/projects/{project_id}/runs/{run_id}/cancel", response_model=RunPublic)
def cancel_run(
    project_id: int,
    run_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> RunPublic:
    owned_project(db, user, project_id)
    run = db.get(TestRun, run_id)
    if run is None or run.project_id != project_id:
        raise HTTPException(status_code=404, detail="执行任务不存在")
    if run.status != "running":
        raise HTTPException(status_code=400, detail="这个任务不在执行中")
    cancel(run_id)
    run.status = "cancelled"
    run.finished_at = datetime.now(UTC)
    db.commit()
    db.refresh(run)
    return _public_run(run)


@router.post("/projects/{project_id}/runs/{run_id}/retry", response_model=RunPublic, status_code=201)
def retry_run(
    project_id: int,
    run_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> RunPublic:
    owned_project(db, user, project_id)
    previous = db.get(TestRun, run_id)
    if previous is None or previous.project_id != project_id:
        raise HTTPException(status_code=404, detail="执行任务不存在")
    if previous.status == "running":
        raise HTTPException(status_code=400, detail="这个任务还在执行")
    return start_run(
        project_id,
        RunCreate(environment_id=previous.environment_id, script_id=previous.script_id),
        user,
        db,
    )


def remove_project_runs(db: Session, project_id: int) -> None:
    script_ids = list(db.scalars(select(TestScript.id).where(TestScript.project_id == project_id)))
    if script_ids:
        db.execute(delete(ScriptVersion).where(ScriptVersion.script_id.in_(script_ids)))
        db.execute(delete(TestScript).where(TestScript.project_id == project_id))
    run_ids = list(db.scalars(select(TestRun.id).where(TestRun.project_id == project_id)))
    if run_ids:
        db.execute(delete(TestRunResult).where(TestRunResult.run_id.in_(run_ids)))
        db.execute(delete(TestRun).where(TestRun.project_id == project_id))


def approved_case_ids(db: Session, user: User) -> set[int]:
    raw_rows = db.scalars(
        select(TestScript.case_ids)
        .join(TestProject, TestScript.project_id == TestProject.id)
        .where(TestProject.owner_id == user.id, TestScript.status == "approved")
    )
    found: set[int] = set()
    for raw in raw_rows:
        found.update(_ids(raw))
    return found
