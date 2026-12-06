"""Generate, edit, and review test cases for one endpoint."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.case_plan import keep_documented_cases, plan_from_endpoint
from app.db import get_db
from app.deps import current_user, owned_project
from app.llm import ModelError, chat_completion, parse_case_json
from app.models.api import ApiEndpoint
from app.models.cases import AiConfig, TestCaseRecord, TestPoint
from app.models.user import User
from app.openapi_parse import loads
from app.routers.apis import _owned_endpoint
from app.schemas.cases import (
    AiConfigPublic,
    AiConfigWrite,
    CasePublic,
    CaseUpdate,
    GenerateWrite,
    PointPublic,
    ReviewWrite,
)
from app.security import decrypt_secret, encrypt_secret

router = APIRouter()


def _endpoint_dict(endpoint: ApiEndpoint) -> dict:
    body = loads(endpoint.request_body, {})
    responses = loads(endpoint.responses, [])
    return {
        "name": endpoint.name,
        "method": endpoint.method,
        "path": endpoint.path,
        "request_body": body if isinstance(body, dict) else {},
        "responses": responses if isinstance(responses, list) else [],
    }


def _public_case(case: TestCaseRecord) -> CasePublic:
    request = loads(case.request_json, {})
    return CasePublic(
        id=case.id,
        project_id=case.project_id,
        endpoint_id=case.endpoint_id,
        code=case.code,
        title=case.title,
        test_type=case.test_type,
        method=case.method,
        path=case.path,
        request=request if isinstance(request, dict) else {},
        expected_status=case.expected_status,
        steps=case.steps,
        assertion=case.assertion,
        priority=case.priority,
        created_by=case.created_by,
        basis=case.basis,
        status=case.status,
        updated_at=case.updated_at,
    )


def _config_for(db: Session, user: User) -> AiConfig | None:
    return db.scalar(select(AiConfig).where(AiConfig.owner_id == user.id))


def _public_config(config: AiConfig) -> AiConfigPublic:
    return AiConfigPublic(
        base_url=config.base_url,
        model_name=config.model_name,
        timeout_seconds=config.timeout_seconds,
        max_tokens=config.max_tokens,
        temperature=config.temperature,
        has_key=bool(config.api_key_stored),
    )


@router.get("/ai-config", response_model=AiConfigPublic | None)
def get_ai_config(user: User = Depends(current_user), db: Session = Depends(get_db)) -> AiConfigPublic | None:
    config = _config_for(db, user)
    return _public_config(config) if config else None


@router.put("/ai-config", response_model=AiConfigPublic)
def save_ai_config(
    body: AiConfigWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> AiConfigPublic:
    config = _config_for(db, user)
    if config is None:
        if not body.api_key.strip():
            raise HTTPException(status_code=400, detail="请填写模型密钥")
        config = AiConfig(owner_id=user.id, api_key_stored=encrypt_secret(body.api_key.strip()))
        db.add(config)
    elif body.api_key.strip():
        config.api_key_stored = encrypt_secret(body.api_key.strip())
    config.base_url = body.base_url
    config.model_name = body.model_name.strip()
    config.timeout_seconds = body.timeout_seconds
    config.max_tokens = body.max_tokens
    config.temperature = body.temperature
    db.commit()
    db.refresh(config)
    return _public_config(config)


@router.post("/ai-config/check")
def check_ai_config(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    config = _config_for(db, user)
    if config is None or not config.api_key_stored:
        raise HTTPException(status_code=400, detail="还没有配置模型")
    try:
        chat_completion(
            config.base_url,
            decrypt_secret(config.api_key_stored),
            config.model_name,
            config.timeout_seconds,
            0,
            8,
            [{"role": "user", "content": "只回复 ok"}],
        )
    except ModelError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"status": "ok"}


@router.post("/projects/{project_id}/endpoints/{endpoint_id}/generate", response_model=list[CasePublic])
def generate_cases(
    project_id: int,
    endpoint_id: int,
    body: GenerateWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[CasePublic]:
    endpoint = _owned_endpoint(db, user, project_id, endpoint_id)
    document = _endpoint_dict(endpoint)
    contract_cases, points = plan_from_endpoint(document)
    created_by = "contract"
    chosen = contract_cases
    if body.mode == "ai":
        config = _config_for(db, user)
        if config is None or not config.api_key_stored:
            raise HTTPException(status_code=400, detail="还没有配置模型")
        prompt = json.dumps(
            {
                "method": document["method"],
                "path": document["path"],
                "request_body": document["request_body"],
                "responses": document["responses"],
            },
            ensure_ascii=False,
        )
        try:
            content = chat_completion(
                config.base_url,
                decrypt_secret(config.api_key_stored),
                config.model_name,
                config.timeout_seconds,
                config.temperature,
                config.max_tokens,
                [
                    {
                        "role": "system",
                        "content": "只根据给出的接口文档生成测试用例。expected_status 必须是文档里出现过的状态码。request 只能使用文档里的字段。返回 JSON 对象 {\"cases\":[...]}。不要发明文档没有的业务规则。",
                    },
                    {"role": "user", "content": prompt},
                ],
            )
            chosen = keep_documented_cases(parse_case_json(content), document)
        except ModelError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        if not chosen:
            raise HTTPException(status_code=400, detail="模型返回的用例和接口文档不一致，没有保存")
        created_by = "ai"
    _replace_pending(db, endpoint_id, created_by)
    _replace_points(db, project_id, endpoint_id, points)
    saved = _insert_cases(db, endpoint, chosen, created_by)
    db.commit()
    for case in saved:
        db.refresh(case)
    return [_public_case(case) for case in saved]


@router.get("/projects/{project_id}/cases", response_model=list[CasePublic])
def list_cases(
    project_id: int,
    endpoint_id: int | None = None,
    status: str = "",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[CasePublic]:
    owned_project(db, user, project_id)
    statement = select(TestCaseRecord).where(TestCaseRecord.project_id == project_id)
    if endpoint_id is not None:
        statement = statement.where(TestCaseRecord.endpoint_id == endpoint_id)
    if status.strip():
        statement = statement.where(TestCaseRecord.status == status.strip())
    rows = db.scalars(statement.order_by(TestCaseRecord.id.desc()))
    return [_public_case(row) for row in rows]


@router.patch("/projects/{project_id}/cases/{case_id}", response_model=CasePublic)
def update_case(
    project_id: int,
    case_id: int,
    body: CaseUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> CasePublic:
    case = _owned_case(db, user, project_id, case_id)
    case.title = body.title.strip()
    case.steps = body.steps.strip()
    case.assertion = body.assertion.strip()
    case.expected_status = body.expected_status
    case.priority = body.priority
    case.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(case)
    return _public_case(case)


@router.post("/projects/{project_id}/cases/{case_id}/review", response_model=CasePublic)
def review_case(
    project_id: int,
    case_id: int,
    body: ReviewWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> CasePublic:
    case = _owned_case(db, user, project_id, case_id)
    case.status = body.status
    case.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(case)
    return _public_case(case)


@router.get("/projects/{project_id}/endpoints/{endpoint_id}/test-points", response_model=list[PointPublic])
def list_points(
    project_id: int,
    endpoint_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[PointPublic]:
    _owned_endpoint(db, user, project_id, endpoint_id)
    rows = db.scalars(
        select(TestPoint).where(TestPoint.endpoint_id == endpoint_id).order_by(TestPoint.id)
    )
    return [
        PointPublic(
            id=row.id,
            source=row.source,
            category=row.category,
            title=row.title,
            detail=row.detail,
            confirmed=row.confirmed,
        )
        for row in rows
    ]


def _replace_pending(db: Session, endpoint_id: int, created_by: str) -> None:
    db.execute(
        delete(TestCaseRecord).where(
            TestCaseRecord.endpoint_id == endpoint_id,
            TestCaseRecord.created_by == created_by,
            TestCaseRecord.status == "pending_review",
        )
    )


def _replace_points(db: Session, project_id: int, endpoint_id: int, points: list[dict]) -> None:
    db.execute(delete(TestPoint).where(TestPoint.endpoint_id == endpoint_id))
    for item in points:
        db.add(
            TestPoint(
                project_id=project_id,
                endpoint_id=endpoint_id,
                source=item["source"],
                category=item["category"],
                title=item["title"][:200],
                detail=item["detail"],
                confirmed=item["source"] == "fact",
            )
        )


def _insert_cases(db: Session, endpoint: ApiEndpoint, chosen: list[dict], created_by: str) -> list[TestCaseRecord]:
    existing = db.scalar(
        select(func.count()).select_from(TestCaseRecord).where(TestCaseRecord.project_id == endpoint.project_id)
    ) or 0
    saved: list[TestCaseRecord] = []
    for offset, item in enumerate(chosen, start=1):
        case = TestCaseRecord(
            project_id=endpoint.project_id,
            endpoint_id=endpoint.id,
            code=f"TC-{existing + offset}",
            title=item["title"][:200],
            test_type=item["test_type"],
            method=endpoint.method,
            path=endpoint.path,
            request_json=json.dumps(item["request"], ensure_ascii=False),
            expected_status=item["expected_status"],
            steps=item["steps"],
            assertion=item["assertion"],
            priority=item["priority"],
            created_by=created_by,
            basis=item["basis"],
            status="pending_review",
        )
        db.add(case)
        saved.append(case)
    return saved


def _owned_case(db: Session, user: User, project_id: int, case_id: int) -> TestCaseRecord:
    owned_project(db, user, project_id)
    case = db.get(TestCaseRecord, case_id)
    if case is None or case.project_id != project_id:
        raise HTTPException(status_code=404, detail="测试用例不存在")
    return case


def remove_project_cases(db: Session, project_id: int) -> None:
    db.execute(delete(TestCaseRecord).where(TestCaseRecord.project_id == project_id))
    db.execute(delete(TestPoint).where(TestPoint.project_id == project_id))
