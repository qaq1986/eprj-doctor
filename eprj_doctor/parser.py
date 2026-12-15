"""Read-only parser for the EasyEDA Pro folder-based .eprj3 format.

The format stores every document as an append-only JSON log.  Each source
line is ``outer||payload|``.  The winner for a given object id is the record
with the highest ticket (ties: larger document client).  A winner whose
payload is empty is a tombstone: the object no longer exists.

This module deliberately has no third-party dependencies and never writes
to the project being inspected.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ParseIssue(Exception):
    """A malformed source line."""

    def __init__(self, message: str, line: int):
        super().__init__(message)
        self.message = message
        self.line = line


@dataclass
class Record:
    type: str
    id: str
    ticket: int | None
    line: int
    payload: Any
    source: str = ""

    @property
    def deleted(self) -> bool:
        return self.payload is None or self.payload == ""


@dataclass
class Document:
    file: str
    doc_type: str
    client: str
    uuid: str
    start_line: int
    records: list[Record] = field(default_factory=list)
    effective: dict[str, Record] = field(default_factory=dict)
    meta: dict[str, Any] | None = None


@dataclass
class Project:
    root: Path
    metadata_path: Path | None
    metadata: dict[str, Any] | None
    files: list[str] = field(default_factory=list)
    documents: list[Document] = field(default_factory=list)
    issues: list[dict[str, Any]] = field(default_factory=list)

    @property
    def name(self) -> str:
        if self.metadata and isinstance(self.metadata.get("name"), str):
            return self.metadata["name"]
        return self.root.name

    def documents_of(self, doc_type: str) -> list[Document]:
        return [d for d in self.documents if d.doc_type == doc_type]

    def docs_by_uuid(self, doc_type: str) -> dict[str, Document]:
        return {d.uuid: d for d in self.documents_of(doc_type) if d.uuid}


_SOURCE_SUFFIXES = (".esch2", ".epcb2", ".epan2")


def _split_line(line: str) -> tuple[dict[str, Any], Any]:
    """Return (outer, payload) for one source line.

    Raises ParseIssue when the line cannot be parsed.
    """
    s = line.rstrip("\r\n")
    if "||" not in s:
        raise ParseIssue("缺少 '||' 分隔符", 0)
    outer_s, rest = s.split("||", 1)
    try:
        outer = json.loads(outer_s)
    except Exception as exc:  # noqa: BLE001 - report the raw error text
        raise ParseIssue(f"外层 JSON 解析失败: {exc}", 0) from exc
    if not isinstance(outer, dict):
        raise ParseIssue("外层数据不是对象", 0)
    # Spec: every record line ends with a single '|'.  Older exporters may
    # omit the trailing pipe, so accept both shapes.
    if rest.endswith("|"):
        rest = rest[:-1]
    try:
        payload = json.loads(rest) if rest.strip() else ""
    except Exception as exc:  # noqa: BLE001
        raise ParseIssue(f"内层 JSON 解析失败: {exc}", 0) from exc
    return outer, payload


def _ticket(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_source_file(path: Path, rel: str) -> tuple[list[Document], list[dict[str, Any]]]:
    """Parse one source log file into documents and parse issues."""
    documents: list[Document] = []
    issues: list[dict[str, Any]] = []
    current: Document | None = None
    try:
        text = path.read_text(encoding="utf-8-sig")
    except Exception as exc:  # noqa: BLE001
        return [], [{"file": rel, "line": 0, "message": f"无法读取文件: {exc}"}]

    for lineno, raw in enumerate(text.splitlines(), 1):
        if not raw.strip():
            continue
        try:
            outer, payload = _split_line(raw)
        except ParseIssue as exc:
            issues.append({"file": rel, "line": lineno, "message": exc.message})
            continue
        typ = outer.get("type")
        if typ == "DOCHEAD":
            if current is not None:
                documents.append(current)
            if isinstance(payload, dict):
                current = Document(
                    file=rel,
                    doc_type=str(payload.get("docType") or "UNKNOWN"),
                    client=str(payload.get("client") or ""),
                    uuid=str(payload.get("uuid") or ""),
                    start_line=lineno,
                )
            else:
                current = Document(file=rel, doc_type="UNKNOWN", client="", uuid="", start_line=lineno)
                issues.append({"file": rel, "line": lineno, "message": "DOCHEAD 的载荷不是对象"})
            continue
        if current is None:
            issues.append({"file": rel, "line": lineno, "message": "记录出现在首个 DOCHEAD 之前"})
            current = Document(file=rel, doc_type="UNKNOWN", client="", uuid="", start_line=lineno)
        rec = Record(
            type=str(typ or ""),
            id=str(outer.get("id") or ""),
            ticket=_ticket(outer.get("ticket")),
            line=lineno,
            payload=payload,
            source=rel,
        )
        current.records.append(rec)
        if not rec.id:
            continue
        # Winner: highest ticket; tie -> larger document client; still tie ->
        # later line (stable last-write-wins).
        old = current.effective.get(rec.id)
        if old is None:
            current.effective[rec.id] = rec
        else:
            old_t = old.ticket if old.ticket is not None else 0
            new_t = rec.ticket if rec.ticket is not None else 0
            old_c = current.client or ""
            new_c = current.client or ""
            if new_t > old_t or (new_t == old_t and new_c >= old_c):
                current.effective[rec.id] = rec

    if current is not None:
        documents.append(current)
    if not documents and text.strip():
        issues.append({"file": rel, "line": 1, "message": "文件中没有 DOCHEAD"})

    # Drop tombstoned winners from effective and store document metadata.
    for doc in documents:
        doc.effective = {k: v for k, v in doc.effective.items() if not v.deleted}
        meta = doc.effective.get("META")
        if meta is not None and isinstance(meta.payload, dict):
            doc.meta = meta.payload
    return documents, issues


def resolve_root(target: Path) -> tuple[Path, Path | None]:
    """Return (project_dir, metadata_path) for a path the user passed."""
    target = target.resolve()
    if target.is_file():
        if target.suffix == ".eprj3":
            return target.parent, target
        # A single source file: treat its parent as root, no metadata.
        return target.parent, None
    candidates = sorted(target.glob("*.eprj3"))
    if candidates:
        return target, candidates[0]
    # Allow passing the directory that contains the one project folder.
    subdirs = [p for p in target.iterdir() if p.is_dir() and list(p.glob("*.eprj3"))]
    if len(subdirs) == 1:
        sub = subdirs[0]
        return sub, sorted(sub.glob("*.eprj3"))[0]
    # Fall back to .epro2 / plain directory (still search source files).
    return target, None


def load_project(target: str | Path) -> Project:
    root, metadata_path = resolve_root(Path(target))
    metadata: dict[str, Any] | None = None
    issues: list[dict[str, Any]] = []
    if metadata_path is not None:
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8-sig"))
        except Exception as exc:  # noqa: BLE001
            issues.append({"file": metadata_path.name, "line": 0, "message": f".eprj3 元数据解析失败: {exc}"})
    files: list[str] = []
    docs: list[Document] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in _SOURCE_SUFFIXES:
            continue
        rel = path.relative_to(root).as_posix()
        files.append(rel)
        ds, iss = parse_source_file(path, rel)
        docs.extend(ds)
        issues.extend(iss)
    return Project(
        root=root,
        metadata_path=metadata_path,
        metadata=metadata,
        files=files,
        documents=docs,
        issues=issues,
    )


def attr_map(doc: Document, parent_id: str) -> dict[str, str]:
    """Return the attributes whose ATTR.parentId points at ``parent_id``."""
    out: dict[str, str] = {}
    for rec in doc.effective.values():
        if rec.type != "ATTR" or not isinstance(rec.payload, dict):
            continue
        if str(rec.payload.get("parentId") or "") != parent_id:
            continue
        key = rec.payload.get("key")
        if key is not None:
            out[str(key)] = str(rec.payload.get("value") or "")
    return out


def components(doc: Document) -> list[Record]:
    return [r for r in doc.effective.values() if r.type == "COMPONENT"]
