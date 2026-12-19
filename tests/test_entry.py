"""Exercise first-run guidance and error recovery through the public CLI."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args, encoding="utf-8"):
    return subprocess.run(
        [sys.executable, "-B", "-m", "windowproof", *map(str, args)],
        cwd=ROOT, env=dict(os.environ, PYTHONIOENCODING=encoding),
        capture_output=True, encoding="utf-8", timeout=20,
    )


class EntryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "sample files"
        self.folder.mkdir()
        self.plan = self.folder / "manifest.json"
        self.csv = self.folder / "events.csv"
        self.html = self.folder / "audit.html"
        self.csv.write_text("id,time\n001,2025-11-02T00:00Z\n", encoding="utf-8")
        window = {"start": "2025-11-02T00:00Z", "end": "2025-11-02T04:00Z"}
        self.data = {
            "version": 1, "timezone": "UTC", "id_column": "id", "time_column": "time",
            "target": window, "batches": [dict(window, name="A", file="events.csv")],
        }
        self.write_plan()

    def write_plan(self):
        self.plan.write_text(json.dumps(self.data), encoding="utf-8")

    def invalid(self, *args, **kwargs):
        run = run_cli(*args, **kwargs)
        self.assertEqual(run.returncode, 2, run)
        self.assertEqual(run.stdout, "")
        self.assertNotIn("Traceback", run.stderr)
        self.assertNotIn(str(self.folder), run.stderr)
        return run.stderr

    def test_first_run_shows_a_working_command(self):
        message = self.invalid()
        self.assertIn("python3 -m windowproof examples/clean.json", message)
        self.assertIn("--help", message)
        self.assertIn("--lang zh", message)
        self.assertIn("清单", self.invalid("--lang", "zh"))

    def test_help_in_either_argument_order(self):
        for flags in (("--lang", "zh", "--help"), ("-h", "--lang=zh")):
            with self.subTest(flags=flags):
                run = run_cli(*flags)
                self.assertEqual(run.returncode, 0, run)
                self.assertEqual(run.stderr, "")
                for text in ("清单", "复核", "--json", "--html", "examples/clean.json"):
                    self.assertIn(text, run.stdout)
                self.assertNotIn("optional arguments", run.stdout)

    def test_usage_errors_show_how_to_fix_the_arguments(self):
        message = self.invalid(self.plan, "--lang", "zh", "--html")
        self.assertIn("--html", message)
        self.assertIn(".html", message)
        self.assertIn("文件", message)
        self.assertIn("--help", self.invalid(self.plan, "--jsn"))
        self.assertIn("en", self.invalid(self.plan, "--lang", "fr"))

    def test_manifest_directory_suffix_does_not_publish_a_report(self):
        for suffix in {"/", "/.", os.sep, os.sep + "."}:
            with self.subTest(suffix=suffix):
                message = self.invalid(str(self.plan) + suffix, "--html", self.html, "--json")
                self.assertEqual(json.loads(message)["status"], "invalid")
                self.assertFalse(self.html.exists())

    @unittest.skipUnless(os.name == "posix", "requires directory search permissions")
    def test_inaccessible_input_directory_is_not_a_missing_path(self):
        folder = self.folder / "导出 文件"
        folder.mkdir()
        (folder / self.csv.name).write_bytes(self.csv.read_bytes())
        nested_plan = folder / self.plan.name
        nested_plan.write_bytes(self.plan.read_bytes())
        self.data["batches"][0]["file"] = f"{folder.name}/{self.csv.name}"
        self.write_plan()
        for plan, field in ((nested_plan, "manifest"), (self.plan, "batches[0].file")):
            with self.subTest(field=field):
                mode = folder.stat().st_mode
                folder.chmod(0)
                try:
                    if os.access(folder, os.X_OK):
                        self.skipTest("user can bypass directory permissions")
                    message = self.invalid(plan, "--lang", "zh", "--html", self.html)
                    error = json.loads(self.invalid(plan, "--json", "--html", self.html))
                    self.assertFalse(self.html.exists())
                    self.assertIn("权限", message)
                    self.assertIn("目录", message)
                    self.assertIn(field, error["error"])
                    self.assertIn("permission", error["error"])
                    self.assertNotIn(folder.name, message + error["error"])
                finally:
                    folder.chmod(mode)
                self.assertEqual(run_cli(plan).returncode, 0)

    def test_missing_inputs_still_point_to_the_path(self):
        self.csv.unlink()
        self.assertIn("relative path", self.invalid(self.plan))
        self.plan.unlink()
        self.assertIn("regular file", self.invalid(self.plan))

    def test_manifest_guidance_and_json_language(self):
        self.plan.write_text('{\n"target": }', encoding="utf-8")
        message = self.invalid(self.plan, "--lang", "zh")
        for text in ("JSON", "第 2 行", "第 11 列"):
            self.assertIn(text, message)
        en = json.loads(self.invalid(self.plan, "--json"))
        zh = json.loads(self.invalid(self.plan, "--json", "--lang", "zh"))
        self.assertEqual(en, zh)
        self.assertEqual(en["status"], "invalid")
        self.assertIn("line 2", en["error"])

    def test_find_the_file_relative_to_the_manifest(self):
        self.data["batches"][0]["file"] = "absent.csv"
        self.write_plan()
        message = self.invalid(self.plan, "--lang", "zh")
        self.assertIn("batches[0].file", message)
        self.assertIn("清单", message)
        self.assertNotIn("absent.csv", message)

    def test_csv_errors_point_to_columns_and_lines(self):
        self.csv.write_text("id,wrong\nPRIVATE,0\n", encoding="utf-8")
        message = self.invalid(self.plan, "--lang", "zh")
        for text in ("A", "表头", "id_column", "time_column"):
            self.assertIn(text, message)
        self.csv.write_text("id,time\nPRIVATE\n", encoding="utf-8")
        message = self.invalid(self.plan, "--lang", "zh")
        self.assertIn("第 2 行", message)
        self.assertIn("列数", message)
        self.assertNotIn("PRIVATE", message)

    def test_time_zone_guidance(self):
        self.data.update(timezone="Unknown/Example")
        self.write_plan()
        message = self.invalid(self.plan, "--lang", "zh")
        self.assertIn("manifest.timezone", message)
        self.assertIn("时区", message)
        self.assertIn("tzdata", message)
        self.data.update(timezone="America/New_York")
        self.data["target"]["start"] = "2025-11-02T01:30"
        self.write_plan()
        message = self.invalid(self.plan, "--lang", "zh")
        self.assertIn("target.start", message)
        self.assertIn("偏移", message)

    def test_directory_suffix_never_becomes_a_file(self):
        for suffix in ("/", "/."):
            with self.subTest(suffix=suffix):
                self.assertIn(".html", self.invalid(self.plan, "--html", str(self.html) + suffix))
                self.assertFalse(self.html.exists())

    def test_html_errors_precede_the_input_scan(self):
        self.plan.unlink()
        self.html.write_bytes(b"original")
        message = self.invalid(self.plan, "--html", self.html, "--lang", "zh")
        self.assertIn("已存在", message)
        self.assertEqual(self.html.read_bytes(), b"original")
        self.assertIn(".html", self.invalid(self.plan, "--html", self.csv))
        message = self.invalid(self.plan, "--lang", "zh", "--html", self.folder / "missing/a.html")
        self.assertIn("目录", message)

    @unittest.skipIf(os.name == "nt", "symlink permissions vary on Windows")
    def test_dangling_link_reserves_the_output_name(self):
        self.plan.unlink()
        self.html.symlink_to(self.plan)
        self.assertIn("exists", self.invalid(self.plan, "--html", self.html))
        self.assertTrue(self.html.is_symlink())
        self.assertFalse(self.plan.exists())

    def test_redirected_legacy_streams_support_help_errors_and_reports(self):
        run = run_cli("--lang", "zh", "--help", encoding="ascii")
        self.assertEqual(run.returncode, 0, run)
        self.assertIn("清单", run.stdout)
        run = run_cli(self.plan, "--lang", "zh", "--html", self.html, encoding="cp1252")
        self.assertEqual(run.returncode, 0, run)
        self.assertIn("通过", run.stdout)
        self.assertIn("通过", self.html.read_text(encoding="utf-8"))
        self.assertIn("已存在", self.invalid(self.plan, "--lang", "zh", "--html", self.html,
                                         encoding="ascii"))


if __name__ == "__main__":
    unittest.main()
