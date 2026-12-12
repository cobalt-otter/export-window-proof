"""Check the manifest and civil-time rules against known UTC instants."""

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from windowproof.plan import Invalid, TimeProblem, instant, load_plan


class ManifestPaths(unittest.TestCase):
    def test_directory_suffix_cannot_silently_select_a_file(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            plan = base / "plan.json"
            (base / "data.csv").write_text("id,time\n", encoding="utf-8")
            bounds = {"start": "2025-01-01T00:00", "end": "2025-01-02T00:00"}
            batch = {"name": "A", "file": "./data.csv", **bounds}
            doc = {"version": 1, "timezone": "UTC", "id_column": "id",
                   "time_column": "time", "target": bounds, "batches": [batch]}
            plan.write_text(json.dumps(doc), encoding="utf-8")
            self.assertEqual(load_plan(plan).batches[0].path, base.resolve() / "data.csv")
            for path in ("data.csv/", "data.csv/."):
                with self.subTest(path=path):
                    batch["file"] = path
                    plan.write_text(json.dumps(doc), encoding="utf-8")
                    with self.assertRaisesRegex(Invalid, r"batches\[0\]\.file"):
                        load_plan(plan)


class CivilTime(unittest.TestCase):
    def test_fractional_seconds_and_utc_suffixes(self):
        ny = ZoneInfo("America/New_York")
        for value, zone, micros in (
            ("2025-01-01 00:00:00.1", timezone.utc, 100000),
            ("2025-01-01T00:00:00.0123Z", ny, 12300),
            ("2025-01-01T00:00:00.000001+00:00", ny, 1),
            ("2024-12-31T19:00:00.00001-05:00", ny, 10),
        ):
            with self.subTest(value=value):
                expected = datetime(2025, 1, 1, microsecond=micros, tzinfo=timezone.utc)
                self.assertEqual(instant(value, zone), expected)

    def test_nonzero_offsets_and_utc_range_still_checked(self):
        for value, zone, code in (
            ("2025-01-01T00:00+01:00", timezone.utc, "offset_mismatch"),
            ("2025-01-01T00:00-04:00", ZoneInfo("America/New_York"), "offset_mismatch"),
            ("0001-01-01T00:00+01:00", timezone.utc, "invalid_time"),
            ("9999-12-31T23:59", ZoneInfo("America/New_York"), "invalid_time"),
        ):
            with self.subTest(value=value), self.assertRaisesRegex(TimeProblem, code):
                instant(value, zone)

    def test_whole_day_gap_is_nonexistent_even_with_an_offset(self):
        apia = ZoneInfo("Pacific/Apia")
        for suffix in ("", "-10:00", "+14:00"):
            with self.subTest(suffix=suffix), self.assertRaisesRegex(TimeProblem, "nonexistent_time"):
                instant("2011-12-30T12:00" + suffix, apia)
