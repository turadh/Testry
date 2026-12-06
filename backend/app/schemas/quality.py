"""Failure notes, defects, and reports."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class AnalysisPublic(BaseModel):
    id: int
    result_id: int
    facts: list[str]
    inferences: list[str]
    confirmations: list[str]
    source: str
    created_at: datetime


class AnalysisWrite(BaseModel):
    mode: str = "record"

    @field_validator("mode")
    @classmethod
    def mode_known(cls, value: str) -> str:
        if value not in {"record", "ai"}:
            raise ValueError("分析方式不正确")
        return value


class DefectDraft(BaseModel):
    title: str
    description: str
    steps: str
    endpoint_path: str
    case_code: str
    request_text: str
    actual_result: str
    expected_result: str
    error_log: str
    similar: list[dict[str, str]]


class DefectWrite(BaseModel):
    result_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    steps: str = ""
    severity: str = "medium"
    priority: str = "p2"
    assignee: str = ""

    @field_validator("severity")
    @classmethod
    def severity_known(cls, value: str) -> str:
        if value not in {"low", "medium", "high", "critical"}:
            raise ValueError("严重程度不正确")
        return value

    @field_validator("priority")
    @classmethod
    def priority_known(cls, value: str) -> str:
        if value not in {"p1", "p2", "p3", "p4"}:
            raise ValueError("优先级不正确")
        return value

    @field_validator("assignee")
    @classmethod
    def assignee_short(cls, value: str) -> str:
        text = value.strip()
        if len(text) > 100:
            raise ValueError("负责人名称过长")
        return text


class DefectUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    steps: str = ""
    severity: str = "medium"
    priority: str = "p2"
    assignee: str = ""
    status: str = "pending_confirm"

    @field_validator("severity")
    @classmethod
    def severity_known(cls, value: str) -> str:
        if value not in {"low", "medium", "high", "critical"}:
            raise ValueError("严重程度不正确")
        return value

    @field_validator("priority")
    @classmethod
    def priority_known(cls, value: str) -> str:
        if value not in {"p1", "p2", "p3", "p4"}:
            raise ValueError("优先级不正确")
        return value

    @field_validator("status")
    @classmethod
    def status_known(cls, value: str) -> str:
        if value not in {"pending_confirm", "to_fix", "fixing", "retest", "closed", "not_defect"}:
            raise ValueError("缺陷状态不正确")
        return value


class DefectPublic(BaseModel):
    id: int
    project_id: int
    code: str
    title: str
    endpoint_path: str
    case_code: str
    result_id: int | None
    description: str
    steps: str
    request_text: str
    actual_result: str
    expected_result: str
    error_log: str
    severity: str
    priority: str
    creator_name: str
    assignee: str
    status: str
    created_at: datetime
    updated_at: datetime


class ReportPublic(BaseModel):
    id: int
    project_id: int
    run_id: int
    title: str
    environment_name: str
    snapshot: dict
    html: str
    created_by: str
    created_at: datetime


class ReportSummary(BaseModel):
    id: int
    run_id: int
    title: str
    environment_name: str
    created_by: str
    created_at: datetime


class ComparePublic(BaseModel):
    left_id: int
    right_id: int
    pass_rate_left: float
    pass_rate_right: float
    failed_left: int
    failed_right: int
    open_defects_left: int
    open_defects_right: int
