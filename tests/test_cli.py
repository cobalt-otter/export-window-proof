"""Run the actual source entry point on synthetic inputs. No network or mocks."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DAY = "2025-11-02T"
HEAD = "event_id,occurred_at,station\n"


def cli(*args, no_database=False):
    opts = ["-B"]
    env = dict(os.environ, PYTHONUTF8="1")
    if no_database:
        opts.append("-S")
        env["PYTHONTZPATH"] = ""
    return subprocess.run([sys.executable, *opts, "-m", "windowproof", *map(str, args)],
                          cwd=ROOT, env=env, capture_output=True, encoding="utf-8", timeout=20)


class AuditCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name) / "sample data"
        self.base.mkdir()
        self.path = self.base / "plan.json"
        self.csv = self.base / "data.csv"
        self.html = self.base / "report.html"
        self.csv.write_text(HEAD + "a,2025-11-02T00:00,x\n", encoding="utf-8")
        self.plan = {
            "version": 1, "timezone": "UTC", "id_column": "event_id", "time_column": "occurred_at",
            "target": {"start": DAY + "00:00", "end": DAY + "04:00"},
            "batches": [{"name": "A", "file": "data.csv",
                         "start": DAY + "00:00", "end": DAY + "04:00"}],
        }
        self.batch = self.plan["batches"][0]

    def check(self, expected, *args, no_database=False):
        self.path.write_text(json.dumps(self.plan), encoding="utf-8-sig")
        run = cli(self.path, "--json", *args, no_database=no_database)
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        if expected == 2:
            self.assertEqual(run.stdout, "")
            error = json.loads(run.stderr)
            self.assertEqual(error["status"], "invalid")
            return error["error"]
        self.assertEqual(run.stderr, "")
        report = json.loads(run.stdout)
        self.assertEqual(report["status"], ("ok", "review")[expected])
        self.assertEqual(report["source_completeness"], "unknown")
        return report

    def test_shipped_clean_example(self):
        run = cli("examples/clean.json", "--json")
        self.assertEqual(run.returncode, 0, run.stderr)
        data = json.loads(run.stdout)
        self.assertEqual(data["coverage"]["single_us"], 5 * 3600_000_000)
        self.assertEqual(data["ids"]["distinct_ids"], 7)
        self.assertEqual([b["inside_rows"] for b in data["batches"]], [2, 3, 2])

    def test_shipped_review_example(self):
        run = cli("examples/review.json", "--json", "--lang", "zh", "--html", self.html)
        self.assertEqual(run.returncode, 1, run.stderr)
        data = json.loads(run.stdout)
        cov = data["coverage"]
        self.assertEqual(cov["overlap_us"], cov["gap_us"])
        self.assertEqual(cov["gap_us"], 1800_000_000)
        self.assertEqual(cov["segments"][1]["batches"], ["A", "B"])
        self.assertEqual(cov["segments"][3]["start"], DAY + "07:00:00Z")
        self.assertEqual(data["batches"][1]["issues"], {"ambiguous_time": [3], "outside_window": [4]})
        self.assertEqual(data["ids"]["groups"], [{"A": [3], "B": [2]}])
        page = self.html.read_text(encoding="utf-8")
        self.assertIn("需复核", page)
        self.assertIn("A 行号 3", page)
        self.assertIn("B 行号 2", page)
        self.assertIn("05:30:00Z", page)
        self.assertIn("07:30:00Z", page)

    def test_terminal_and_help(self):
        for lang, phrase in (("zh", "分批导出核对"), ("en", "Export window audit")):
            run = cli("examples/review.json", "--lang", lang)
            self.assertEqual(run.returncode, 1)
            self.assertIn(phrase, run.stdout)
            self.assertIn("00:30:00", run.stdout)
        self.assertIn("--json", cli("--help").stdout)
        self.assertIn("1.1.0", cli("--version").stdout)
        self.assertEqual(cli("--bad-option").returncode, 2)

    def test_boundary_precision_and_no_cadence_guessing(self):
        self.csv.write_text(HEAD + "01,2025-11-02T00:00,x\n1,2025-11-02T03:59:59.999999,y\n")
        data = self.check(0)
        self.assertEqual(data["ids"]["distinct_ids"], 2)
        self.assertEqual(data["coverage"]["gap_us"], 0)
        with self.csv.open("a") as f:
            f.write("1 ,2025-11-02T04:00:00.0Z,z\nA,2025-11-01T23:59:59.999999Z,z\n")
        data = self.check(1)
        self.assertEqual(data["batches"][0]["issues"], {"outside_window": [4, 5]})
        self.assertEqual(data["ids"]["repeated_ids"], 0)

    def test_header_only_triggers_review_and_preserves_window(self):
        self.csv.write_text(HEAD)
        data = self.check(1)
        self.assertEqual(data["coverage"]["gap_us"], 0)
        self.assertEqual(data["batches"][0]["rows"], 0)
        self.assertIsNone(data["batches"][0]["observed_min"])

    def test_gaps_at_both_edges_even_if_no_batch_issue(self):
        self.plan["target"] = {"start": "2025-11-01T23:00Z", "end": DAY + "04:00:00.000001Z"}
        data = self.check(1)
        self.assertEqual(data["coverage"]["gap_us"], 3600_000_001)
        self.assertEqual(data["batches"][0]["status"], "ok")
        self.assertEqual([s["kind"] for s in data["coverage"]["segments"]], ["gap", "single", "gap"])

    def test_window_runs_outside_the_target(self):
        self.plan["target"]["start"] = DAY + "01:00"
        data = self.check(1)
        self.assertEqual(data["coverage"]["outside_us"], 3600_000_000)
        self.assertEqual(data["batches"][0]["outside_us"], 3600_000_000)
        self.assertEqual(data["batches"][0]["inside_rows"], 1)

    def test_unsorted_windows_and_independent_zone(self):
        self.batch["end"] = DAY + "02:00"
        self.plan["batches"].insert(0, {"name": "B", "file": "b.csv", "timezone": "Asia/Shanghai",
                                        "start": DAY + "10:00", "end": DAY + "12:00"})
        (self.base / "b.csv").write_text(HEAD + "b,2025-11-02 10:00:00,x\n")
        data = self.check(0)
        self.assertEqual(data["batches"][0]["observed_min"], DAY + "02:00:00Z")
        self.assertEqual(data["coverage"]["segments"][0]["batches"], ["A"])

    def test_duplicates_are_independent_of_time_validity(self):
        self.batch["end"] = DAY + "02:00"
        self.plan["batches"].append({"name": "B", "file": "b.csv", "start": DAY + "02:00",
                                     "end": DAY + "04:00"})
        self.csv.write_text(HEAD + 'A,2025-11-02T01:00,"two\nlines"\nA,broken,x\n ,bad,x\n',
                            encoding="utf-8-sig")
        (self.base / "b.csv").write_text("occurred_at,event_id\n2025-11-02T02:00,A\n"
                                          "2025-11-02T02:00,b\n2025-11-02T02:00,b\n")
        data = self.check(1)
        self.assertEqual(data["ids"], {"groups": [{"A": [2, 4], "B": [2]}, {"B": [3, 4]}],
                                      "within_ids": 2, "cross_ids": 1, "distinct_ids": 2, "repeated_ids": 2})
        self.assertEqual(data["batches"][0]["issues"], {"missing_id": [5], "invalid_time": [4, 5]})
        self.assertEqual(data["batches"][1]["repeated_rows"], 3)
        self.assertEqual(data["batches"][0]["cross_ids"], 1)
        self.assertEqual(data["coverage"]["overlap_us"], 0)

    def test_duplicate_details_complete_in_json(self):
        self.csv.write_text(HEAD + "x,bad,x\n" * 21)
        data = self.check(1)
        self.assertEqual(data["ids"]["groups"][0]["A"], list(range(2, 23)))
        self.assertEqual(data["batches"][0]["issues"]["invalid_time"], list(range(2, 23)))

    def test_both_folds_missing_local_time_and_bad_offsets(self):
        self.plan["timezone"] = "America/New_York"
        stamps = ["01:05-04:00", "01:05-05:00", "01:05", "01:05-06:00", "06:05Z", "06:05+00:00"]
        self.csv.write_text(HEAD + "".join(f"{n},{DAY}{ts},x\n" for n, ts in enumerate(stamps)))
        batch = self.check(1)["batches"][0]
        self.assertEqual(batch["issues"], {"ambiguous_time": [4], "offset_mismatch": [5]})
        self.assertEqual(batch["inside_rows"], 4)
        self.assertEqual(batch["observed_min"], DAY + "05:05:00Z")
        self.assertEqual(batch["observed_max"], DAY + "06:05:00Z")

    def test_spring_forward_and_invalid_boundary(self):
        self.plan["timezone"] = "America/New_York"
        for obj in (self.plan["target"], self.batch):
            obj.update(start="2025-03-09T00:00", end="2025-03-09T04:00")
        self.csv.write_text(HEAD + "a,2025-03-09T02:15,x\nb,2025-03-09T03:00,x\n")
        data = self.check(1)
        self.assertEqual(data["batches"][0]["issues"], {"nonexistent_time": [2]})
        self.assertEqual(data["coverage"]["duration_us"], 3 * 3600_000_000)
        self.batch["end"] = "2025-03-09T02:15"
        self.assertIn("nonexistent_time", self.check(2, "--html", self.html))
        self.assertFalse(self.html.exists())

    def test_ambiguous_boundary_rejected(self):
        self.plan["timezone"] = "America/New_York"
        self.batch["start"] = DAY + "01:30"
        self.assertIn("batches[0].start ambiguous_time", self.check(2))

    def test_half_hour_fold_and_gap(self):
        self.plan["timezone"] = "Australia/Lord_Howe"
        self.csv.write_text(HEAD + "x,2025-04-06T01:45,x\ny,2025-10-05T02:15,x\n")
        self.assertEqual(self.check(1)["batches"][0]["issues"],
                         {"ambiguous_time": [2], "nonexistent_time": [3]})

    def test_no_database_utc_works_and_named_zone_fails_closed(self):
        self.check(0, no_database=True)
        self.plan["timezone"] = "America/New_York"
        self.assertIn("IANA", self.check(2, no_database=True))

    def test_invalid_time_precision_calendar_offset_and_blank(self):
        stamps = ["", "2025-02-30T12:00", DAY + "00:00:00.0000001", DAY + "04:00-00:00",
                  DAY + "00:30+00:60", DAY + "00:30:60", DAY + "04:01junk", DAY + "00:00:00."]
        self.csv.write_text(HEAD + "".join(f"{i},{t},x\n" for i, t in enumerate(stamps)))
        self.assertEqual(self.check(1)["batches"][0]["issues"], {"invalid_time": list(range(2, 10))})

    def test_reject_clock_rollover_on_every_interpreter(self):
        self.csv.write_text(HEAD + "x,2025-11-01T24:00,x\n")
        self.assertEqual(self.check(1)["batches"][0]["issues"], {"invalid_time": [2]})

    def test_reserved_zone_aliases_are_not_host_dependent(self):
        for zone in ("LOCALtime", "POSIXRULES", "RiGhT/UTC", "POSIX/America/New_York"):
            with self.subTest(zone=zone):
                self.plan["timezone"] = zone
                self.assertIn("IANA", self.check(2))

    def test_broken_output_pipe_returns_invalid(self):
        read, write = os.pipe()
        os.close(read)
        try:
            run = subprocess.run([sys.executable, "-B", "-m", "windowproof",
                                  "examples/clean.json", "--json"], cwd=ROOT, stdout=write,
                                 stderr=subprocess.PIPE, encoding="utf-8", timeout=20)
        finally:
            os.close(write)
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertEqual(json.loads(run.stderr)["status"], "invalid")

    def test_batch_label_spacing_is_preserved(self):
        self.batch["name"] = "West  Gate"
        self.check(0, "--html", self.html)
        page = self.html.read_text(encoding="utf-8")
        self.assertIn("West  Gate", page)
        self.assertIn("white-space: pre-wrap", page)

    def test_structural_csv_errors_never_make_a_report(self):
        for content in [b"", b"event_id,event_id,occurred_at\n", b"event_id,,occurred_at\n",
                        b"event_id,time\n", b"event_id,occurred_at\n\xff,1\n", HEAD.encode() + b"a,b\n",
                        HEAD.encode() + b'"missing,1,2\n', HEAD.encode() + b"\n",
                        HEAD.encode() + b"id\x00,2025-11-02T01:00,x\n"]:
            with self.subTest(content=content):
                self.csv.write_bytes(content)
                self.check(2, "--html", self.html)
                self.assertFalse(self.html.exists())

    def test_bad_manifest_and_duplicate_fields(self):
        self.path.write_text('{"version": 1, "version": 1}')
        run = cli(self.path)
        self.assertEqual(run.returncode, 2)
        self.assertIn("duplicate JSON", run.stderr)
        for key, value in (("timezone", "Mars/Unknown"), ("version", True), ("id_column", "occurred_at"),
                           ("batches", []), ("batches", [self.batch, self.batch]), ("version", 2),
                           ("target", {"end": DAY + "00:00", "start": DAY + "00:00"}), ("extra", 1)):
            with self.subTest(key=key):
                old = self.plan.get(key)
                self.plan[key] = value
                self.check(2)
                self.plan[key] = old

    def test_only_local_csv_files(self):
        outer = self.base.parent / "other.csv"
        outer.write_bytes(self.csv.read_bytes())
        for path in ("missing.csv", "../other.csv", str(outer), "https://example.org/a.csv", "plan.json"):
            self.batch["file"] = path
            self.check(2)
        if os.name != "nt":
            (self.base / "link.csv").symlink_to(outer)
            self.batch["file"] = "link.csv"
            self.check(2)

    def test_html_and_json_omit_private_fields_and_escape_labels(self):
        self.batch["name"] = '<script>alert("x")</script>'
        self.csv.write_text(HEAD + "PRIVATE_ID,2025-11-02T03:00,PRIVATE_NOTE\n"
                            "PRIVATE_ID,PRIVATE_TIME,x\n")
        originals = self.csv.read_bytes()
        data = self.check(1, "--html", self.html)
        page = self.html.read_text(encoding="utf-8")
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script", page)
        for text in (page, json.dumps(data), cli(self.path).stdout):
            for private in ("PRIVATE_ID", "PRIVATE_NOTE", "PRIVATE_TIME", str(self.base), "data.csv"):
                self.assertNotIn(private, text)
        self.assertEqual(self.csv.read_bytes(), originals)

    def test_no_overwrite_or_html_with_wrong_extension(self):
        self.html.write_bytes(b"keep")
        self.assertIn("exists", self.check(2, "--html", self.html))
        self.assertEqual(self.html.read_bytes(), b"keep")
        before = self.csv.read_bytes()
        self.check(2, "--html", self.csv)
        self.assertEqual(self.csv.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
