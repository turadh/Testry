"""Explain a failed result without turning one run into a confirmed defect."""

from __future__ import annotations

import json

BANNED = ("确认存在缺陷", "已确认是缺陷", "代码缺陷已确认", "一定是缺陷", "一定是bug", "一定是 bug")


def analyze_record(
    expected_status: int | None,
    actual_status: int | None,
    response_text: str,
    error_text: str,
    historical_count: int,
) -> dict[str, list[str]]:
    facts = ["这次执行被记为失败。"]
    inferences: list[str] = []
    confirmations = ["一次失败不能认定代码缺陷。需要人工区分产品行为、测试数据和环境问题。"]
    if expected_status is not None:
        facts.append(f"用例预期状态码是 {expected_status}。")
    if actual_status is not None:
        facts.append(f"记录到的实际状态码是 {actual_status}。")
    else:
        facts.append("这次记录没有单独保存实际状态码。")
    if response_text.strip():
        facts.append("响应正文：" + response_text.strip()[:500])
    if error_text.strip():
        facts.append("断言或错误信息：" + error_text.strip()[:500])
    if historical_count:
        facts.append(f"同一项目里有 {historical_count} 条未关闭缺陷使用了相同的请求路径。")

    body = response_text or ""
    if "未登录" in body or actual_status in {401, 403}:
        inferences.append(
            "响应提到未登录，或状态码是 401/403。推测请求没有通过身份校验。文档若没有写这个状态码，不能把它当成文档中的确定结果。"
        )
        confirmations.append("需要确认这个接口是否必须登录，以及未登录时的真实状态码。")
    if actual_status == 422:
        inferences.append("实际状态码是 422。推测服务按参数校验拒绝了请求。")
    if any(word in (error_text or "") for word in ("超时", "ConnectError", "连接失败", "Name or service not known")):
        inferences.append("错误信息像是网络或环境问题。推测目标服务没有按预期连通。")
        confirmations.append("需要确认环境地址和服务是否已经启动。")
    return {"facts": facts, "inferences": inferences, "confirmations": confirmations}


def merge_model_notes(record: dict[str, list[str]], content: str) -> dict[str, list[str]]:
    parsed = _parse_notes(content)
    inferences = list(record["inferences"])
    confirmations = list(record["confirmations"])
    for item in parsed["inferences"]:
        if not _banned(item):
            inferences.append("模型推测：" + item)
    for item in parsed["confirmations"]:
        if not _banned(item):
            confirmations.append("模型补充：" + item)
    return {
        "facts": list(record["facts"]),
        "inferences": inferences,
        "confirmations": confirmations,
    }


def _parse_notes(content: str) -> dict[str, list[str]]:
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        text = text.rsplit("```", 1)[0]
    try:
        loaded = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("模型返回的不是 JSON") from exc
    if not isinstance(loaded, dict):
        raise ValueError("模型返回的不是 JSON 对象")
    return {
        "inferences": _lines(loaded.get("inferences")),
        "confirmations": _lines(loaded.get("confirmations")),
    }


def _lines(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip()[:300] for item in value if str(item).strip()][:8]


def _banned(text: str) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in BANNED)
