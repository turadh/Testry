"""Import models so Alembic and create_all see every table."""

from app.models.api import ApiEndpoint, ApiParameter, ApiSpec
from app.models.automation import ScriptVersion, TestRun, TestRunResult, TestScript
from app.models.cases import AiConfig, TestCaseRecord, TestPoint
from app.models.project import EnvironmentVariable, TestEnvironment, TestProject
from app.models.quality import Defect, FailureAnalysis, TestReport
from app.models.user import User

__all__ = [
    "AiConfig",
    "ApiEndpoint",
    "ApiParameter",
    "ApiSpec",
    "Defect",
    "EnvironmentVariable",
    "FailureAnalysis",
    "ScriptVersion",
    "TestCaseRecord",
    "TestEnvironment",
    "TestPoint",
    "TestProject",
    "TestReport",
    "TestRun",
    "TestRunResult",
    "TestScript",
    "User",
]
