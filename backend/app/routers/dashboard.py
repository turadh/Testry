"""Counts that already exist. Later modules stay at zero until they are built."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user
from app.models.api import ApiEndpoint
from app.models.automation import TestRun
from app.models.cases import TestCaseRecord
from app.models.project import TestEnvironment, TestProject
from app.models.user import User
from app.routers.automation import approved_case_ids
from app.routers.quality import open_defect_count
from app.schemas.project import Summary

router = APIRouter()


@router.get("/summary", response_model=Summary)
def summary(user: User = Depends(current_user), db: Session = Depends(get_db)) -> Summary:
    project_count = db.scalar(
        select(func.count()).select_from(TestProject).where(TestProject.owner_id == user.id)
    )
    environment_count = db.scalar(
        select(func.count())
        .select_from(TestEnvironment)
        .join(TestProject, TestEnvironment.project_id == TestProject.id)
        .where(TestProject.owner_id == user.id)
    )
    endpoint_count = db.scalar(
        select(func.count())
        .select_from(ApiEndpoint)
        .join(TestProject, ApiEndpoint.project_id == TestProject.id)
        .where(TestProject.owner_id == user.id)
    )
    return Summary(
        project_count=project_count or 0,
        environment_count=environment_count or 0,
        endpoint_count=endpoint_count or 0,
        case_count=db.scalar(
            select(func.count())
            .select_from(TestCaseRecord)
            .join(TestProject, TestCaseRecord.project_id == TestProject.id)
            .where(TestProject.owner_id == user.id)
        )
        or 0,
        automated_case_count=len(approved_case_ids(db, user)),
        run_count=db.scalar(
            select(func.count())
            .select_from(TestRun)
            .join(TestProject, TestRun.project_id == TestProject.id)
            .where(TestProject.owner_id == user.id)
        )
        or 0,
        passed_count=db.scalar(
            select(func.coalesce(func.sum(TestRun.passed_count), 0))
            .select_from(TestRun)
            .join(TestProject, TestRun.project_id == TestProject.id)
            .where(TestProject.owner_id == user.id)
        )
        or 0,
        failed_count=db.scalar(
            select(func.coalesce(func.sum(TestRun.failed_count + TestRun.error_count), 0))
            .select_from(TestRun)
            .join(TestProject, TestRun.project_id == TestProject.id)
            .where(TestProject.owner_id == user.id)
        )
        or 0,
        open_defect_count=open_defect_count(db, user),
    )
