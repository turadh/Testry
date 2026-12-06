"""Run an approved Pytest script against one environment."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from app.db import SessionLocal
from app.http_allow import AddressError, assert_same_origin
from app.models.automation import TestRun, TestRunResult

_guard = threading.Lock()
_active: dict[int, subprocess.Popen[str]] = {}
_busy = False


def is_busy() -> bool:
    with _guard:
        return _busy


def launch(
    run_id: int,
    source: str,
    base_url: str,
    headers: dict[str, str],
    timeout: int,
    allowed: list[str],
) -> None:
    global _busy
    with _guard:
        if _busy:
            raise RuntimeError("已有任务在执行")
        _busy = True
    thread = threading.Thread(
        target=_execute,
        args=(run_id, source, base_url, headers, timeout, allowed),
        daemon=True,
        name=f"testry-run-{run_id}",
    )
    thread.start()


def cancel(run_id: int) -> None:
    with _guard:
        process = _active.get(run_id)
    if process is not None and process.poll() is None:
        process.kill()


def _execute(
    run_id: int,
    source: str,
    base_url: str,
    headers: dict[str, str],
    timeout: int,
    allowed: list[str],
) -> None:
    global _busy
    log = ""
    status = "failed"
    results: list[dict] = []
    try:
        assert_same_origin(base_url, allowed)
        with TemporaryDirectory(prefix="testry-run-") as folder:
            root = Path(folder)
            (root / "runner_config.json").write_text(
                json.dumps(
                    {"base_url": base_url, "headers": headers, "timeout": timeout},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            template = Path(__file__).with_name("executor_conftest.py").read_text(encoding="utf-8")
            (root / "conftest.py").write_text(template, encoding="utf-8")
            (root / "test_api.py").write_text(source, encoding="utf-8")
            env = os.environ.copy()
            env.pop("PYTEST_ADDOPTS", None)
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "test_api.py",
                    "--rootdir",
                    str(root),
                    "--confcutdir",
                    str(root),
                    "-p",
                    "no:cacheprovider",
                    "--tb=short",
                    "-q",
                ],
                cwd=root,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            with _guard:
                _active[run_id] = process
            try:
                output, _ = process.communicate(timeout=min(120, max(timeout, 5) + 25))
            except subprocess.TimeoutExpired:
                process.kill()
                output, _ = process.communicate()
                output = (output or "") + "\n执行超时，已停止。"
            log = (output or "")[:100_000]
            result_path = root / "runner_results.json"
            if result_path.exists():
                loaded = json.loads(result_path.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    results = [item for item in loaded if isinstance(item, dict)]
            if process.returncode in {0, 1}:
                status = "completed"
            else:
                status = "failed"
    except (AddressError, OSError, json.JSONDecodeError) as exc:
        log = (log + "\n" + str(exc)).strip()[:100_000]
        status = "failed"
    except Exception as exc:
        log = (log + "\n执行器异常：" + type(exc).__name__).strip()[:100_000]
        status = "failed"
    finally:
        with _guard:
            _active.pop(run_id, None)
            _busy = False
        _save(run_id, status, log, results)


def _status_code(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value < 100 or value > 599:
        return None
    return value


def _save(run_id: int, status: str, log: str, results: list[dict]) -> None:
    db = SessionLocal()
    try:
        run = db.get(TestRun, run_id)
        if run is None:
            return
        run.log = log
        run.finished_at = run.finished_at or datetime.now(UTC)
        if run.status == "cancelled":
            db.commit()
            return
        passed = failed = errors = skipped = 0
        for item in results:
            outcome = str(item.get("status") or "error")
            if outcome == "passed":
                passed += 1
            elif outcome == "failed":
                failed += 1
            elif outcome == "skipped":
                skipped += 1
            else:
                errors += 1
                outcome = "error"
            db.add(
                TestRunResult(
                    run_id=run.id,
                    case_code=str(item.get("code") or "")[:64],
                    title=str(item.get("title") or "")[:200],
                    status=outcome,
                    request_text=json.dumps(item.get("request") or {}, ensure_ascii=False)[:20000],
                    response_text=str(item.get("response") or "")[:20000],
                    error_text=str(item.get("error") or "")[:8000],
                    duration_ms=int(item.get("duration_ms") or 0),
                    actual_status=_status_code(item.get("status_code")),
                    expected_status=_status_code(item.get("expected_status")),
                )
            )
        run.status = status
        run.passed_count = passed
        run.failed_count = failed
        run.error_count = errors
        run.skipped_count = skipped
        db.commit()
    finally:
        db.close()
