"""Shared request checks."""

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.project import TestEnvironment, TestProject
from app.models.user import User
from app.security import read_user_id

bearer = HTTPBearer(auto_error=False)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="未登录")
    user_id = read_user_id(credentials.credentials)
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise HTTPException(status_code=401, detail="登录已失效")
    return user


def owned_project(db: Session, user: User, project_id: int) -> TestProject:
    project = db.scalar(
        select(TestProject).where(
            TestProject.id == project_id,
            TestProject.owner_id == user.id,
        )
    )
    if project is None:
        raise HTTPException(status_code=404, detail="测试项目不存在")
    return project


def owned_environment(
    db: Session,
    user: User,
    project_id: int,
    environment_id: int,
) -> TestEnvironment:
    owned_project(db, user, project_id)
    environment = db.scalar(
        select(TestEnvironment).where(
            TestEnvironment.id == environment_id,
            TestEnvironment.project_id == project_id,
        )
    )
    if environment is None:
        raise HTTPException(status_code=404, detail="测试环境不存在")
    return environment
