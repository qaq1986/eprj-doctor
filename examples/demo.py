#!/usr/bin/env python3
"""Run a small, honest end-to-end demo of EPRJ Doctor on the public sample.

Usage: python examples/demo.py

All mutations happen on temporary copies of the checked-in official
example; the fixture itself is never changed.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eprj_doctor.diff import diff_projects, render_diff_text  # noqa: E402
from eprj_doctor.parser import load_project  # noqa: E402
from eprj_doctor.report import build_report, render_text  # noqa: E402
from eprj_doctor.rules import check_project  # noqa: E402

P1 = "sch/Schematic1/P1.esch2"


def mutate_designator(root: Path, old: str, new: str) -> None:
    doc = next(d for d in load_project(root).documents if d.file == P1 and d.doc_type == "SCH_PAGE")
    rec = next(r for r in doc.effective.values() if r.type == "ATTR" and isinstance(r.payload, dict)
               and r.payload.get("key") == "Designator" and r.payload.get("value") == old)
    payload = dict(rec.payload)
    payload["value"] = new
    max_t = max((r.ticket or 0 for r in doc.records), default=0)
    row = json.dumps({"type": "ATTR", "id": rec.id, "ticket": max_t + 1}) + "||" + json.dumps(payload, ensure_ascii=False) + "|"
    p1 = root / P1
    with open(p1, "a", encoding="utf-8", newline="\n") as fh:
        if not p1.read_text(encoding="utf-8").endswith("\n"):
            fh.write("\n")
        fh.write(row + "\n")


def main() -> int:
    fixture = ROOT / "tests" / "fixtures" / "official-example"
    print("=" * 72)
    print("1) Healthy official eprj3 example")
    print("=" * 72)
    project = load_project(fixture)
    report = build_report(project, check_project(project))
    print(render_text(report), end="")

    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp) / "bad"
        shutil.copytree(fixture, bad)
        mutate_designator(bad, "R2", "R1")
        print()
        print("=" * 72)
        print("2) Same project after one edit: R2 → R1 (duplicate designator)")
        print("=" * 72)
        changed = build_report(load_project(bad), check_project(load_project(bad)))
        print(render_text(changed), end="")

        newer = Path(tmp) / "newer"
        shutil.copytree(fixture, newer)
        mutate_designator(newer, "R2", "R2X")
        print()
        print("=" * 72)
        print("3) Semantic diff: R2 → R2X")
        print("=" * 72)
        d = diff_projects(load_project(fixture), load_project(newer))
        print(render_diff_text(d), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
