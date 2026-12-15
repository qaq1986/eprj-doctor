"""Report building and human-readable rendering."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from . import __version__
from .parser import Project
from .rules import Finding, summarize, stats

SCHEMA_VERSION = 1


def build_report(project: Project, findings: list[Finding]) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "eprj-doctor",
        "tool_version": __version__,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": project.name,
        "root": str(project.root),
        "stats": stats(project),
        "summary": summarize(findings),
        "findings": [f.to_dict() for f in findings],
    }


def render_markdown(report: dict[str, Any], max_findings: int = 500) -> str:
    s = report.get("summary", {})
    errors = s.get("error", 0)
    warnings = s.get("warning", 0)
    stats_ = report.get("stats", {})
    lines: list[str] = []
    lines.append("# EPRJ Doctor 体检报告")
    lines.append("")
    lines.append(f"- 项目：`{report.get('project', '')}`")
    lines.append(f"- 路径：`{report.get('root', '')}`")
    lines.append(f"- 生成时间（UTC）：{report.get('generated_at', '')}")
    lines.append(f"- 规则结果：**{errors} error · {warnings} warning**")
    if errors == 0 and warnings == 0:
        lines.append("- 结论：**未发现规则覆盖范围内的问题**")
    elif errors == 0:
        lines.append("- 结论：**无 error；有 warning，建议逐条确认**")
    else:
        lines.append("- 结论：**发现 error，请处理后交由 EDA DRC 进一步验证**")
    lines.append("")
    lines.append("> 这是一份只读的静态规则体检，不替代嘉立创EDA 的 DRC、电气规则检查或人工评审。")
    lines.append("")
    lines.append("## 统计")
    lines.append("")
    lines.append("| 项 | 数量 |")
    lines.append("|---|---:|")
    lines.append(f"| 源文件 | {stats_.get('files', 0)} |")
    lines.append(f"| 文档总数 | {stats_.get('documents', 0)} |")
    for k, v in sorted(stats_.get("doc_types", {}).items()):
        lines.append(f"| {k} 文档 | {v} |")
    lines.append(f"| 原理图元件 | {stats_.get('schematic_components', 0)} |")
    lines.append(f"| 导线组 | {stats_.get('wire_groups', 0)} |")
    lines.append(f"| 导线线段 | {stats_.get('wire_segments', 0)} |")
    lines.append("")
    official = report.get("official_validation")
    if official:
        os_ = official.get("summary", {})
        lines.append("## 官方 format.validate（可选）")
        lines.append("")
        lines.append(f"- CLI：`{official.get('cli', '')}`")
        lines.append(f"- 文件：{official.get('files', 0)} · error {os_.get('error', 0)} · warning {os_.get('warning', 0)} · info {os_.get('info', 0)} · lenient={official.get('lenient', False)}")
        bc = official.get("by_code") or {}
        if bc:
            lines.append("- 类型：" + "、".join(f"{k}×{v}" for k, v in bc.items()))
        lines.append("")
        probs = [p for p in official.get("problems", []) if p.get("severity") in ("error", "warning")]
        for p in probs[:200]:
            loc = f"{p.get('file', '')}:{p.get('line', 0)}"
            lines.append(f"- [{p.get('severity', '')}] {p.get('code', '')} {p.get('message', '')} — `{loc}`")
            if p.get("hint"):
                lines.append(f"  - 建议：{p['hint']}")
        lines.append("")
    findings = report.get("findings", [])
    lines.append(f"## 发现（{len(findings)} 条）")
    lines.append("")
    if not findings:
        lines.append("规则覆盖范围内未发现问题。")
        lines.append("")
    else:
        by_code: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for f in findings:
            by_code[f["code"]].append(f)
        for code in sorted(by_code):
            group = by_code[code]
            sev = group[0].get("severity", "")
            lines.append(f"### {code} × {len(group)}（{sev}）")
            lines.append("")
            hint = group[0].get("hint", "")
            if hint:
                lines.append(f"建议：{hint}")
                lines.append("")
            for f in group[:max_findings]:
                loc = f.get("file", "")
                if f.get("line"):
                    loc += f":{f['line']}"
                oid = f.get("object_id", "")
                suffix = f"（对象 `{oid}`）" if oid else ""
                lines.append(f"- {f.get('message', '')} — `{loc}`{suffix}")
            if len(group) > max_findings:
                lines.append(f"- …… 其余 {len(group) - max_findings} 条已省略")
            lines.append("")
    return "\n".join(lines) + "\n"


def render_text(report: dict[str, Any]) -> str:
    s = report.get("summary", {})
    st = report.get("stats", {})
    lines = [
        f"EPRJ Doctor {report.get('tool_version', '')} — {report.get('project', '')}",
        f"{st.get('files', 0)} files · {st.get('documents', 0)} documents · "
        f"{st.get('schematic_components', 0)} schematic components · "
        f"{st.get('wire_groups', 0)} wire groups · {st.get('wire_segments', 0)} wire segments",
        f"RESULT {s.get('error', 0)} error(s), {s.get('warning', 0)} warning(s)",
    ]
    for f in report.get("findings", []):
        loc = f.get("file", "")
        if f.get("line"):
            loc += f":{f['line']}"
        lines.append(f"[{f.get('severity', '').upper()}] {f.get('code', '')} {f.get('message', '')} ({loc})")
    official = report.get("official_validation")
    if official:
        os_ = official.get("summary", {})
        lines.append(
            f"OFFICIAL format.validate: {os_.get('error', 0)} error(s), {os_.get('warning', 0)} warning(s), "
            f"{os_.get('info', 0)} info · files={official.get('files', 0)}"
        )
        for p in [x for x in official.get("problems", []) if x.get("severity") in ("error", "warning")][:20]:
            lines.append(f"[OFFICIAL:{p.get('severity', '')}] {p.get('code', '')} {p.get('message', '')} "
                         f"({p.get('file', '')}:{p.get('line', 0)})")
        if len([x for x in official.get("problems", []) if x.get("severity") in ("error", "warning")]) > 20:
            lines.append("... 更多官方 validator 问题已写入 JSON / Markdown 报告")
    return "\n".join(lines) + "\n"
