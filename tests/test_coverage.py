"""Compare the sweep against a separate discrete-time reference calculation."""

import random
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from windowproof.audit import coverage
from windowproof.plan import Batch, Plan, Window


class WindowSweep(unittest.TestCase):
    def assert_sweep(self, pairs):
        origin = datetime(2025, 1, 1, tzinfo=timezone.utc)

        def window(a, b):
            return Window(origin + timedelta(microseconds=a), origin + timedelta(microseconds=b))

        batches = tuple(Batch(f"b{i}", Path("unused.csv"), timezone.utc, window(*bounds))
                        for i, bounds in enumerate(pairs))
        plan = Plan(timezone.utc, window(0, 20), "id", "time", batches)
        stats = {b.name: {"shared_us": 0, "outside_us": 0} for b in batches}
        got = coverage(plan, stats)
        expected = {b.name: {"shared_us": 0, "outside_us": 0} for b in batches}
        counts = {"gap": 0, "overlap": 0, "single": 0, "outside": 0}
        points = []
        for tick in range(-10, 31):
            names = sorted(f"b{i}" for i, (a, b) in enumerate(pairs) if a <= tick < b)
            outside = not 0 <= tick < 20
            if outside and not names:
                continue
            for name in names:
                expected[name]["shared_us"] += len(names) > 1
                expected[name]["outside_us"] += outside
            kind = "outside" if outside else ["gap", "single", "overlap"][min(2, len(names))]
            counts[kind] += 1
            points.append((tick, kind, names))
        self.assertEqual(stats, expected)
        for kind, count in counts.items():
            self.assertEqual(got[kind + "_us"], count)
        actual = []
        for piece in got["segments"]:
            start = datetime.fromisoformat(piece["start"].replace("Z", "+00:00"))
            end = datetime.fromisoformat(piece["end"].replace("Z", "+00:00"))
            self.assertLess(start, end)
            self.assertEqual(end - start, timedelta(microseconds=piece["duration_us"]))
            left = (start - origin) // timedelta(microseconds=1)
            actual.extend((left + i, piece["kind"], piece["batches"]) for i in range(piece["duration_us"]))
        self.assertEqual(actual, points)

    def test_nested_triple_and_simultaneous_endpoints(self):
        self.assert_sweep([(0, 20), (2, 5), (3, 7), (5, 7), (10, 15), (15, 20)])

    def test_distant_outside_and_equal_ranges(self):
        self.assert_sweep([(-10, -8), (24, 30), (24, 30)])
        self.assert_sweep([(0, 20), (0, 20), (0, 20)])

    def test_seeded_windows(self):
        rng = random.Random(257)
        for case in range(500):
            with self.subTest(case=case):
                pairs = [sorted(rng.sample(range(-10, 31), 2)) for _ in range(rng.randrange(1, 15))]
                self.assert_sweep(pairs)


if __name__ == "__main__":
    unittest.main()
