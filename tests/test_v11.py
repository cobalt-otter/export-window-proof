"""Version 1.2 tests: bounded issue samples and exclusive JSON/segment-CSV export."""

import csv
import errno
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from windowproof.audit import ISSUE_LINES_LIMIT, audit
from windowproof.delivery import save_new_text
from windowproof.diagnostics import Invalid
from windowproof.plan import load_plan
from windowproof.report import html_report, segments_csv, text_report

ROOT = Path(__file__).resolve().parents[1]
DAY = "2025-11-02T"
HEAD = "event_id,occurred_at,station\n"


def cli(*args):
    return subprocess.run(
        [sys.executable, "-B", "-m", "windowproof", *map(str, args)],
        cwd=ROOT, env=dict(os.environ, PYTHONUTF8="1"),
        capture_output=True, encoding="utf-8", timeout=20,
    )


class ExportV11(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name) / "sample data"
        self.base.mkdir()
        self.path = self.base / "plan.json"
        self.csv = self.base / "data.csv"
        self.csv.write_text(HEAD + f"a,{DAY}00:00,x\n", encoding="utf-8")
        self.plan = {
            "version": 1, "timezone": "UTC", "id_column": "event_id", "time_column": "occurred_at",
            "target": {"start": DAY + "00:00", "end": DAY + "04:00"},
            "batches": [{"name": "A", "file": "data.csv",
                         "start": DAY + "00:00", "end": DAY + "04:00"}],
        }
        self.batch = self.plan["batches"][0]

    def write_plan(self):
        self.path.write_text(json.dumps(self.plan), encoding="utf-8-sig")

    def check_json(self, expected, *args):
        self.write_plan()
        run = cli(self.path, "--json", *args)
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        if expected == 2:
            self.assertEqual(run.stdout, "")
            error = json.loads(run.stderr)
            self.assertEqual(error["status"], "invalid")
            return error["error"]
        self.assertEqual(run.stderr, "")
        return json.loads(run.stdout)

    def assert_no_staging_files(self):
        self.assertEqual(list(self.base.glob(".windowproof-*")), [])

    def test_sample_limits_99_100_101(self):
        self.assertEqual(ISSUE_LINES_LIMIT, 100)
        for count in (99, 100, 101):
            with self.subTest(count=count):
                self.csv.write_text(HEAD + f",{DAY}00:00,x\n" * count, encoding="utf-8")
                item = self.check_json(1)["batches"][0]
                kept = min(count, 100)
                self.assertEqual(item["issues"]["missing_id"], list(range(2, kept + 2)))
                self.assertEqual(item["issue_totals"], {"missing_id": count})
                self.assertIs(item["issues_truncated"], count > 100)
        self.assert_no_staging_files()

    def test_multiple_codes_count_independently(self):
        records = []
        records.extend(f",{DAY}00:00,x" for _ in range(105))
        records.extend(f"u{len(records)},{DAY}bad,x" for _ in range(103))
        records.extend(f"o{len(records)},{DAY}05:00,x" for _ in range(7))
        records.extend(",bad,x" for _ in range(2))
        self.csv.write_text(HEAD + "\n".join(records) + "\n", encoding="utf-8")
        item = self.check_json(1)["batches"][0]
        self.assertEqual(item["issue_totals"],
                         {"missing_id": 107, "invalid_time": 105, "outside_window": 7})
        self.assertEqual(item["issues"]["missing_id"], list(range(2, 102)))
        self.assertEqual(item["issues"]["invalid_time"], list(range(107, 207)))
        self.assertEqual(item["issues"]["outside_window"], list(range(210, 217)))
        self.assertNotIn(217, item["issues"]["invalid_time"])
        self.assertNotIn(218, item["issues"]["missing_id"])
        self.assertTrue(item["issues_truncated"])
        self.assertEqual(item["status"], "review")

    def test_150_outside_rows_direct_audit_and_html_truthful(self):
        self.csv.write_text(HEAD + f"x,{DAY}05:00,note\n" * 150, encoding="utf-8")
        self.write_plan()
        result = audit(load_plan(self.path))
        item = result["batches"][0]
        self.assertEqual(result["status"], "review")
        self.assertEqual(item["status"], "review")
        self.assertEqual(item["rows"], 150)
        self.assertEqual(item["inside_rows"], 0)
        self.assertEqual(item["issue_totals"], {"outside_window": 150})
        self.assertEqual(item["issues"], {"outside_window": list(range(2, 102))})
        self.assertTrue(item["issues_truncated"])

        en_html = html_report(result, "en")
        zh_html = html_report(result, "zh")
        en_text = text_report(result, "en")
        for rendered in (en_html, en_text):
            self.assertIn("(150)", rendered)
            self.assertIn("Only the first 100 line-number samples", rendered)
            self.assertNotIn("(100)", rendered)
        self.assertIn("仅列前 100 个行号样本", zh_html)
        self.assertIn("(150)", zh_html)

        page = self.base / "audit.html"
        run = cli(self.path, "--json", "--html", page)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertEqual(json.loads(run.stdout), result)
        self.assertIn("(150)", page.read_text(encoding="utf-8"))

    def test_clean_batch_has_empty_totals_and_ok_status(self):
        item = self.check_json(0)["batches"][0]
        self.assertEqual(item["issues"], {})
        self.assertEqual(item["issue_totals"], {})
        self.assertFalse(item["issues_truncated"])
        self.assertEqual(item["status"], "ok")

    def test_dump_json_success_parses_and_matches_report(self):
        self.write_plan()
        dump = self.base / "out.json"
        run = cli(self.path, "--dump-json", dump)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stderr, "")
        self.assertTrue(run.stdout.startswith("Export window audit"))
        from_file = json.loads(dump.read_text(encoding="utf-8"))
        printed = json.loads(cli(self.path, "--json").stdout)
        self.assertEqual(from_file, printed)
        self.assertEqual(from_file["schema"], 1)
        self.assert_no_staging_files()

    def test_dump_json_rejects_existing_file_without_clobber(self):
        dump = self.base / "existing.json"
        dump.write_bytes(b"keep")
        message = self.check_json(2, "--dump-json", dump)
        self.assertIn("exists", message)
        self.assertEqual(dump.read_bytes(), b"keep")
        self.assert_no_staging_files()

    @unittest.skipIf(os.name == "nt", "symlink permissions vary on Windows")
    def test_dump_json_rejects_dangling_and_live_symlinks(self):
        real = self.base / "real.json"
        real.write_bytes(b"real")
        for name, target in (("dangling.json", self.base / "absent-target.json"),
                             ("live.json", real)):
            with self.subTest(name=name):
                link = self.base / name
                link.symlink_to(target)
                message = self.check_json(2, "--dump-json", link)
                self.assertIn("exists", message)
                self.assertTrue(link.is_symlink())
        self.assertEqual(real.read_bytes(), b"real")
        self.assertFalse((self.base / "absent-target.json").exists())

    def test_output_missing_parent_and_wrong_suffix_errors(self):
        cases = [
            ("--dump-json", str(self.base / "wrong.txt"), ".json"),
            ("--dump-json", str(self.base / "out.json" / ".html"), ".json"),
            ("--dump-json", str(self.base / "missing" / "out.json"), "directory"),
            ("--segments-csv", str(self.base / "wrong.txt"), ".csv"),
            ("--segments-csv", str(self.base / "missing" / "out.csv"), "directory"),
        ]
        for flag, value, hint in cases:
            with self.subTest(flag=flag, value=value):
                run = cli(self.path, flag, value)
                self.assertEqual(run.returncode, 2)
                self.assertEqual(run.stdout, "")
                self.assertIn(hint, run.stderr)
        self.assertFalse((self.base / "missing").exists())
        self.assert_no_staging_files()

    def test_missing_option_values_get_dedicated_extension_diagnostics(self):
        for flag, hint in (("--dump-json", ".json"), ("--segments-csv", ".csv")):
            with self.subTest(flag=flag):
                run = cli(self.path, flag)
                self.assertEqual(run.returncode, 2)
                self.assertIn(hint, run.stderr)

    def test_dump_json_combines_with_json_html_and_review_exit(self):
        for expected, extra_row in ((0, ""), (1, f"b,{DAY}06:00,x\n")):
            with self.subTest(expected=expected):
                self.csv.write_text(HEAD + f"a,{DAY}00:00,x\n" + extra_row, encoding="utf-8")
                self.write_plan()
                baseline = cli(self.path, "--json")
                self.assertEqual(baseline.returncode, expected, baseline.stderr)
                dump = self.base / f"out-{expected}.json"
                page = self.base / f"out-{expected}.html"
                run = cli(self.path, "--json", "--html", page, "--dump-json", dump)
                self.assertEqual(run.returncode, expected, run.stderr)
                self.assertEqual(run.stderr, "")
                self.assertEqual(run.stdout, baseline.stdout)
                self.assertEqual(json.loads(dump.read_text(encoding="utf-8")),
                                 json.loads(baseline.stdout))
                self.assertTrue(page.exists())

    def test_preflight_all_paths_avoids_cross_output_residue(self):
        existing_html = self.base / "keep.html"
        existing_html.write_bytes(b"html")
        message = self.check_json(
            2, "--html", existing_html,
            "--dump-json", self.base / "never.json",
            "--segments-csv", self.base / "never.csv")
        self.assertIn("html", message.lower())
        self.assertFalse((self.base / "never.json").exists())
        self.assertFalse((self.base / "never.csv").exists())

        existing_json = self.base / "keep.json"
        existing_json.write_bytes(b"json")
        html = self.base / "not-published.html"
        csv_out = self.base / "not-published.csv"
        message = self.check_json(
            2, "--html", html, "--dump-json", existing_json, "--segments-csv", csv_out)
        self.assertIn("exists", message)
        self.assertFalse(html.exists())
        self.assertFalse(csv_out.exists())

        existing_csv = self.base / "keep.csv"
        existing_csv.write_bytes(b"csv")
        html2 = self.base / "not-published-2.html"
        json2 = self.base / "not-published-2.json"
        run = cli(self.path, "--html", html2, "--dump-json", json2,
                  "--segments-csv", existing_csv)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, "")
        self.assertFalse(html2.exists())
        self.assertFalse(json2.exists())
        self.assertEqual(existing_csv.read_bytes(), b"csv")

    def test_preflight_runs_before_manifest_scan(self):
        existing = self.base / "already.json"
        existing.write_text("{}", encoding="utf-8")
        run = cli(self.base / "does-not-exist.json", "--dump-json", existing)
        self.assertEqual(run.returncode, 2)
        self.assertIn("exists", run.stderr)
        self.assertNotIn("regular file", run.stderr)

    def test_segments_csv_content_bom_and_schema(self):
        self.write_plan()
        out = self.base / "segments.csv"
        run = cli(self.path, "--json", "--segments-csv", out)
        self.assertEqual(run.returncode, 0, run.stderr)
        report = json.loads(run.stdout)
        raw = out.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        self.assertEqual(rows[0], ["start", "end", "duration_us", "kind", "batches"])
        expected = [
            [part["start"], part["end"], str(part["duration_us"]),
             part["kind"], "|".join(part["batches"])]
            for part in report["coverage"]["segments"]
        ]
        self.assertEqual(rows[1:], expected)
        self.assert_no_staging_files()

    def test_segments_csv_multiple_batches_and_kinds(self):
        self.batch["end"] = DAY + "02:00"
        self.plan["batches"].append({
            "name": "B", "file": "b.csv", "start": DAY + "01:00", "end": DAY + "04:00",
        })
        (self.base / "b.csv").write_text("event_id,occurred_at\nb,2025-11-02T01:30\n", encoding="utf-8")
        out = self.base / "segments.csv"
        report = self.check_json(1, "--segments-csv", out)
        rows = list(csv.DictReader(io.StringIO(out.read_text(encoding="utf-8-sig"))))
        self.assertEqual(len(rows), len(report["coverage"]["segments"]))
        overlap = [r for r in rows if r["kind"] == "overlap"]
        self.assertEqual(len(overlap), 1)
        self.assertEqual(overlap[0]["batches"], "A|B")
        self.assertTrue(all(r["kind"] in ("single", "overlap", "gap") for r in rows))

    def test_segments_csv_formula_injection_with_valid_label_and_writer(self):
        self.batch["name"] = "=danger"
        out = self.base / "injection.csv"
        self.check_json(0, "--segments-csv", out)
        rows = list(csv.reader(io.StringIO(out.read_text(encoding="utf-8-sig"))))
        self.assertEqual(rows[1][4], "'=danger")

        synthetic = {"coverage": {"segments": [
            {"start": "s", "end": "e", "duration_us": 1, "kind": "gap", "batches": ["@cmd"]},
            {"start": "s", "end": "e", "duration_us": 1, "kind": "gap", "batches": [" +cmd"]},
            {"start": "s", "end": "e", "duration_us": 1, "kind": "gap", "batches": ["-cmd"]},
        ]}}
        safe_rows = list(csv.reader(io.StringIO(segments_csv(synthetic))))[1:]
        for row in safe_rows:
            cell = row[4]
            self.assertTrue(cell.startswith("'"))
            self.assertFalse(cell.lstrip(" ").startswith(("=", "+", "-", "@")))

    def test_segments_csv_rejects_existing_file(self):
        out = self.base / "existing.csv"
        out.write_bytes(b"old")
        message = self.check_json(2, "--segments-csv", out)
        self.assertIn("exists", message)
        self.assertEqual(out.read_bytes(), b"old")

    def test_default_stdout_and_exit_codes_unchanged_with_all_outputs(self):
        for expected, extra_row in ((0, ""), (1, f"b,{DAY}07:00,x\n")):
            with self.subTest(expected=expected):
                self.csv.write_text(HEAD + f"a,{DAY}00:00,x\n" + extra_row, encoding="utf-8")
                self.write_plan()
                for json_flag in (False, True):
                    with self.subTest(json_flag=json_flag):
                        prefix = ("--json",) if json_flag else ()
                        base_run = cli(self.path, *prefix)
                        n = int(expected * 2 + json_flag)
                        combined = cli(
                            self.path, *prefix,
                            "--html", self.base / f"combo-{n}.html",
                            "--dump-json", self.base / f"combo-{n}.json",
                            "--segments-csv", self.base / f"combo-{n}.csv",
                        )
                        self.assertEqual(base_run.returncode, expected)
                        self.assertEqual(combined.returncode, expected, combined.stderr)
                        self.assertEqual(combined.stdout, base_run.stdout)
                        self.assertEqual(combined.stderr, base_run.stderr)

    def test_cli_writer_hardlink_unsupported_uses_dedicated_codes(self):
        with patch("windowproof.delivery.os.link",
                   side_effect=OSError(errno.ENOTSUP, "unsupported")):
            with self.assertRaises(Invalid) as ctx:
                save_new_text(self.base / "x.json", "{}", encoding="utf-8",
                              unsupported_code="json_unsupported")
        self.assertEqual(ctx.exception.code, "json_unsupported")
        self.assert_no_staging_files()

    def test_writer_failure_before_link_leaves_no_target_or_temp_file(self):
        target = self.base / "never.json"
        with patch("windowproof.delivery.os.fsync", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                save_new_text(target, "partial", encoding="utf-8", unsupported_code="json_unsupported")
        self.assertFalse(target.exists())
        self.assertFalse(target.exists())
        self.assertEqual(list(self.base.glob(".windowproof-*")), [])

    def test_help_documents_both_new_flags_in_both_languages(self):
        for lang in ("en", "zh"):
            run = cli("--lang", lang, "--help")
            self.assertEqual(run.returncode, 0)
            self.assertIn("--dump-json", run.stdout)
            self.assertIn("--segments-csv", run.stdout)


if __name__ == "__main__":
    unittest.main()
