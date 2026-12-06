"""Render a Pytest file from cases a person has already approved."""

from __future__ import annotations

from app.script_safety import ScriptError, check_script

_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}


def render_script(cases: list[dict]) -> str:
    usable = []
    for case in cases:
        path = str(case.get("path") or "")
        method = str(case.get("method") or "").upper()
        if method not in _METHODS:
            continue
        if not path.startswith("/") or "{" in path or "}" in path:
            continue
        body = case.get("request") if isinstance(case.get("request"), dict) else {}
        usable.append(
            {
                "code": str(case.get("code") or ""),
                "title": str(case.get("title") or ""),
                "method": method,
                "path": path,
                "body": body,
                "expected_status": int(case.get("expected_status")),
            }
        )
    if not usable:
        raise ScriptError("没有可以生成脚本的已审核用例。带未填写路径参数的用例先不放进去。")
    if len(usable) > 100:
        raise ScriptError("一次最多生成 100 条用例")
    source = (
        '"""由已审核用例生成。请求地址由执行器注入，脚本里不要写绝对地址。"""\n'
        "import pytest\n\n"
        f"CASES = {usable!r}\n\n\n"
        '@pytest.mark.parametrize("case", CASES, ids=[item["code"] for item in CASES])\n'
        "def test_documented_request(client, case):\n"
        '    send_body = case["method"] not in {"GET", "HEAD"}\n'
        "    response = client.request(\n"
        '        case["method"],\n'
        '        case["path"],\n'
        '        json=case["body"] if send_body else None,\n'
        "    )\n"
        '    assert response.status_code == case["expected_status"]\n'
    )
    check_script(source)
    return source
