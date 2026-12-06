"""Script review and Pytest run records."""

from datetime import datetime

from pydantic import BaseModel, Field


class ScriptPublic(BaseModel):
    id: int
    project_id: int
    name: str
    source: str
    status: str
    version: int
    case_ids: list[int]
    updated_at: datetime


class ScriptSummary(BaseModel):
    id: int
    name: str
    status: str
    version: int
    updated_at: datetime


class ScriptUpdate(BaseModel):
    source: str = Field(min_length=1, max_length=100_000)


class VersionPublic(BaseModel):
    version: int
    created_at: datetime


class RunCreate(BaseModel):
    environment_id: int
    script_id: int


class ResultPublic(BaseModel):
    id: int
    case_code: str
    title: str
    status: str
    request_text: str
    response_text: str
    error_text: str
    duration_ms: int
    actual_status: int | None = None
    expected_status: int | None = None


class RunPublic(BaseModel):
    id: int
    project_id: int
    environment_id: int
    environment_name: str
    script_id: int
    script_name: str
    status: str
    log: str
    passed_count: int
    failed_count: int
    error_count: int
    skipped_count: int
    started_at: datetime
    finished_at: datetime | None
    results: list[ResultPublic] = []
