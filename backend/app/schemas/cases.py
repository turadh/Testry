"""Model settings and reviewable test cases."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class AiConfigWrite(BaseModel):
    base_url: str = Field(min_length=1, max_length=500)
    api_key: str = ""
    model_name: str = Field(min_length=1, max_length=200)
    timeout_seconds: int = Field(default=30, ge=1, le=120)
    max_tokens: int = Field(default=1200, ge=1, le=4000)
    temperature: float = Field(default=0.2, ge=0, le=2)

    @field_validator("base_url")
    @classmethod
    def url_ok(cls, value: str) -> str:
        text = value.strip().rstrip("/")
        if not text.startswith("http://") and not text.startswith("https://"):
            raise ValueError("模型地址必须是 http 或 https")
        return text


class AiConfigPublic(BaseModel):
    base_url: str
    model_name: str
    timeout_seconds: int
    max_tokens: int
    temperature: float
    has_key: bool


class GenerateWrite(BaseModel):
    mode: str = "contract"

    @field_validator("mode")
    @classmethod
    def mode_known(cls, value: str) -> str:
        if value not in {"contract", "ai"}:
            raise ValueError("生成方式不正确")
        return value


class CasePublic(BaseModel):
    id: int
    project_id: int
    endpoint_id: int
    code: str
    title: str
    test_type: str
    method: str
    path: str
    request: dict
    expected_status: int
    steps: str
    assertion: str
    priority: str
    created_by: str
    basis: str
    status: str
    updated_at: datetime


class CaseUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    steps: str = Field(default="", max_length=4000)
    assertion: str = Field(default="", max_length=1000)
    expected_status: int = Field(ge=100, le=599)
    priority: str = "p2"

    @field_validator("priority")
    @classmethod
    def priority_known(cls, value: str) -> str:
        if value not in {"p1", "p2", "p3"}:
            raise ValueError("优先级不正确")
        return value


class ReviewWrite(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def status_known(cls, value: str) -> str:
        if value not in {"approved", "rejected", "pending_review"}:
            raise ValueError("审核状态不正确")
        return value


class PointPublic(BaseModel):
    id: int
    source: str
    category: str
    title: str
    detail: str
    confirmed: bool
