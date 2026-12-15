"""Reproducible test cases for EPRJ Doctor.

Run with:  python -m unittest discover -s tests -v

Case 1  official eprj3 example -> clean.
Case 2  duplicate designator   -> EPRJ006.
Case 3  deleted WIRE group     -> EPRJ003.
Case 4  corrupted line         -> EPRJ001.
Case 5  semantic diff          -> added/removed component + wire change.
Case 6  OpenAI-compatible LLM call shape -> validated against a local mock.
"""

from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eprj_doctor import cli  # noqa: E402
from eprj_doctor.diff import diff_projects  # noqa: E402
from eprj_doctor.explain import build_messages, explain_report  # noqa: E402
from eprj_doctor.official import find_cli, validate_project  # noqa: E402
from eprj_doctor.parser import load_project  # noqa: E402
from eprj_doctor.rules import check_project  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "official-example"
P1_REL = "sch/Schematic1/P1.esch2"


class TempProject:
    """A copy of the fixture that tests may mutate."""

    def __init__(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "proj"
        shutil.copytree(FIXTURE, self.root)

    def close(self) -> None:
        self.tmp.cleanup()

    def path(self, rel: str) -> Path:
        return self.root / rel

    def max_ticket(self, rel: str) -> int:
        project = load_project(self.root)
        docs = [d for d in project.documents if d.file == rel]
        return max((r.ticket or 0 for d in docs for r in d.records), default=0)

    def append(self, rel: str, outer: dict, payload) -> None:
        line = json.dumps(outer, ensure_ascii=False, separators=(",", ":"))
        line += "||" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "|\n"
        with open(self.path(rel), "rb") as fh:
            data = fh.read()
        prefix = b"" if data.endswith(b"\n") else b"\n"
        with open(self.path(rel), "ab") as fh:
            fh.write(prefix + line.encode("utf-8"))

    def find(self, rel: str, doc_type: str = "SCH_PAGE"):
        project = load_project(self.root)
        return next(d for d in project.documents if d.file == rel and d.doc_type == doc_type)


def _designator_attr(doc, value: str):
    for rec in doc.effective.values():
        if rec.type == "ATTR" and isinstance(rec.payload, dict) and rec.payload.get("key") == "Designator" and rec.payload.get("value") == value:
            return rec
    raise AssertionError(f"designator attr {value} not found")


class CheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tp = TempProject()

    def tearDown(self) -> None:
        self.tp.close()

    def test_case1_official_example_is_clean(self) -> None:
        project = load_project(FIXTURE)
        findings = check_project(project)
        self.assertEqual(findings, [])
        # 24 schematic components? count actual: 21 reported earlier. Check basics.
        self.assertEqual(len(project.files), 7)
        self.assertEqual(len(project.documents), 69)
        self.assertEqual(len(project.documents_of("SCH_PAGE")), 3)

    def test_case2_duplicate_designator(self) -> None:
        doc = self.tp.find(P1_REL)
        rec = _designator_attr(doc, "R2")
        payload = dict(rec.payload)
        payload["value"] = "R1"
        self.tp.append(P1_REL, {"type": "ATTR", "id": rec.id, "ticket": self.tp.max_ticket(P1_REL) + 1}, payload)
        findings = check_project(load_project(self.tp.root))
        dup = [f for f in findings if f.code == "EPRJ006"]
        self.assertEqual(len(dup), 1)
        self.assertIn("R1", dup[0].message)
        self.assertEqual(dup[0].severity, "error")

    def test_case3_deleted_wire_group(self) -> None:
        doc = self.tp.find(P1_REL)
        wire = next(r for r in doc.effective.values() if r.type == "WIRE")
        self.tp.append(P1_REL, {"type": "WIRE", "id": wire.id, "ticket": self.tp.max_ticket(P1_REL) + 1}, "")
        findings = check_project(load_project(self.tp.root))
        dangling = [f for f in findings if f.code == "EPRJ003"]
        self.assertGreaterEqual(len(dangling), 1)
        self.assertTrue(any(wire.id in f.message for f in dangling))

    def test_case4_corrupted_line(self) -> None:
        with open(self.tp.path(P1_REL), "a", encoding="utf-8") as fh:
            fh.write("this is not a valid record\n")
        findings = check_project(load_project(self.tp.root))
        self.assertTrue(any(f.code == "EPRJ001" and f.severity == "error" for f in findings))

    def test_case5_semantic_diff(self) -> None:
        doc = self.tp.find(P1_REL)
        rec = _designator_attr(doc, "R2")
        payload = dict(rec.payload)
        payload["value"] = "R2X"
        self.tp.append(P1_REL, {"type": "ATTR", "id": rec.id, "ticket": self.tp.max_ticket(P1_REL) + 1}, payload)
        # Move the first wire segment: edit one LINE record via a new ticket.
        line = next(r for r in doc.effective.values() if r.type == "LINE")
        lpayload = dict(line.payload)
        lpayload["endX"] = lpayload.get("endX", 0) + 10
        self.tp.append(P1_REL, {"type": "LINE", "id": line.id, "ticket": self.tp.max_ticket(P1_REL) + 2}, lpayload)

        d = diff_projects(load_project(FIXTURE), load_project(self.tp.root))
        self.assertEqual(d["summary"]["components_added"], 1)
        self.assertEqual(d["summary"]["components_removed"], 1)
        self.assertEqual(d["added_components"][0]["designator"], "R2X")
        self.assertEqual(d["removed_components"][0]["designator"], "R2")
        self.assertEqual(d["summary"]["wire_pages_changed"], 1)
        self.assertGreater(d["wire_changes"][0]["added_segments"], 0)

    def test_cli_json_and_exit_codes(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["check", str(FIXTURE), "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["summary"], {"error": 0, "warning": 0, "info": 0})

        with open(self.tp.path(P1_REL), "a", encoding="utf-8") as fh:
            fh.write("broken\n")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["check", str(self.tp.root), "--json"])
        self.assertEqual(rc, 1)
        self.assertGreater(json.loads(buf.getvalue())["summary"]["error"], 0)


class ExplainShapeTests(unittest.TestCase):
    def test_messages_contain_findings(self) -> None:
        report = {"project": "demo", "summary": {"error": 1}, "stats": {}, "findings": [{"code": "EPRJ006"}]}
        msgs = build_messages(report)
        self.assertEqual(msgs[0]["role"], "system")
        self.assertIn("EPRJ006", msgs[1]["content"])

    def test_openai_compatible_request_shape(self) -> None:
        seen = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                seen["path"] = self.path
                seen["auth"] = self.headers.get("Authorization")
                n = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(n).decode("utf-8"))
                seen["model"] = body.get("model")
                payload = {"choices": [{"message": {"role": "assistant", "content": "MOCK_EXPLANATION"}}]}
                raw = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *args):  # silence
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            port = srv.server_address[1]
            text = explain_report(
                {"project": "demo", "summary": {}, "findings": []},
                api_key="test-token",
                model="deepseek-chat",
                base_url=f"http://127.0.0.1:{port}",
                timeout=10,
            )
            self.assertEqual(text, "MOCK_EXPLANATION")
            self.assertEqual(seen["path"], "/chat/completions")
            self.assertEqual(seen["auth"], "Bearer test-token")
            self.assertEqual(seen["model"], "deepseek-chat")
        finally:
            srv.shutdown()
            srv.server_close()


@unittest.skipUnless(find_cli(), "lceda-pro / easyeda-pro CLI is not installed on this host")
class OfficialValidationTests(unittest.TestCase):
    def test_official_format_validate_bridge(self) -> None:
        project = load_project(FIXTURE)
        v = validate_project(project)
        self.assertTrue(v["available"])
        self.assertEqual(v["files"], len(project.files))
        self.assertIn("problems", v)
        self.assertIsInstance(v["summary"]["error"], int)
        # The public example is accepted by our semantic rules but has legacy
        # schema gaps under the official validator: the bridge must surface
        # them instead of hiding them.
        self.assertTrue(v["problems"])
        self.assertTrue(all("file" in p and "line" in p for p in v["problems"]))

    def test_cli_official_flag_attaches_report(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["check", str(FIXTURE), "--official", "--official-lenient", "--json"])
        self.assertEqual(rc, 1)
        data = json.loads(buf.getvalue())
        self.assertIn("official_validation", data)
        self.assertTrue(data["official_validation"]["available"])


if __name__ == "__main__":
    unittest.main()
