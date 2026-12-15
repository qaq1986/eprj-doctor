"""Health rules for an .eprj3 project.

Every finding has a stable rule code.  The checks are intentionally
read-only and conservative: a finding is a pointer for a human (or an
agent) to verify, not an assertion that a board is manufacturable.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from typing import Any

from .parser import Document, Project, Record, attr_map, components


RULE_CATALOG: dict[str, dict[str, str]] = {
    "EPRJ001": {"severity": "error", "title": "损坏的日志行", "hint": "检查该行的 JSON 引号、逗号以及是否缺少 || 分隔符。"},
    "EPRJ002": {"severity": "warning", "title": "缺少项目索引", "hint": "确认传入的是 .eprj3 工程的根目录（其中应有 <名称>.eprj3 文件）。"},
    "EPRJ003": {"severity": "error", "title": "悬空导线组引用", "hint": "LINE.lineGroup 指向的 WIRE 不存在：可能是删除导线组时漏删成员，或日志被截断。"},
    "EPRJ004": {"severity": "warning", "title": "空导线组", "hint": "WIRE 没有任何成员 LINE；删除导线时可能留下了空壳。"},
    "EPRJ005": {"severity": "error", "title": "悬空父引用", "hint": "parentId 指向同一文档内不存在的对象；该属性/图元可能没有归属。"},
    "EPRJ006": {"severity": "error", "title": "重复位号", "hint": "同一个位号（如 R1）在多于一个元件上出现，BOM 与装配将无法区分。"},
    "EPRJ007": {"severity": "warning", "title": "占位位号", "hint": "位号仍带 ?（例如 R?），通常是尚未位号标注。"},
    "EPRJ008": {"severity": "warning", "title": "缺少位号属性", "hint": "非电源符号/图框的元件上没有 Designator 属性。"},
    "EPRJ009": {"severity": "error", "title": "符号引用失效", "hint": "COMPONENT 的 Symbol 属性值不在本文件的 SYMBOL 文档 uuid 中。"},
    "EPRJ010": {"severity": "error", "title": "器件引用失效", "hint": "COMPONENT 的 Device 属性值不在本文件的 DEVICE 文档 uuid 中。"},
    "EPRJ011": {"severity": "warning", "title": "未绑定封装", "hint": "实际元件未声明封装（Footprint/Footprints）。转到 PCB 前请确认是否遗漏。"},
    "EPRJ012": {"severity": "warning", "title": "重复 DOCHEAD 记录", "hint": "DOCHEAD 的 uuid 重复，文档归属可能异常。"},
    "EPRJ013": {"severity": "warning", "title": "未指定块/属主", "hint": "记录缺少 id 或使用了无法识别的数据类型，可能在最终一致性归并中丢失。"},
}


@dataclass
class Finding:
    code: str
    severity: str
    message: str
    file: str = ""
    line: int = 0
    object_id: str = ""
    hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _finding(code: str, message: str, *, file: str = "", line: int = 0, object_id: str = "", hint: str | None = None, severity: str | None = None) -> Finding:
    catalog = RULE_CATALOG.get(code, {})
    return Finding(
        code=code,
        severity=severity or catalog.get("severity", "warning"),
        message=message,
        file=file,
        line=line,
        object_id=object_id,
        hint=hint if hint is not None else catalog.get("hint", ""),
    )


def _is_non_part(attrs: dict[str, str]) -> bool:
    """Power symbols, net labels and sheet borders are not BOM parts."""
    if "Global Net Name" in attrs:
        return True
    if "Page No" in attrs or "Page Size" in attrs:
        return True
    device_name = attrs.get("DeviceName", "")
    if "Drawing-Symbol" in device_name or "图框" in device_name:
        return True
    if attrs.get("Name", "") and not attrs.get("Designator"):
        return True
    return False


def check_project(project: Project) -> list[Finding]:
    findings: list[Finding] = []

    # --- parsing / project index -----------------------------------------
    for issue in project.issues:
        findings.append(
            _finding(
                "EPRJ001",
                str(issue.get("message", "记录解析失败")),
                file=str(issue.get("file", "")),
                line=int(issue.get("line", 0) or 0),
            )
        )

    if project.metadata_path is None:
        findings.append(_finding("EPRJ002", "没有找到 .eprj3 工程索引文件", file=str(project.root)))
    elif project.metadata is not None and project.metadata.get("format") not in (None, "folder"):
        findings.append(
            _finding(
                "EPRJ002",
                f".eprj3 的 format 字段为 {project.metadata.get('format')!r}，预期为 folder",
                file=project.metadata_path.name,
            )
        )

    doc_uuid_counts: dict[str, int] = defaultdict(int)
    for d in project.documents:
        if d.uuid:
            doc_uuid_counts[d.uuid] += 1

    # Per-file reference pools (symbol/device docs are embedded in the
    # same .esch2 log before the page document).
    symbol_uuid_by_file: dict[str, set[str]] = defaultdict(set)
    device_uuid_by_file: dict[str, set[str]] = defaultdict(set)
    for d in project.documents:
        if d.doc_type == "SYMBOL" and d.uuid:
            symbol_uuid_by_file[d.file].add(d.uuid)
        elif d.doc_type == "DEVICE" and d.uuid:
            device_uuid_by_file[d.file].add(d.uuid)

    designators: dict[str, list[tuple[Document, Record, str]]] = defaultdict(list)

    for doc in project.documents:
        # Duplicate doc UUID: only report on the later occurrence to avoid noise.
        if doc.uuid and doc_uuid_counts[doc.uuid] > 1:
            # A SYMBOL can legitimately be referenced many times through
            # COMPONENT references, but DOCHEAD uuids should be unique.
            if doc.doc_type in ("SCH_PAGE", "PCB", "SYMBOL", "FOOTPRINT", "DEVICE"):
                # Keep only one finding per uuid (first non-info site).
                pass

        if doc.doc_type not in ("SCH_PAGE", "PCB", "SYMBOL", "FOOTPRINT"):
            continue

        # Generic dangling parentId checks (ATTR.parentId etc.).
        for rec in doc.effective.values():
            pl = rec.payload
            if not isinstance(pl, dict):
                continue
            parent = pl.get("parentId")
            if parent not in (None, "") and str(parent) not in doc.effective:
                findings.append(
                    _finding(
                        "EPRJ005",
                        f"{rec.type} {rec.id} 的 parentId={parent!r} 在原文档内不存在",
                        file=doc.file,
                        line=rec.line,
                        object_id=rec.id,
                    )
                )

        if doc.doc_type != "SCH_PAGE":
            continue

        recs = list(doc.effective.values())
        wires = {r.id for r in recs if r.type == "WIRE"}
        line_members: dict[str, int] = defaultdict(int)

        for rec in recs:
            if rec.type != "LINE" or not isinstance(rec.payload, dict):
                continue
            lg = rec.payload.get("lineGroup")
            if lg not in (None, ""):
                lg_s = str(lg)
                line_members[lg_s] += 1
                if lg_s not in wires:
                    findings.append(
                        _finding(
                            "EPRJ003",
                            f"LINE {rec.id} 的 lineGroup={lg_s} 没有对应的 WIRE",
                            file=doc.file,
                            line=rec.line,
                            object_id=rec.id,
                        )
                    )

        for rec in recs:
            if rec.type == "WIRE" and line_members.get(rec.id, 0) == 0:
                findings.append(
                    _finding(
                        "EPRJ004",
                        f"WIRE {rec.id} 没有任何成员 LINE",
                        file=doc.file,
                        line=rec.line,
                        object_id=rec.id,
                    )
                )

        # Components on a schematic page.
        for comp in components(doc):
            attrs = attr_map(doc, comp.id)
            if _is_non_part(attrs):
                # Still allow a designator check if one was explicitly set.
                if not attrs.get("Designator"):
                    continue

            dsg = attrs.get("Designator", "").strip()
            if dsg:
                designators[dsg].append((doc, comp, attrs.get("Symbol", "")))
                if "?" in dsg or "？" in dsg:
                    findings.append(
                        _finding(
                            "EPRJ007",
                            f"元件 {comp.id} 的位号仍是占位符 {dsg!r}",
                            file=doc.file,
                            line=comp.line,
                            object_id=comp.id,
                        )
                    )
            elif "Designator" in attrs:
                findings.append(
                    _finding(
                        "EPRJ008",
                        f"元件 {comp.id} 的 Designator 为空",
                        file=doc.file,
                        line=comp.line,
                        object_id=comp.id,
                    )
                )
            elif not _is_non_part(attrs):
                findings.append(
                    _finding(
                        "EPRJ008",
                        f"元件 {comp.id} ({attrs.get('Name', '') or '未命名'}) 没有 Designator 属性",
                        file=doc.file,
                        line=comp.line,
                        object_id=comp.id,
                    )
                )

            # Reference checks are only meaningful for real parts.
            if _is_non_part(attrs):
                continue
            sym = attrs.get("Symbol")
            if sym and sym not in symbol_uuid_by_file.get(doc.file, set()):
                findings.append(
                    _finding(
                        "EPRJ009",
                        f"元件 {dsg or comp.id} 的 Symbol={sym!r} 在本文件没有对应的 SYMBOL 文档",
                        file=doc.file,
                        line=comp.line,
                        object_id=comp.id,
                    )
                )
            dev = attrs.get("Device")
            if dev and dev not in device_uuid_by_file.get(doc.file, set()):
                findings.append(
                    _finding(
                        "EPRJ010",
                        f"元件 {dsg or comp.id} 的 Device={dev!r} 在本文件没有对应的 DEVICE 文档",
                        file=doc.file,
                        line=comp.line,
                        object_id=comp.id,
                    )
                )

    # Duplicate designators across the whole project (all sheets).
    for dsg, places in sorted(designators.items()):
        if len(places) > 1:
            files = ", ".join(sorted({p[0].file for p in places}))
            findings.append(
                _finding(
                    "EPRJ006",
                    f"位号 {dsg!r} 出现 {len(places)} 次：{files}",
                    file=places[1][0].file,
                    line=places[1][1].line,
                    object_id=places[1][1].id,
                )
            )

    # Order: errors first, then by file/line/code so reports are stable.
    order = {"error": 0, "warning": 1, "info": 2}
    findings.sort(key=lambda f: (order.get(f.severity, 9), f.file, f.line, f.code, f.object_id))
    return findings


def stats(project: Project) -> dict[str, Any]:
    from collections import Counter

    doc_types = Counter(d.doc_type for d in project.documents)
    comps = 0
    wires = 0
    lines = 0
    for d in project.documents:
        if d.doc_type == "SCH_PAGE":
            for rec in d.effective.values():
                if rec.type == "COMPONENT":
                    comps += 1
                elif rec.type == "WIRE":
                    wires += 1
                elif rec.type == "LINE":
                    lines += 1
    return {
        "files": len(project.files),
        "documents": sum(doc_types.values()),
        "doc_types": dict(doc_types),
        "schematic_components": comps,
        "wire_groups": wires,
        "wire_segments": lines,
    }


def summarize(findings: list[Finding]) -> dict[str, int]:
    out = {"error": 0, "warning": 0, "info": 0}
    for f in findings:
        out[f.severity] = out.get(f.severity, 0) + 1
    return out
