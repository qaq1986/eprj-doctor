"""Optional bridge to the official EasyEDA Pro format validator.

`lceda-pro format validate --file <file>` ships with the EDA Pro desktop
client.  This module uses it only when the user explicitly asks for
``--official``; it never installs anything and never opens a GUI.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .parser import Project


class OfficialValidationError(RuntimeError):
    pass


def find_cli() -> str | None:
    """Return a path to an installed lceda-pro/easyeda-pro CLI, if any."""
    env = os.environ.get("EPRJ_DOCTOR_EDA_CLI")
    candidates: list[str] = []
    if env:
        candidates.append(env)
    candidates.extend(["lceda-pro", "easyeda-pro"])
    for c in candidates:
        if os.path.sep in c or (len(c) > 1 and c[1] == ":"):
            if Path(c).is_file():
                return str(Path(c))
        else:
            w = shutil.which(c)
            if w:
                return w
    for p in (
        r"C:\Program Files\lceda-pro\lceda-pro.exe",
        r"C:\Program Files\easyeda-pro\easyeda-pro.exe",
    ):
        if os.path.isfile(p):
            return p
    return None


def validate_source(path: str | Path, cli: str | None = None, timeout: int = 180, lenient: bool = False) -> dict[str, Any]:
    """Run the official validator for one source file and return its value."""
    exe = cli or find_cli()
    if not exe:
        raise OfficialValidationError("未找到 lceda-pro / easyeda-pro CLI（可用 EPRJ_DOCTOR_EDA_CLI 指定）")
    cmd = [exe, "format", "validate", "--file", str(path)]
    if lenient:
        cmd.append("--lenient")
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except Exception as exc:  # noqa: BLE001
        raise OfficialValidationError(f"运行官方 validator 失败: {exc}") from exc
    try:
        outer = json.loads(proc.stdout)
    except Exception as exc:  # noqa: BLE001
        raise OfficialValidationError(
            f"官方 validator 输出不是 JSON（exit {proc.returncode}）: {proc.stdout[:300]} {proc.stderr[:300]}"
        ) from exc
    if not outer.get("ok"):
        raise OfficialValidationError(str(outer.get("error") or outer)[:500])
    value = outer.get("value") or {}
    return value


def validate_project(project: Project, cli: str | None = None, timeout: int = 180, lenient: bool = False) -> dict[str, Any]:
    """Validate all source files of a project and aggregate official findings."""
    exe = cli or find_cli()
    if not exe:
        raise OfficialValidationError("未找到 lceda-pro / easyeda-pro CLI（可用 EPRJ_DOCTOR_EDA_CLI 指定）")
    problems: list[dict[str, Any]] = []
    by_code: dict[str, int] = {}
    totals = {"error": 0, "warning": 0, "info": 0}
    files_with_problems: dict[str, int] = {}
    for rel in project.files:
        value = validate_source(project.root / rel, exe, timeout=timeout, lenient=lenient)
        s = value.get("summary") or {}
        for k in totals:
            totals[k] += int(s.get(k, 0) or 0)
        for code, n in (s.get("byCode") or {}).items():
            by_code[code] = by_code.get(code, 0) + int(n)
        for prob in value.get("problems") or []:
            p = dict(prob)
            p["file"] = rel
            p["line"] = prob.get("fileLine") or 0
            problems.append(p)
        if s.get("error", 0) or s.get("warning", 0):
            files_with_problems[rel] = int(s.get("error", 0) or 0) + int(s.get("warning", 0) or 0)
    problems.sort(key=lambda p: ({"error": 0, "warning": 1, "info": 2}.get(p.get("severity", ""), 9), p.get("file", ""), p.get("line", 0), p.get("code", "")))
    return {
        "available": True,
        "cli": exe,
        "files": len(project.files),
        "lenient": lenient,
        "summary": totals,
        "by_code": dict(sorted(by_code.items(), key=lambda kv: (-kv[1], kv[0]))),
        "files_with_problems": files_with_problems,
        "problems": problems,
    }
