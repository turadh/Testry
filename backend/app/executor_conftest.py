"""Copied into the run directory. This file is not edited by the user."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

import httpx
import pytest

_CONFIG = json.loads(Path(__file__).with_name("runner_config.json").read_text(encoding="utf-8"))
_RESULTS = Path(__file__).with_name("runner_results.json")
_ITEMS: list[dict] = []


def _same_origin(path: str) -> None:
    if not path.startswith("/") or path.startswith("//") or "\\" in path or ".." in path:
        raise RuntimeError("只能请求当前环境地址下的相对路径")
    base = urlparse(_CONFIG["base_url"])
    target = urlparse(_CONFIG["base_url"].rstrip("/") + path)
    if target.scheme != base.scheme or target.hostname != base.hostname or target.port != base.port:
        raise RuntimeError("只能请求当前环境地址下的相对路径")


class RecordingClient:
    def __init__(self) -> None:
        blocked = {"host", "content-length", "transfer-encoding"}
        headers = {
            key: value
            for key, value in (_CONFIG.get("headers") or {}).items()
            if key.lower() not in blocked
        }
        self._client = httpx.Client(
            base_url=_CONFIG["base_url"],
            headers=headers,
            timeout=_CONFIG.get("timeout") or 10,
            follow_redirects=False,
        )
        self.last: dict | None = None

    def request(self, method: str, url: str, **kwargs):
        path = str(url)
        _same_origin(path)
        response = self._client.request(method, path, **kwargs)
        self.last = {
            "method": method,
            "path": path,
            "body": kwargs.get("json"),
            "status_code": response.status_code,
            "response": response.text[:20000],
            "elapsed_ms": int(response.elapsed.total_seconds() * 1000),
        }
        return response

    def close(self) -> None:
        self._client.close()


@pytest.fixture
def client():
    recording = RecordingClient()
    try:
        yield recording
    finally:
        recording.close()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when != "call":
        return
    case = {}
    if hasattr(item, "callspec"):
        raw = item.callspec.params.get("case")
        if isinstance(raw, dict):
            case = raw
    recording = item.funcargs.get("client") if "client" in getattr(item, "funcargs", {}) else None
    last = getattr(recording, "last", None) or {}
    if report.passed:
        status = "passed"
    elif report.skipped:
        status = "skipped"
    elif call.excinfo is not None and not isinstance(call.excinfo.value, AssertionError):
        status = "error"
    else:
        status = "failed"
    _ITEMS.append(
        {
            "code": str(case.get("code") or item.name)[:64],
            "title": str(case.get("title") or item.name)[:200],
            "status": status,
            "request": {
                "method": last.get("method"),
                "path": last.get("path"),
                "body": last.get("body"),
            },
            "response": last.get("response") or "",
            "status_code": last.get("status_code"),
            "expected_status": case.get("expected_status"),
            "error": "" if report.passed else str(report.longrepr)[:8000],
            "duration_ms": int(report.duration * 1000),
        }
    )


def pytest_sessionfinish(session, exitstatus):
    _RESULTS.write_text(json.dumps(_ITEMS, ensure_ascii=False), encoding="utf-8")
