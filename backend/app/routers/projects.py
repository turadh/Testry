"""Create and maintain the system under test."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user, owned_project
from app.models.project import TestProject
from app.routers.apis import remove_project_apis
from app.routers.automation import remove_project_runs
from app.routers.quality import remove_project_quality
from app.routers.cases import remove_project_cases
from app.models.user import User
from app.schemas.project import ProjectPublic, ProjectWrite

router = APIRouter()


def _touch(project: TestProject) -> None:
    project.updated_at = datetime.now(UTC)


@router.get("", response_model=list[ProjectPublic])
def list_projects(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[TestProject]:
    return list(
        db.scalars(
            select(TestProject)
            .where(TestProject.owner_id == user.id)
            .order_by(TestProject.id.desc())
        )
    )


@router.post("", response_model=ProjectPublic, status_code=201)
def create_project(
    body: ProjectWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> TestProject:
    project = TestProject(
        name=body.name.strip(),
        slug=body.slug,
        description=body.description.strip(),
        system_type=body.system_type,
        base_url=body.base_url,
        status=body.status,
        owner_id=user.id,
    )
    db.add(project)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="项目标识已存在") from None
    db.refresh(project)
    return project


@router.get("/{project_id}", response_model=ProjectPublic)
def get_project(
    project_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> TestProject:
    return owned_project(db, user, project_id)


@router.patch("/{project_id}", response_model=ProjectPublic)
def update_project(
    project_id: int,
    body: ProjectWrite,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> TestProject:
    project = owned_project(db, user, project_id)
    project.name = body.name.strip()
    project.slug = body.slug
    project.description = body.description.strip()
    project.system_type = body.system_type
    project.base_url = body.base_url
    project.status = body.status
    _touch(project)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="项目标识已存在") from None
    db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=204)
def delete_project(
    project_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> None:
    project = owned_project(db, user, project_id)
    remove_project_quality(db, project_id)
    remove_project_runs(db, project_id)
    remove_project_cases(db, project_id)
    remove_project_apis(db, project_id)
    db.delete(project)
    db.commit()
