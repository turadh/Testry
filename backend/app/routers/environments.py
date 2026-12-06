"""Environments and masked variables for one project."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user, owned_environment, owned_project
from app.models.project import EnvironmentVariable, TestEnvironment
from app.models.user import User
from app.schemas.project import (
    EnvironmentPublic,
    EnvironmentWrite,
    VariablePublic,
    VariableWrite,
    dumps_headers,
    loads_headers,
)
from app.security import encrypt_secret

router = APIRouter()


def _public_environment(environment: TestEnvironment) -> EnvironmentPublic:
    return EnvironmentPublic(
        id=environment.id,
        project_id=environment.project_id,
        name=environment.name,
        base_url=environment.base_url,
        timeout_seconds=environment.timeout_seconds,
        default_headers=loads_headers(environment.default_headers),
        is_default=environment.is_default,
        created_at=environment.created_at,
        updated_at=environment.updated_at,
    )


def _clear_other_defaults(db: Session, project_id: int, keep_id: int | None) -> None:
    rows = db.scalars(
        select(TestEnvironment).where(TestEnvironment.project_id == project_id)
    )
    for row in rows:
        if row.id != keep_id:
            row.is_default = False


@router.get("/{project_id}/environments", response_model=list[EnvironmentPublic])
def list_environments(
    project_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[EnvironmentPublic]:
    owned_project(db, user, project_id)
    rows = db.scalars(
        select(TestEnvironment)
        .where(TestEnvironment.project_id == project_id)
        .order_by(TestEnvironment.id)
    )
    return [_public_environment(row) for row in rows]


@router.post("/{project_id}/environments", response_model=EnvironmentPublic, status_code=201)
def create_environment(
    project_id: int,
    body: EnvironmentWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> EnvironmentPublic:
    owned_project(db, user, project_id)
    if body.is_default:
        _clear_other_defaults(db, project_id, None)
    environment = TestEnvironment(
        project_id=project_id,
        name=body.name.strip(),
        base_url=body.base_url,
        timeout_seconds=body.timeout_seconds,
        default_headers=dumps_headers(body.default_headers),
        is_default=body.is_default,
    )
    db.add(environment)
    db.commit()
    db.refresh(environment)
    return _public_environment(environment)


@router.patch(
    "/{project_id}/environments/{environment_id}",
    response_model=EnvironmentPublic,
)
def update_environment(
    project_id: int,
    environment_id: int,
    body: EnvironmentWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> EnvironmentPublic:
    environment = owned_environment(db, user, project_id, environment_id)
    if body.is_default:
        _clear_other_defaults(db, project_id, environment.id)
    environment.name = body.name.strip()
    environment.base_url = body.base_url
    environment.timeout_seconds = body.timeout_seconds
    environment.default_headers = dumps_headers(body.default_headers)
    environment.is_default = body.is_default
    environment.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(environment)
    return _public_environment(environment)


@router.delete("/{project_id}/environments/{environment_id}", status_code=204)
def delete_environment(
    project_id: int,
    environment_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> None:
    environment = owned_environment(db, user, project_id, environment_id)
    db.delete(environment)
    db.commit()


def _public_variable(variable: EnvironmentVariable) -> VariablePublic:
    return VariablePublic(
        id=variable.id,
        environment_id=variable.environment_id,
        key=variable.key,
        is_secret=variable.is_secret,
        value=None if variable.is_secret else variable.stored_value,
    )


@router.get(
    "/{project_id}/environments/{environment_id}/variables",
    response_model=list[VariablePublic],
)
def list_variables(
    project_id: int,
    environment_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[VariablePublic]:
    owned_environment(db, user, project_id, environment_id)
    rows = db.scalars(
        select(EnvironmentVariable)
        .where(EnvironmentVariable.environment_id == environment_id)
        .order_by(EnvironmentVariable.id)
    )
    return [_public_variable(row) for row in rows]


@router.post(
    "/{project_id}/environments/{environment_id}/variables",
    response_model=VariablePublic,
    status_code=201,
)
def create_variable(
    project_id: int,
    environment_id: int,
    body: VariableWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> VariablePublic:
    owned_environment(db, user, project_id, environment_id)
    stored = encrypt_secret(body.value) if body.is_secret else body.value
    variable = EnvironmentVariable(
        environment_id=environment_id,
        key=body.key,
        stored_value=stored,
        is_secret=body.is_secret,
    )
    db.add(variable)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="变量名已存在") from None
    db.refresh(variable)
    return _public_variable(variable)


@router.delete(
    "/{project_id}/environments/{environment_id}/variables/{variable_id}",
    status_code=204,
)
def delete_variable(
    project_id: int,
    environment_id: int,
    variable_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> None:
    owned_environment(db, user, project_id, environment_id)
    variable = db.get(EnvironmentVariable, variable_id)
    if variable is None or variable.environment_id != environment_id:
        raise HTTPException(status_code=404, detail="环境变量不存在")
    db.delete(variable)
    db.commit()
