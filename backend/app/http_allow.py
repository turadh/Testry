"""Allow requests only to a base URL that belongs to the project."""

from __future__ import annotations

from urllib.parse import urlparse

import httpx


class AddressError(ValueError):
    """The URL is outside the project's configured base URLs."""


def host_port(url: str) -> tuple[str, int]:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise AddressError("地址必须是 http 或 https URL")
    if parsed.username or parsed.password:
        raise AddressError("地址不能包含账号密码")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    return parsed.hostname.lower(), port


def assert_same_origin(target: str, allowed: list[str]) -> None:
    try:
        target_key = host_port(target)
    except AddressError as exc:
        raise AddressError(str(exc)) from exc
    allowed_keys = []
    for item in allowed:
        try:
            allowed_keys.append(host_port(item))
        except AddressError:
            continue
    if target_key not in allowed_keys:
        raise AddressError("只能访问这个项目已经配置的地址")


def download_json(url: str, timeout: float = 10) -> dict:
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        response = client.get(url)
    if response.status_code >= 400:
        raise AddressError(f"文档地址返回 {response.status_code}")
    if len(response.content) > 2_000_000:
        raise AddressError("文档超过 2MB")
    try:
        document = response.json()
    except ValueError as exc:
        raise AddressError("文档不是 JSON") from exc
    if not isinstance(document, dict):
        raise AddressError("文档必须是 JSON 对象")
    return document


def send_request(
    url: str,
    method: str,
    headers: dict[str, str],
    query: dict[str, str],
    body: object | None,
    timeout: float,
) -> tuple[int | None, dict[str, str], str, str | None, int]:
    """Return status, headers, body text, error, and elapsed milliseconds."""
    blocked = {"host", "content-length", "transfer-encoding"}
    safe_headers = {key: value for key, value in headers.items() if key.lower() not in blocked}
    started = httpx.Timeout(timeout)
    try:
        with httpx.Client(timeout=started, follow_redirects=False) as client:
            response = client.request(
                method,
                url,
                headers=safe_headers,
                params=query,
                json=body,
            )
    except httpx.HTTPError as exc:
        return None, {}, "", str(exc), 0
    text = response.text[:100_000]
    response_headers = {key: value[:300] for key, value in list(response.headers.items())[:40]}
    return response.status_code, response_headers, text, None, int(response.elapsed.total_seconds() * 1000)
