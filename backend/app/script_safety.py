"""Reject scripts that could run commands or call hosts outside the environment."""

from __future__ import annotations

import ast

ALLOWED_MODULES = {"pytest", "json"}
FORBIDDEN_NAMES = {
    "exec",
    "eval",
    "compile",
    "open",
    "input",
    "breakpoint",
    "globals",
    "locals",
    "vars",
    "getattr",
    "setattr",
    "delattr",
    "help",
    "__import__",
    "copyright",
    "credits",
    "license",
    "exit",
    "quit",
}
FORBIDDEN_ATTRS = {
    "system",
    "popen",
    "spawn",
    "remove",
    "unlink",
    "rmtree",
    "Popen",
    "run",
    "check_output",
    "read_text",
    "write_text",
    "write_bytes",
    "read_bytes",
}


class ScriptError(ValueError):
    """The script is not safe to execute."""


def check_script(source: str) -> None:
    if len(source) > 100_000:
        raise ScriptError("脚本超过 100KB")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ScriptError("脚本语法不正确") from exc
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] not in ALLOWED_MODULES:
                    raise ScriptError("脚本只能导入 pytest 和 json")
        elif isinstance(node, ast.ImportFrom):
            module = (node.module or "").split(".")[0]
            if module not in ALLOWED_MODULES:
                raise ScriptError("脚本只能导入 pytest 和 json")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            raise ScriptError("脚本包含不允许执行的调用")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("_") or node.attr in FORBIDDEN_ATTRS:
                raise ScriptError("脚本包含不允许执行的调用")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            lowered = node.value.lower()
            if "http://" in lowered or "https://" in lowered or lowered.startswith("//"):
                raise ScriptError("脚本里不能写绝对地址，请求只会发到所选环境")
