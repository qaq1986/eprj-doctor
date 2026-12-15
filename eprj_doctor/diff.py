"""Incremental review: compare two .eprj3 project snapshots.

This is deliberately a *semantic* diff: a single changed ticket can emit
many log lines, but the user cares about which designator moved, changed
symbol, or which wire geometry was removed.  We compare the effective
(effective consistency) state rather than raw lines.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import Any

from .parser import Document, Project, Record, attr_map, components


def _seg_key(payload: dict[str, Any]) -> tuple[float, float, float, float]:
    def f(v: Any) -> float:
        try:
            return round(float(v), 2)
        except (TypeError, ValueError):
            return 0.0

    a = (f(payload.get("startX")), f(payload.get("startY")))
    b = (f(payload.get("endX")), f(payload.get("endY")))
    return (a[0], a[1], b[0], b[1]) if a <= b else (b[0], b[1], a[0], a[1])


def _wire_geometry(doc: Document) -> list[tuple[float, float, float, float]]:
    out = []
    for rec in doc.effective.values():
        if rec.type == "LINE" and isinstance(rec.payload, dict):
            out.append(_seg_key(rec.payload))
    out.sort()
    return out


def _geometry_hash(segments: list[tuple[float, float, float, float]]) -> str:
    return hashlib.sha256(repr(segments).encode("utf-8")).hexdigest()[:16]


def _snapshot(project: Project) -> dict[str, Any]:
    comps: dict[str, dict[str, Any]] = {}
    wire_pages: dict[str, dict[str, Any]] = {}
    dup_designators: set[str] = set()
    seen: dict[str, int] = defaultdict(int)
    for d in project.documents:
        if d.doc_type != "SCH_PAGE":
            continue
        for c in components(d):
            attrs = attr_map(d, c.id)
            dsg = attrs.get("Designator", "").strip()
            if dsg:
                seen[dsg] += 1
    dup_designators = {k for k, v in seen.items() if v > 1}

    for d in project.documents:
        if d.doc_type != "SCH_PAGE":
            continue
        page = d.file
        for c in components(d):
            attrs = attr_map(d, c.id)
            dsg = attrs.get("Designator", "").strip()
            # Use a globally unique key.  When the designator is unique we
            # use it directly so renames are visible as delete+add.
            key = dsg if (dsg and dsg not in dup_designators) else f"@id:{c.id}"
            if key in comps:
                key = f"{key}@{d.file}:{c.id}"
            pl = c.payload if isinstance(c.payload, dict) else {}
            comps[key] = {
                "key": key,
                "designator": dsg,
                "id": c.id,
                "page": page,
                "symbol": attrs.get("Symbol", ""),
                "device": attrs.get("Device", ""),
                "value": attrs.get("Value", attrs.get("Name", "")),
                "x": pl.get("x"),
                "y": pl.get("y"),
                "rotation": pl.get("rotation"),
                "line": c.line,
            }
        segs = _wire_geometry(d)
        wire_pages[page] = {
            "segments": segs,
            "count": len(segs),
            "hash": _geometry_hash(segs),
            "doc_uuid": d.uuid,
        }
    return {"components": comps, "wire_pages": wire_pages, "duplicate_designators": sorted(dup_designators)}


def _public_comp(c: dict[str, Any]) -> dict[str, Any]:
    return {k: c.get(k) for k in ("designator", "id", "page", "symbol", "device", "value", "x", "y", "rotation")}


def diff_projects(old: Project, new: Project) -> dict[str, Any]:
    a = _snapshot(old)
    b = _snapshot(new)
    ac, bc = a["components"], b["components"]
    added = [bc[k] for k in sorted(set(bc) - set(ac))]
    removed = [ac[k] for k in sorted(set(ac) - set(bc))]
    changed = []
    for k in sorted(set(ac) & set(bc)):
        ca, cb = ac[k], bc[k]
        fields = {}
        for field in ("symbol", "device", "value", "x", "y", "rotation", "designator"):
            if ca.get(field) != cb.get(field):
                fields[field] = [ca.get(field), cb.get(field)]
        if fields:
            changed.append({"key": k, "designator": cb.get("designator") or ca.get("designator"), "changes": fields, "page": cb.get("page")})
    wire_changes = []
    for page in sorted(set(a["wire_pages"]) | set(b["wire_pages"])):
        pa, pb = a["wire_pages"].get(page), b["wire_pages"].get(page)
        if pa is None:
            wire_changes.append({"page": page, "kind": "added", "added_segments": pb["count"], "removed_segments": 0})
        elif pb is None:
            wire_changes.append({"page": page, "kind": "removed", "added_segments": 0, "removed_segments": pa["count"]})
        elif pa["hash"] != pb["hash"]:
            sa, sb = set(pa["segments"]), set(pb["segments"])
            wire_changes.append({
                "page": page,
                "kind": "changed",
                "added_segments": len(sb - sa),
                "removed_segments": len(sa - sb),
                "added": sorted(sb - sa),
                "removed": sorted(sa - sb),
            })
    return {
        "old": str(old.root),
        "new": str(new.root),
        "summary": {
            "components_added": len(added),
            "components_removed": len(removed),
            "components_changed": len(changed),
            "wire_pages_changed": len(wire_changes),
        },
        "added_components": [_public_comp(c) for c in added],
        "removed_components": [_public_comp(c) for c in removed],
        "changed_components": changed,
        "wire_changes": wire_changes,
    }


def render_diff_text(d: dict[str, Any]) -> str:
    s = d["summary"]
    lines = [
        "EPRJ Doctor diff",
        f"old: {d['old']}",
        f"new: {d['new']}",
        f"components: +{s['components_added']} -{s['components_removed']} ~{s['components_changed']}; wire pages changed: {s['wire_pages_changed']}",
    ]
    for c in d["added_components"]:
        lines.append(f"+ {c.get('designator') or c.get('id')} ({c.get('page')}) symbol={c.get('symbol')} device={c.get('device')}")
    for c in d["removed_components"]:
        lines.append(f"- {c.get('designator') or c.get('id')} ({c.get('page')})")
    for c in d["changed_components"]:
        lines.append(f"~ {c.get('designator') or c.get('key')}: {c.get('changes')}")
    for w in d["wire_changes"]:
        lines.append(f"WIRE {w['page']} {w['kind']}: +{w['added_segments']} -{w['removed_segments']} segments")
    return "\n".join(lines) + "\n"
