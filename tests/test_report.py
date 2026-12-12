"""Check the two human-facing report formats through the documented CLI."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HumanReport(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)

    def run_report(self, plan, lang, status=1):
        output = self.base / (lang + ".html")
        result = subprocess.run(
            [sys.executable, "-B", "-m", "windowproof", plan, "--lang", lang, "--html", output],
            cwd=ROOT, capture_output=True, timeout=20, encoding="utf-8")
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stdout, output.read_text(encoding="utf-8")

    def test_report_sections_have_accessible_local_navigation(self):
        for lang in ("zh", "en"):
            _, page = self.run_report("examples/clean.json", lang, 0)
            self.assertIn("<nav ", page)
            for key in ("coverage", "batches", "ids", "top"):
                self.assertIn(f'href="#{key}"', page)
                self.assertEqual(page.count(f'id="{key}"'), 1)
            self.assertIn("tabindex=\"0\"", page)
            self.assertIn(":focus", page)
            self.assertNotIn("<script", page)
            self.assertNotIn("://", page)

    def test_missing_intervals_in_target_zone_and_utc(self):
        for lang in ("zh", "en"):
            for view in self.run_report("examples/review.json", lang):
                for timestamp in ("02:00:00-05:00", "02:30:00-05:00", "07:00:00Z", "07:30:00Z"):
                    self.assertIn("2025-11-02T" + timestamp, view)
                self.assertIn("America/New_York", view)

    def test_gap_across_fold_uses_target_zone_even_with_utc_batch(self):
        plan = json.loads((ROOT / "examples/clean.json").read_text(encoding="utf-8"))
        plan["target"] = {"start": "2025-11-02T05:30Z", "end": "2025-11-02T07:00Z"}
        plan["batches"] = [{"name": "a", "file": "part.csv", "timezone": "UTC",
                            "start": "2025-11-02T06:30Z", "end": "2025-11-02T07:00Z"}]
        (self.base / "part.csv").write_text("event_id,occurred_at\nx,2025-11-02T06:30Z\n")
        file = self.base / "plan.json"
        file.write_text(json.dumps(plan))
        for view in self.run_report(file, "en"):
            self.assertIn("2025-11-02T01:30:00-04:00", view)
            self.assertIn("2025-11-02T01:30:00-05:00", view)

    def test_local_display_near_year_one_falls_back_to_utc(self):
        plan = json.loads((ROOT / "examples/clean.json").read_text(encoding="utf-8"))
        plan["target"]["start"] = "0001-01-01T00:00Z"
        for batch in plan["batches"]:
            name = batch["file"]
            (self.base / name).write_bytes((ROOT / "examples" / name).read_bytes())
        file = self.base / "plan.json"
        file.write_text(json.dumps(plan))
        for view in self.run_report(file, "zh"):
            self.assertIn("0001-01-01T00:00:00Z", view)
