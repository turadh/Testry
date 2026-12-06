"""Turn an OpenAPI 3 or Swagger 2 document into endpoint records."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}


class OpenApiError(ValueError):
    """The document is JSON, but it is not a supported API description."""


@dataclass
class ParsedParameter:
    location: str
    name: str
    required: bool
    schema_type: str
    description: str


@dataclass
class ParsedEndpoint:
    name: str
    method: str
    path: str
    description: str
    tags: list[str] = field(default_factory=list)
    parameters: list[ParsedParameter] = field(default_factory=list)
    request_body: dict = field(default_factory=dict)
    responses: list[dict] = field(default_factory=list)


def parse_document(document: dict) -> list[ParsedEndpoint]:
    if not isinstance(document, dict):
        raise OpenApiError("文档必须是 JSON 对象")
    if "paths" not in document or not isinstance(document["paths"], dict):
        raise OpenApiError("文档里没有 paths")
    if "openapi" in document:
        return _collect(document, _openapi_parameters, _openapi_body, _response_type)
    if str(document.get("swagger", "")).startswith("2."):
        return _collect(document, _swagger_parameters, _swagger_body, _swagger_response_type)
    raise OpenApiError("只支持 OpenAPI 3 或 Swagger 2 的 JSON")


def dumps(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def loads(raw: str, fallback: object) -> object:
    try:
        return json.loads(raw or "")
    except json.JSONDecodeError:
        return fallback


def _collect(document, parameter_reader, body_reader, response_reader) -> list[ParsedEndpoint]:
    found: list[ParsedEndpoint] = []
    for path, item in document["paths"].items():
        if not isinstance(item, dict):
            continue
        shared = parameter_reader(item.get("parameters", []), document)
        for method, operation in item.items():
            if method.lower() not in _METHODS or not isinstance(operation, dict):
                continue
            parameters = _merge(shared, parameter_reader(operation.get("parameters", []), document))
            body = body_reader(operation, document)
            if body:
                parameters.append(
                    ParsedParameter("body", "body", bool(body.get("required")), body.get("type", ""), "")
                )
            description = str(operation.get("description") or "")
            name = str(operation.get("summary") or operation.get("operationId") or f"{method.upper()} {path}")
            tags = [str(tag) for tag in operation.get("tags", []) if isinstance(tag, str)]
            responses = []
            for status, response in (operation.get("responses") or {}).items():
                if not isinstance(response, dict):
                    continue
                responses.append(
                    {
                        "status": str(status),
                        "description": str(response.get("description") or ""),
                        "type": response_reader(response, document),
                    }
                )
            found.append(
                ParsedEndpoint(
                    name=name[:200],
                    method=method.upper(),
                    path=str(path)[:500],
                    description=description,
                    tags=tags,
                    parameters=parameters,
                    request_body=body,
                    responses=responses,
                )
            )
    return found


def _merge(shared: list[ParsedParameter], own: list[ParsedParameter]) -> list[ParsedParameter]:
    merged = {(item.location, item.name): item for item in shared}
    for item in own:
        merged[(item.location, item.name)] = item
    return list(merged.values())


def _string_limits(schema: dict) -> tuple[int | None, int | None]:
    candidates = [schema]
    candidates.extend(item for item in schema.get("anyOf") or [] if isinstance(item, dict))
    for item in candidates:
        if item.get("type") == "string":
            return _optional_int(item.get("minLength")), _optional_int(item.get("maxLength"))
    return None, None


def _optional_int(value: object) -> int | None:
    return value if isinstance(value, int) else None


def _schema_type(schema: object, document: dict) -> str:
    if not isinstance(schema, dict):
        return ""
    if "$ref" in schema:
        return str(schema["$ref"]).rsplit("/", 1)[-1][:100]
    kind = schema.get("type")
    if kind == "array":
        return "array"
    if isinstance(kind, str):
        return kind[:100]
    if "properties" in schema:
        return "object"
    return ""


def _resolve(schema: object, document: dict) -> dict:
    if not isinstance(schema, dict):
        return {}
    ref = schema.get("$ref")
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return schema
    current: object = document
    for part in ref[2:].split("/"):
        if not isinstance(current, dict) or part not in current:
            return schema
        current = current[part]
    return current if isinstance(current, dict) else schema


def _openapi_parameters(raw: object, document: dict) -> list[ParsedParameter]:
    if not isinstance(raw, list):
        return []
    parsed: list[ParsedParameter] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        location = str(item.get("in") or "")
        if location not in {"path", "query", "header"}:
            continue
        schema = _resolve(item.get("schema") or {}, document)
        parsed.append(
            ParsedParameter(
                location=location,
                name=str(item.get("name") or "")[:200],
                required=bool(item.get("required")),
                schema_type=_schema_type(schema, document),
                description=str(item.get("description") or ""),
            )
        )
    return [item for item in parsed if item.name]


def _openapi_body(operation: dict, document: dict) -> dict:
    body = operation.get("requestBody")
    if not isinstance(body, dict):
        return {}
    content = body.get("content")
    if not isinstance(content, dict) or not content:
        return {"required": bool(body.get("required"))}
    content_type = "application/json" if "application/json" in content else next(iter(content))
    schema = _resolve(content.get(content_type, {}).get("schema") or {}, document)
    properties = []
    required_names = set(schema.get("required") or [])
    for name, child in (schema.get("properties") or {}).items():
        if not isinstance(child, dict):
            continue
        resolved = _resolve(child, document)
        minimum, maximum = _string_limits(resolved)
        properties.append(
            {
                "name": str(name),
                "type": _schema_type(resolved, document),
                "required": name in required_names,
                "min_length": minimum,
                "max_length": maximum,
            }
        )
    return {
        "content_type": content_type,
        "required": bool(body.get("required")),
        "type": _schema_type(schema, document),
        "properties": properties[:50],
    }


def _response_type(response: dict, document: dict) -> str:
    content = response.get("content")
    if not isinstance(content, dict) or not content:
        return ""
    media = content.get("application/json") or next(iter(content.values()))
    if not isinstance(media, dict):
        return ""
    return _schema_type(_resolve(media.get("schema") or {}, document), document)


def _swagger_parameters(raw: object, document: dict) -> list[ParsedParameter]:
    if not isinstance(raw, list):
        return []
    parsed: list[ParsedParameter] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        location = str(item.get("in") or "")
        if location not in {"path", "query", "header"}:
            continue
        schema = _resolve(item.get("schema") or {"type": item.get("type")}, document)
        parsed.append(
            ParsedParameter(
                location=location,
                name=str(item.get("name") or "")[:200],
                required=bool(item.get("required")),
                schema_type=_schema_type(schema, document),
                description=str(item.get("description") or ""),
            )
        )
    return [item for item in parsed if item.name]


def _swagger_body(operation: dict, document: dict) -> dict:
    for item in operation.get("parameters") or []:
        if isinstance(item, dict) and item.get("in") == "body":
            schema = _resolve(item.get("schema") or {}, document)
            return {"content_type": "application/json", "required": bool(item.get("required")), "type": _schema_type(schema, document), "properties": []}
    return {}


def _swagger_response_type(response: dict, document: dict) -> str:
    return _schema_type(_resolve(response.get("schema") or {}, document), document)
