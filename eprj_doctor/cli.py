"""Command line entry point for EPRJ Doctor."""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__
from .diff import diff_projects, render_diff_text
from .explain import ExplainError, explain_report
from .official import OfficialValidationError, validate_project
from .parser import load_project
from .report import build_report, render_markdown, render_text
from .rules import check_project


def _load_and_check(path: str):
    project = load_project(path)
    findings = check_project(project)
    report = build_report(project, findings)
    return project, findings, report


def _write_out(path: str, text: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _cmd_check(args: argparse.Namespace) -> int:
    try:
        project, _findings, report = _load_and_check(args.path)
    except FileNotFoundError as exc:
        print(f"eprj-doctor: {exc}", file=sys.stderr)
        return 2
    if args.official:
        try:
            report["official_validation"] = validate_project(project, cli=args.official_cli, lenient=args.official_lenient)
        except OfficialValidationError as exc:
            print(f"eprj-doctor: 官方 format.validate 不可用：{exc}", file=sys.stderr)
            return 3
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_text(report), end="")
    if args.out:
        _write_out(args.out, render_markdown(report))
        if not args.json:
            print(f"Markdown 报告已写入: {args.out}")
        else:
            print(f"Markdown 报告已写入: {args.out}", file=sys.stderr)

    if args.explain:
        try:
            text = explain_report(report, model=args.model, base_url=args.base_url)
            print("\n## 可选的 AI 解释\n")
            print(text)
            if args.out:
                with open(args.out, "a", encoding="utf-8", newline="\n") as fh:
                    fh.write("\n\n## 可选的 AI 解释\n\n" + text + "\n")
        except ExplainError as exc:
            print(f"eprj-doctor: --explain 失败：{exc}", file=sys.stderr)
            return 3

    summary = report["summary"]
    off = report.get("official_validation", {}).get("summary", {})
    if args.fail_on == "warning" and (summary["error"] or summary["warning"] or off.get("error", 0) or off.get("warning", 0)):
        return 1
    if args.fail_on == "error" and (summary["error"] or off.get("error", 0)):
        return 1
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    old = load_project(args.old)
    new = load_project(args.new)
    result = diff_projects(old, new)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render_diff_text(result), end="")
    if args.out:
        if args.json:
            _write_out(args.out, json.dumps(result, ensure_ascii=False, indent=2))
        else:
            _write_out(args.out, render_diff_text(result))
    if args.fail_on_change and any(v for k, v in result["summary"].items() if k != "components_changed" or v):
        return 1
    return 0


def _cmd_explain(args: argparse.Namespace) -> int:
    try:
        with open(args.report, encoding="utf-8") as fh:
            report = json.load(fh)
    except Exception as exc:  # noqa: BLE001
        print(f"eprj-doctor: 无法读取报告: {exc}", file=sys.stderr)
        return 2
    try:
        text = explain_report(report, model=args.model, base_url=args.base_url)
    except ExplainError as exc:
        print(f"eprj-doctor: {exc}", file=sys.stderr)
        return 3
    print(text)
    if args.out:
        _write_out(args.out, text + "\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="eprj-doctor", description="嘉立创EDA .eprj3 工程体检与增量审阅工具")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    c = sub.add_parser("check", help="检查一个 .eprj3 工程")
    c.add_argument("path", help=".eprj3 工程目录（或 .eprj3 索引文件）")
    c.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    c.add_argument("--out", help="写入 Markdown 报告")
    c.add_argument("--fail-on", choices=["error", "warning", "never"], default="error", help="退出码阈值（默认 error）")
    c.add_argument("--explain", action="store_true", help="可选：调用 OpenAI 兼容模型解释结果（需要 EPRJ_DOCTOR_API_KEY）")
    c.add_argument("--official", action="store_true", help="可选：同时调用本机嘉立创EDA CLI 的官方 format.validate（会较慢）")
    c.add_argument("--official-cli", default=None, help="lceda-pro / easyeda-pro 可执行文件路径（默认自动查找）")
    c.add_argument("--official-lenient", action="store_true", help="--official 时传递 --lenient（旧工程缺新必填字段降级为 warning）")
    c.add_argument("--model", default="deepseek-chat", help="--explain 的模型名")
    c.add_argument("--base-url", default="https://api.deepseek.com", help="--explain 的 OpenAI 兼容 base URL")
    c.set_defaults(func=_cmd_check)

    d = sub.add_parser("diff", help="语义化比较两个 .eprj3 工程版本")
    d.add_argument("old")
    d.add_argument("new")
    d.add_argument("--json", action="store_true")
    d.add_argument("--out")
    d.add_argument("--fail-on-change", action="store_true")
    d.set_defaults(func=_cmd_diff)

    e = sub.add_parser("explain", help="对已有 JSON 报告做可选的 AI 解释")
    e.add_argument("report")
    e.add_argument("--model", default="deepseek-chat")
    e.add_argument("--base-url", default="https://api.deepseek.com")
    e.add_argument("--out")
    e.set_defaults(func=_cmd_explain)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
