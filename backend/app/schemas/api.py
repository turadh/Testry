"""Bodies for imported APIs and one debug call."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class SpecPublic(BaseModel):
    id: int
    project_id: int
    name: str
    source_type: str
    source_url: str | None
    error_message: str
    endpoint_count: int
    created_at: datetime


class UrlImport(BaseModel):
    url: str = Field(min_length=1, max_length=500)
    name: str = Field(default="", max_length=200)


class ParameterPublic(BaseModel):
    id: int
    location: str
    name: str
    required: bool
    schema_type: str
    description: str

    model_config = {"from_attributes": True}


class EndpointPublic(BaseModel):
    id: int
    project_id: int
    spec_id: int | None
    name: str
    method: str
    path: str
    description: str
    tags: list[str]
    request_body: dict
    responses: list[dict]
    enabled: bool
    parameters: list[ParameterPublic]


class EndpointWrite(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    method: str
    path: str = Field(min_length=1, max_length=500)
    description: str = Field(default="", max_length=4000)

    @field_validator("method")
    @classmethod
    def method_known(cls, value: str) -> str:
        method = value.strip().upper()
        if method not in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}:
            raise ValueError("请求方法不正确")
        return method

    @field_validator("path")
    @classmethod
    def path_shape(cls, value: str) -> str:
        path = value.strip()
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("路径必须以 / 开头")
        return path


class EnabledWrite(BaseModel):
    enabled: bool


class DebugWrite(BaseModel):
    environment_id: int
    path_params: dict[str, str] = Field(default_factory=dict)
    query: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    body: dict | list | None = None


class DebugResult(BaseModel):
    url: str
    status_code: int | None
    elapsed_ms: int
    response_headers: dict[str, str]
    body: str
    error: str | None
