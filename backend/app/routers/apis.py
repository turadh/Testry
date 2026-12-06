"""Import, list, and debug the APIs of one project."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user, owned_environment, owned_project
from app.http_allow import AddressError, assert_same_origin, download_json, send_request
from app.models.api import ApiEndpoint, ApiParameter, ApiSpec
from app.models.project import TestEnvironment, TestProject
from app.models.user import User
from app.openapi_parse import OpenApiError, dumps, loads, parse_document
from app.schemas.api import (
    DebugResult,
    DebugWrite,
    EnabledWrite,
    EndpointPublic,
    EndpointWrite,
    ParameterPublic,
    SpecPublic,
    UrlImport,
)
from app.schemas.project import loads_headers

router = APIRouter()
_MAX_UPLOAD = 2_000_000


def _allowed_urls(project: TestProject) -> list[str]:
    urls = [project.base_url]
    urls.extend(environment.base_url for environment in project.environments)
    return urls


def _save_endpoints(db: Session, spec: ApiSpec, document: dict) -> int:
    for endpoint in list(spec.endpoints):
        db.delete(endpoint)
    db.flush()
    parsed = parse_document(document)
    for item in parsed:
        endpoint = ApiEndpoint(
            project_id=spec.project_id,
            spec_id=spec.id,
            name=item.name,
            method=item.method,
            path=item.path,
            description=item.description,
            tags=dumps(item.tags),
            request_body=dumps(item.request_body),
            responses=dumps(item.responses),
            enabled=True,
        )
        for parameter in item.parameters:
            endpoint.parameters.append(
                ApiParameter(
                    location=parameter.location,
                    name=parameter.name,
                    required=parameter.required,
                    schema_type=parameter.schema_type,
                    description=parameter.description,
                )
            )
        db.add(endpoint)
    spec.error_message = ""
    return len(parsed)


def _public_spec(spec: ApiSpec, count: int) -> SpecPublic:
    return SpecPublic(
        id=spec.id,
        project_id=spec.project_id,
        name=spec.name,
        source_type=spec.source_type,
        source_url=spec.source_url,
        error_message=spec.error_message,
        endpoint_count=count,
        created_at=spec.created_at,
    )


def _public_endpoint(endpoint: ApiEndpoint) -> EndpointPublic:
    tags = loads(endpoint.tags, [])
    body = loads(endpoint.request_body, {})
    responses = loads(endpoint.responses, [])
    return EndpointPublic(
        id=endpoint.id,
        project_id=endpoint.project_id,
        spec_id=endpoint.spec_id,
        name=endpoint.name,
        method=endpoint.method,
        path=endpoint.path,
        description=endpoint.description,
        tags=tags if isinstance(tags, list) else [],
        request_body=body if isinstance(body, dict) else {},
        responses=responses if isinstance(responses, list) else [],
        enabled=endpoint.enabled,
        parameters=[ParameterPublic.model_validate(item) for item in endpoint.parameters],
    )


@router.get("/{project_id}/specs", response_model=list[SpecPublic])
def list_specs(
    project_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[SpecPublic]:
    owned_project(db, user, project_id)
    specs = list(
        db.scalars(select(ApiSpec).where(ApiSpec.project_id == project_id).order_by(ApiSpec.id.desc()))
    )
    counts = dict(
        db.execute(
            select(ApiEndpoint.spec_id, func.count())
            .where(ApiEndpoint.project_id == project_id, ApiEndpoint.spec_id.is_not(None))
            .group_by(ApiEndpoint.spec_id)
        ).all()
    )
    return [_public_spec(spec, int(counts.get(spec.id, 0))) for spec in specs]


@router.post("/{project_id}/specs/upload", response_model=SpecPublic, status_code=201)
async def upload_spec(
    project_id: int,
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> SpecPublic:
    owned_project(db, user, project_id)
    raw = await file.read(_MAX_UPLOAD + 1)
    if len(raw) > _MAX_UPLOAD:
        raise HTTPException(status_code=400, detail="文档超过 2MB")
    try:
        document = json.loads(raw)
        if not isinstance(document, dict):
            raise OpenApiError("文档必须是 JSON 对象")
    except (UnicodeError, json.JSONDecodeError, OpenApiError) as exc:
        raise HTTPException(status_code=400, detail="文档不是有效的 JSON") from exc
    spec = ApiSpec(
        project_id=project_id,
        name=(file.filename or "openapi.json")[:200],
        source_type="upload",
        source_url=None,
    )
    db.add(spec)
    db.flush()
    try:
        count = _save_endpoints(db, spec, document)
    except OpenApiError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    db.refresh(spec)
    return _public_spec(spec, count)


@router.post("/{project_id}/specs/url", response_model=SpecPublic, status_code=201)
def import_url(
    project_id: int,
    body: UrlImport,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> SpecPublic:
    project = owned_project(db, user, project_id)
    try:
        assert_same_origin(body.url, _allowed_urls(project))
        document = download_json(body.url)
    except AddressError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    existing = db.scalar(
        select(ApiSpec).where(ApiSpec.project_id == project_id, ApiSpec.source_url == body.url)
    )
    spec = existing or ApiSpec(
        project_id=project_id,
        name=(body.name or body.url)[:200],
        source_type="url",
        source_url=body.url,
    )
    if existing is None:
        db.add(spec)
    elif body.name.strip():
        spec.name = body.name.strip()[:200]
    db.flush()
    try:
        count = _save_endpoints(db, spec, document)
    except OpenApiError as exc:
        spec.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    db.refresh(spec)
    return _public_spec(spec, count)


@router.post("/{project_id}/specs/{spec_id}/reimport", response_model=SpecPublic)
def reimport_spec(
    project_id: int,
    spec_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> SpecPublic:
    project = owned_project(db, user, project_id)
    spec = db.get(ApiSpec, spec_id)
    if spec is None or spec.project_id != project_id:
        raise HTTPException(status_code=404, detail="接口文档不存在")
    if spec.source_type != "url" or not spec.source_url:
        raise HTTPException(status_code=400, detail="上传的文档请重新选择文件导入")
    try:
        assert_same_origin(spec.source_url, _allowed_urls(project))
        document = download_json(spec.source_url)
        count = _save_endpoints(db, spec, document)
    except (AddressError, OpenApiError) as exc:
        spec.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    db.refresh(spec)
    return _public_spec(spec, count)


@router.get("/{project_id}/endpoints", response_model=list[EndpointPublic])
def list_endpoints(
    project_id: int,
    q: str = "",
    method: str = "",
    tag: str = "",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[EndpointPublic]:
    owned_project(db, user, project_id)
    statement = select(ApiEndpoint).where(ApiEndpoint.project_id == project_id)
    if method.strip():
        statement = statement.where(ApiEndpoint.method == method.strip().upper())
    if q.strip():
        like = f"%{q.strip().replace('%', '')}%"
        statement = statement.where(or_(ApiEndpoint.path.ilike(like), ApiEndpoint.name.ilike(like)))
    if tag.strip():
        statement = statement.where(ApiEndpoint.tags.contains(f'"{tag.strip()}"'))
    rows = list(db.scalars(statement.order_by(ApiEndpoint.path, ApiEndpoint.method)))
    return [_public_endpoint(row) for row in rows]


@router.post("/{project_id}/endpoints", response_model=EndpointPublic, status_code=201)
def create_endpoint(
    project_id: int,
    body: EndpointWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> EndpointPublic:
    owned_project(db, user, project_id)
    endpoint = ApiEndpoint(
        project_id=project_id,
        spec_id=None,
        name=body.name.strip(),
        method=body.method,
        path=body.path,
        description=body.description.strip(),
        tags="[]",
        request_body="{}",
        responses="[]",
        enabled=True,
    )
    db.add(endpoint)
    db.commit()
    db.refresh(endpoint)
    return _public_endpoint(endpoint)


@router.get("/{project_id}/endpoints/{endpoint_id}", response_model=EndpointPublic)
def get_endpoint(
    project_id: int,
    endpoint_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> EndpointPublic:
    return _public_endpoint(_owned_endpoint(db, user, project_id, endpoint_id))


@router.patch("/{project_id}/endpoints/{endpoint_id}", response_model=EndpointPublic)
def set_enabled(
    project_id: int,
    endpoint_id: int,
    body: EnabledWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> EndpointPublic:
    endpoint = _owned_endpoint(db, user, project_id, endpoint_id)
    endpoint.enabled = body.enabled
    db.commit()
    db.refresh(endpoint)
    return _public_endpoint(endpoint)


@router.post("/{project_id}/endpoints/{endpoint_id}/debug", response_model=DebugResult)
def debug_endpoint(
    project_id: int,
    endpoint_id: int,
    body: DebugWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> DebugResult:
    endpoint = _owned_endpoint(db, user, project_id, endpoint_id)
    if not endpoint.enabled:
        raise HTTPException(status_code=400, detail="接口已停用")
    environment = owned_environment(db, user, project_id, body.environment_id)
    path = endpoint.path
    for name, value in body.path_params.items():
        if not value or any(character in value for character in "/?#\\"):
            raise HTTPException(status_code=400, detail="路径参数包含不允许的字符")
        path = path.replace("{" + name + "}", value)
    if "{" in path or "}" in path:
        raise HTTPException(status_code=400, detail="还有路径参数没有填写")
    url = environment.base_url.rstrip("/") + path
    try:
        assert_same_origin(url, [environment.base_url])
    except AddressError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    headers = loads_headers(environment.default_headers)
    headers.update(body.headers)
    status, response_headers, text, error, elapsed = send_request(
        url,
        endpoint.method,
        headers,
        body.query,
        body.body,
        environment.timeout_seconds,
    )
    return DebugResult(
        url=url,
        status_code=status,
        elapsed_ms=elapsed,
        response_headers=response_headers,
        body=text,
        error=error,
    )


def _owned_endpoint(db: Session, user: User, project_id: int, endpoint_id: int) -> ApiEndpoint:
    owned_project(db, user, project_id)
    endpoint = db.get(ApiEndpoint, endpoint_id)
    if endpoint is None or endpoint.project_id != project_id:
        raise HTTPException(status_code=404, detail="接口不存在")
    return endpoint


def remove_project_apis(db: Session, project_id: int) -> None:
    endpoint_ids = list(
        db.scalars(select(ApiEndpoint.id).where(ApiEndpoint.project_id == project_id))
    )
    if endpoint_ids:
        db.execute(delete(ApiParameter).where(ApiParameter.endpoint_id.in_(endpoint_ids)))
        db.execute(delete(ApiEndpoint).where(ApiEndpoint.project_id == project_id))
    db.execute(delete(ApiSpec).where(ApiSpec.project_id == project_id))
