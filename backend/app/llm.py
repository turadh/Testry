"""One OpenAI-compatible chat call. The key stays on the server."""

from __future__ import annotations

import json

import httpx


class ModelError(RuntimeError):
    pass


def chat_completion(
    base_url: str,
    api_key: str,
    model: str,
    timeout: float,
    temperature: float,
    max_tokens: int,
    messages: list[dict[str, str]],
) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    try:
        response = httpx.post(
            url,
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "messages": messages,
            },
            timeout=timeout,
        )
    except httpx.HTTPError as exc:
        raise ModelError("模型服务连不上") from exc
    if response.status_code >= 400:
        raise ModelError(f"模型服务返回 {response.status_code}")
    try:
        content = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ModelError("模型没有返回可解析的内容") from exc
    if not isinstance(content, str) or not content.strip():
        raise ModelError("模型没有返回可解析的内容")
    return content


def parse_case_json(content: str) -> list[dict]:
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        text = text.rsplit("```", 1)[0]
    try:
        loaded = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ModelError("模型返回的不是 JSON") from exc
    if isinstance(loaded, dict):
        loaded = loaded.get("cases")
    if not isinstance(loaded, list):
        raise ModelError("模型返回的不是用例列表")
    return [item for item in loaded if isinstance(item, dict)]
