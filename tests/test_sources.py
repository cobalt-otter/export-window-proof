"""Damaged and changing CSVs must not silently produce a reassuring result."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from windowproof import audit
from windowproof.plan import Invalid, load_plan

ROOT = Path(__file__).resolve().parents[1]


class SourceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.csv = root / "part.csv"
        self.manifest = root / "plan.json"
        self.html = root / "audit.html"
        span = {"start": "2026-01-01T00:00", "end": "2026-01-01T01:00"}
        self.manifest.write_text(json.dumps({
            "version": 1, "timezone": "UTC", "id_column": "key", "time_column": "at",
            "target": span, "batches": [{"name": "first", "file": "part.csv", **span}]
        }), encoding="utf-8")
        self.start = b"key,at,payload\r\n" + b"a,2026-01-01T00:00,note\r\n" * 40

    def test_damaged_records_report_the_problem_and_physical_line(self):
        for record, hint, line in [
            (b"x,2026-01-01T00:01,\xff\n", "UTF-8", 42),
            (b'x,2026-01-01T00:01,"first line\nsecond \xff"\n', "UTF-8", 43),
            (b"x,2026-01-01T00:01,\x00\n", "NUL", 42),
            (b'x,2026-01-01T00:01,"unterminated\n', "quot", 42),
            (b"x,2026-01-01T00:01," + b"x" * 150000, "field size", 42),
        ]:
            with self.subTest(hint=hint, line=line):
                self.csv.write_bytes(self.start + record)
                result = subprocess.run(
                    [sys.executable, "-B", "-m", "windowproof", self.manifest,
                     "--json", "--html", self.html], cwd=ROOT, capture_output=True, timeout=20)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, b"")
                self.assertFalse(self.html.exists())
                error = json.loads(result.stderr)["error"]
                self.assertIn("first", error)
                self.assertIn(f"line {line}", error)
                self.assertIn(hint.lower(), error.lower())
                self.assertNotIn("payload", error)

    def test_change_during_scan_invalidates_results(self):
        self.csv.write_bytes(b"key,at\n1,2026-01-01T00:01\n")
        plan = load_plan(self.manifest)
        scan = audit.scan

        def scan_then_change(*args):
            result = scan(*args)
            with self.csv.open("ab") as stream:
                stream.write(b"1,2026-01-01T00:02\n")
            return result

        with patch.object(audit, "scan", scan_then_change):
            with self.assertRaisesRegex(Invalid, "changed"):
                audit.audit(plan)
