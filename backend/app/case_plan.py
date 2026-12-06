"""Build reviewable cases from fields and status codes that the API document states."""

from __future__ import annotations


def plan_from_endpoint(endpoint: dict) -> tuple[list[dict], list[dict]]:
    responses = endpoint.get("responses") or []
    statuses = {str(item.get("status")) for item in responses}
    success = next((code for code in ("200", "201", "204") if code in statuses), None)
    invalid = "422" if "422" in statuses else ("400" if "400" in statuses else None)
    body = endpoint.get("request_body") or {}
    properties = [item for item in body.get("properties") or [] if isinstance(item, dict)]
    points: list[dict] = []
    cases: list[dict] = []

    for item in responses:
        points.append(
            {
                "source": "fact",
                "category": "status",
                "title": f"文档写明状态码 {item.get('status')}",
                "detail": str(item.get("description") or ""),
            }
        )
    for prop in properties:
        if prop.get("required"):
            points.append(
                {
                    "source": "fact",
                    "category": "required",
                    "title": f"必填字段 {prop.get('name')}",
                    "detail": _limit_text(prop),
                }
            )

    if success:
        cases.append(
            {
                "title": f"{endpoint.get('name') or endpoint.get('path')}：文档中的成功请求",
                "test_type": "normal",
                "expected_status": int(success),
                "request": _filled(properties, skip=set()),
                "basis": "fact",
                "priority": "p1",
                "steps": "填写文档要求的字段。路径中的花括号换成真实存在的数据。",
                "assertion": f"响应状态码为 {success}。",
            }
        )
    if invalid:
        for prop in properties:
            if prop.get("required"):
                cases.append(
                    {
                        "title": f"缺少必填字段 {prop.get('name')}",
                        "test_type": "required",
                        "expected_status": int(invalid),
                        "request": _filled(properties, skip={str(prop.get("name"))}),
                        "basis": "fact",
                        "priority": "p1",
                        "steps": f"不传 {prop.get('name')}，其他必填字段按文档填写。",
                        "assertion": f"响应状态码为 {invalid}。",
                    }
                )
            minimum = prop.get("min_length")
            if prop.get("type") == "string" and isinstance(minimum, int) and minimum > 0:
                cases.append(
                    {
                        "title": f"{prop.get('name')} 短于文档要求的 {minimum}",
                        "test_type": "boundary",
                        "expected_status": int(invalid),
                        "request": {**_filled(properties, skip=set()), str(prop.get("name")): ""},
                        "basis": "fact",
                        "priority": "p2",
                        "steps": f"把 {prop.get('name')} 设为空字符串。",
                        "assertion": f"响应状态码为 {invalid}。",
                    }
                )
            maximum = prop.get("max_length")
            if prop.get("type") == "string" and isinstance(maximum, int):
                cases.append(
                    {
                        "title": f"{prop.get('name')} 超过文档要求的 {maximum}",
                        "test_type": "boundary",
                        "expected_status": int(invalid),
                        "request": {
                            **_filled(properties, skip=set()),
                            str(prop.get("name")): "测" * (maximum + 1),
                        },
                        "basis": "fact",
                        "priority": "p2",
                        "steps": f"把 {prop.get('name')} 设为 {maximum + 1} 个字符。",
                        "assertion": f"响应状态码为 {invalid}。",
                    }
                )

    if "401" not in statuses and "403" not in statuses:
        points.append(
            {
                "source": "inference",
                "category": "permission",
                "title": "文档没有写明未登录或无权限时的状态码",
                "detail": "不要把 401 或 403 写成确定结果。如果实现上需要登录，先确认实际状态码，再补用例。",
            }
        )
    return cases, points


def _filled(properties: list[dict], skip: set[str]) -> dict:
    payload: dict = {}
    for prop in properties:
        name = str(prop.get("name") or "")
        if not name or name in skip or not prop.get("required"):
            continue
        payload[name] = "示例" if prop.get("type") == "string" else 1
    return payload


def _limit_text(prop: dict) -> str:
    parts = [f"类型 {prop.get('type') or '未标注'}"]
    if prop.get("min_length") is not None:
        parts.append(f"最短 {prop.get('min_length')}")
    if prop.get("max_length") is not None:
        parts.append(f"最长 {prop.get('max_length')}")
    return "，".join(parts)


def keep_documented_cases(raw_cases: list[dict], endpoint: dict) -> list[dict]:
    """Drop model output that uses a status code or field the document does not contain."""
    statuses = {str(item.get("status")) for item in endpoint.get("responses") or []}
    known_fields = {
        str(prop.get("name"))
        for prop in (endpoint.get("request_body") or {}).get("properties") or []
        if isinstance(prop, dict) and prop.get("name")
    }
    kept: list[dict] = []
    for item in raw_cases:
        if not isinstance(item, dict):
            continue
        status = str(item.get("expected_status") or "")
        request = item.get("request") if isinstance(item.get("request"), dict) else {}
        if status not in statuses:
            continue
        if any(key not in known_fields for key in request):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        kept.append(
            {
                "title": title[:200],
                "test_type": str(item.get("test_type") or "normal")[:32],
                "expected_status": int(status),
                "request": request,
                "basis": "inference",
                "priority": "p2",
                "steps": str(item.get("steps") or "按模型给出的输入发送请求，再由人工确认。"),
                "assertion": f"响应状态码为 {status}。该预期来自模型，需人工确认。",
            }
        )
    return kept
