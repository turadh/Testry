"""Create a local demo account and a SmartKB project. It does not invent test results."""

from sqlalchemy import select

from app.db import SessionLocal
from app.models.project import TestEnvironment, TestProject
from app.models.user import User
from app.security import hash_password

EMAIL = "demo@example.com"
PASSWORD = "demo-pass1"
NAME = "演示员"


def main() -> None:
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == EMAIL))
        if user is None:
            user = User(email=EMAIL, display_name=NAME, password_hash=hash_password(PASSWORD))
            db.add(user)
            db.flush()
        project = db.scalar(
            select(TestProject).where(TestProject.owner_id == user.id, TestProject.slug == "smartkb")
        )
        if project is None:
            project = TestProject(
                name="SmartKB",
                slug="smartkb",
                description="知答，本地被测系统",
                system_type="web_api",
                base_url="http://127.0.0.1:8000",
                status="active",
                owner_id=user.id,
            )
            db.add(project)
            db.flush()
        environment = db.scalar(
            select(TestEnvironment).where(
                TestEnvironment.project_id == project.id,
                TestEnvironment.name == "本地环境",
            )
        )
        if environment is None:
            db.add(
                TestEnvironment(
                    project_id=project.id,
                    name="本地环境",
                    base_url="http://127.0.0.1:8000",
                    timeout_seconds=10,
                    default_headers="{}",
                    is_default=True,
                )
            )
        db.commit()
    finally:
        db.close()
    print("演示账号 demo@example.com 已准备好。项目指向 http://127.0.0.1:8000 ，还没有编造执行结果。")


if __name__ == "__main__":
    main()
