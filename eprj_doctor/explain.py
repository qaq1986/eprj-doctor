"""Optional LLM explanation layer.

Uses the OpenAI-compatible chat completions shape.  No network call is
made unless the user explicitly runs the ``explain`` command / --explain.
Core checks never send project data anywhere.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


class ExplainError(RuntimeError):
    pass


SYSTEM_PROMPT = (
    "你是一位细致、诚实的硬件工程审阅助手。只能依据给定的 EPRJ Doctor 规则检查结果，"
    "用中文给出：1) 最需要先确认的 3 个风险；2) 每个发现的可能原因与具体核验步骤；"
    "3) 不要编造未出现在报告里的元件、网络、数值或规则。"
    "如果只有 warning，也要说明它可能只是待确认项。"
    "这是静态规则体检，不能替代嘉立创EDA的 DRC 或电气验证，请明确说明这一点。"
    "输出干净简洁的 Markdown，不要重复整份 JSON。"
)


def build_messages(report: dict[str, Any]) -> list[dict[str, str]]:
    # Keep the prompt bounded; the structured report is the source of truth.
    essentials = {
        "project": report.get("project"),
        "summary": report.get("summary"),
        "stats": report.get("stats"),
        "findings": report.get("findings", [])[:80],
    }
    user = "以下是 EPRJ Doctor 生成的检查报告，请按系统要求给出解释与核验步骤：\n\n```json\n"
    user += json.dumps(essentials, ensure_ascii=False, indent=2)[:24000]
    user += "\n```"
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]


def _endpoint(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def explain_report(
    report: dict[str, Any],
    api_key: str | None = None,
    model: str = "deepseek-chat",
    base_url: str = "https://api.deepseek.com",
    timeout: int = 120,
) -> str:
    key = api_key or os.environ.get("EPRJ_DOCTOR_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise ExplainError(
            "未设置 EPRJ_DOCTOR_API_KEY（或 DEEPSEEK_API_KEY）。核心检查不需要 Key，"
            "这个环境变量只用于可选的 --explain 功能。"
        )
    payload = {
        "model": model,
        "messages": build_messages(report),
        "temperature": 0.2,
        "stream": False,
    }
    req = urllib.request.Request(
        _endpoint(base_url),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise ExplainError(f"模型接口返回 HTTP {exc.code}: {detail}") from exc
    except Exception as exc:  # noqa: BLE001
        raise ExplainError(f"调用模型失败: {exc}") from exc
    try:
        content = data["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "\n".join(str(x.get("text", "")) if isinstance(x, dict) else str(x) for x in content)
        return str(content).strip()
    except Exception as exc:  # noqa: BLE001
        raise ExplainError("模型接口返回格式不符合 OpenAI chat completions 约定") from exc
