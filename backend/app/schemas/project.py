"""Project and environment bodies."""

import json
from datetime import datetime
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator


class ProjectWrite(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    slug: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=2000)
    system_type: str = "web_api"
    base_url: str
    status: str = "active"

    @field_validator("slug")
    @classmethod
    def slug_shape(cls, value: str) -> str:
        slug = value.strip().lower()
        allowed = set("abcdefghijklmnopqrstuvwxyz0123456789-")
        if not slug or slug[0] == "-" or any(character not in allowed for character in slug):
            raise ValueError("项目标识只能使用小写字母、数字和连字符")
        return slug

    @field_validator("system_type")
    @classmethod
    def system_type_known(cls, value: str) -> str:
        if value != "web_api":
            raise ValueError("当前只支持 Web API")
        return value

    @field_validator("status")
    @classmethod
    def status_known(cls, value: str) -> str:
        if value not in {"active", "archived"}:
            raise ValueError("项目状态不正确")
        return value

    @field_validator("base_url")
    @classmethod
    def base_url_ok(cls, value: str) -> str:
        return _http_url(value)


class ProjectPublic(BaseModel):
    id: int
    name: str
    slug: str
    description: str
    system_type: str
    base_url: str
    status: str
    owner_id: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class EnvironmentWrite(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    base_url: str
    timeout_seconds: int = Field(default=10, ge=1, le=120)
    default_headers: dict[str, str] = Field(default_factory=dict)
    is_default: bool = False

    @field_validator("base_url")
    @classmethod
    def base_url_ok(cls, value: str) -> str:
        return _http_url(value)

    @field_validator("default_headers")
    @classmethod
    def headers_plain(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > 30:
            raise ValueError("默认请求头过多")
        for key, item in value.items():
            if not key.strip() or len(key) > 100 or len(item) > 500:
                raise ValueError("请求头名称或值不合法")
        return value


class EnvironmentPublic(BaseModel):
    id: int
    project_id: int
    name: str
    base_url: str
    timeout_seconds: int
    default_headers: dict[str, str]
    is_default: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class VariableWrite(BaseModel):
    key: str = Field(min_length=1, max_length=100)
    value: str = Field(min_length=1, max_length=4000)
    is_secret: bool = False

    @field_validator("key")
    @classmethod
    def key_shape(cls, value: str) -> str:
        key = value.strip()
        allowed = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")
        if not key or any(character not in allowed for character in key):
            raise ValueError("变量名只能使用大写字母、数字和下划线")
        return key


class VariablePublic(BaseModel):
    id: int
    environment_id: int
    key: str
    is_secret: bool
    value: str | None


class Summary(BaseModel):
    project_count: int
    environment_count: int
    endpoint_count: int
    case_count: int
    automated_case_count: int
    run_count: int
    passed_count: int
    failed_count: int
    open_defect_count: int


def _http_url(value: str) -> str:
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("地址必须是 http 或 https URL")
    return value.strip()


def dumps_headers(headers: dict[str, str]) -> str:
    return json.dumps(headers, ensure_ascii=False)


def loads_headers(raw: str) -> dict[str, str]:
    try:
        loaded = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    if not isinstance(loaded, dict):
        return {}
    return {str(key): str(value) for key, value in loaded.items()}
