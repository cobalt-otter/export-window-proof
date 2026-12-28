"""Keep the requested windows independent of the observed event distribution."""

import csv
from collections import defaultdict
from datetime import timedelta

from . import __version__
from .plan import Batch, Invalid, Plan, TimeProblem, Window, instant, iso

ISSUE_LINES_LIMIT = 100


def micros(span: timedelta) -> int:
    return span // timedelta(microseconds=1)


def bounds(window: Window):
    return {"start": iso(window.start), "end": iso(window.end),
            "duration_us": micros(window.end - window.start)}


def coverage(plan: Plan, stats):
    """Sweep all endpoints once. Simultaneous starts and ends form one cut."""
    starts = defaultdict(list)
    ends = defaultdict(list)
    target = plan.target
    for batch in plan.batches:
        starts[batch.window.start].append(batch.name)
        ends[batch.window.end].append(batch.name)
    cuts = sorted({target.start, target.end, *starts, *ends})
    active = set()
    segments = []
    totals = {"single_us": 0, "gap_us": 0, "overlap_us": 0, "outside_us": 0}
    for left, right in zip(cuts, cuts[1:]):
        active.difference_update(ends.get(left, ()))
        active.update(starts.get(left, ()))
        if not target.start <= left < target.end:
            if not active:
                continue
            kind = "outside"
        elif len(active) > 1:
            kind = "overlap"
        else:
            kind = "single" if active else "gap"
        span = bounds(Window(left, right))
        duration = span["duration_us"]
        totals[kind + "_us"] += duration
        for name in active:
            if len(active) > 1:
                stats[name]["shared_us"] += duration
            if kind == "outside":
                stats[name]["outside_us"] += duration
        segments.append(dict(span, kind=kind, batches=sorted(active)))
    return dict(bounds(target), **totals, segments=segments)


class IdIndex:
    """Store the first location per key and line lists only when it repeats."""

    def __init__(self):
        self.first = {}
        self.repeated = {}

    def add(self, key, name, line):
        if key not in self.first:
            self.first[key] = (name, line)
            return
        if key not in self.repeated:
            original, number = self.first[key]
            self.repeated[key] = {original: [number]}
        self.repeated[key].setdefault(name, []).append(line)

    def summary(self, stats):
        cross = within = 0
        for group in self.repeated.values():
            cross += len(group) > 1
            within += any(len(lines) > 1 for lines in group.values())
            for name, lines in group.items():
                stats[name]["within_ids"] += len(lines) > 1
                stats[name]["cross_ids"] += len(group) > 1
                stats[name]["repeated_rows"] += len(lines)
        return {"distinct_ids": len(self.first), "repeated_ids": len(self.repeated),
                "within_ids": within, "cross_ids": cross,
                "groups": list(self.repeated.values())}


def checked_lines(stream, name):
    # Buffered strict decoding can blame the first row of an entire read buffer.
    # surrogateescape keeps a malformed byte on its own physical line, including
    # within a quoted multiline field. Never pass a surrogate to the CSV parser.
    for number, text in enumerate(stream, 1):
        if not text.isascii():
            try:
                text.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise Invalid("csv_encoding", batch=name, line=number) from exc
        if "\0" in text:
            raise Invalid("csv_nul", batch=name, line=number)
        yield text


def scan(batch: Batch, plan: Plan, index: IdIndex):
    earliest = latest = None
    issues = defaultdict(list)
    totals = defaultdict(int)
    rows = inside = 0
    line = 1

    def record_issue(code):
        totals[code] += 1
        if len(issues[code]) < ISSUE_LINES_LIMIT:
            issues[code].append(line)

    try:
        with batch.path.open(encoding="utf-8-sig", errors="surrogateescape", newline="") as stream:
            reader = csv.reader(checked_lines(stream, batch.name), strict=True)
            header = next(reader, [])
            if not header or any(not h.strip() for h in header) or len(set(header)) != len(header):
                raise Invalid("csv_header", batch=batch.name)
            if plan.id_column not in header or plan.time_column not in header:
                raise Invalid("csv_columns", batch=batch.name)
            id_pos = header.index(plan.id_column)
            time_pos = header.index(plan.time_column)
            while True:
                line = reader.line_num + 1
                row = next(reader, None)
                if row is None:
                    break
                if len(row) != len(header):
                    raise Invalid("csv_width", batch=batch.name, line=line)
                rows += 1
                key = row[id_pos]
                if not key.strip():
                    record_issue("missing_id")
                else:
                    index.add(key, batch.name, line)
                try:
                    stamp = instant(row[time_pos], batch.zone)
                except TimeProblem as exc:
                    record_issue(str(exc))
                    continue
                if earliest is None or stamp < earliest:
                    earliest = stamp
                if latest is None or stamp > latest:
                    latest = stamp
                if batch.window.start <= stamp < batch.window.end:
                    inside += 1
                else:
                    record_issue("outside_window")
    except csv.Error as exc:
        code = "csv_limit" if "field larger" in str(exc) else "csv_syntax"
        raise Invalid(code, batch=batch.name, line=line) from exc
    except (UnicodeError, OSError) as exc:
        raise Invalid("csv_read", batch=batch.name, line=line) from exc
    return {
        "name": batch.name, "timezone": str(batch.zone), **bounds(batch.window),
        "shared_us": 0, "outside_us": 0,
        "rows": rows, "inside_rows": inside,
        "observed_min": iso(earliest) if earliest else None,
        "observed_max": iso(latest) if latest else None,
        "issues": dict(issues), "issue_totals": dict(totals),
        "issues_truncated": any(total > len(issues[code])
                                for code, total in totals.items()),
        "within_ids": 0, "cross_ids": 0, "repeated_rows": 0,
    }


def file_signature(batch):
    try:
        stat = batch.path.stat()
    except OSError as exc:
        raise Invalid("csv_changed", batch=batch.name) from exc
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def audit(plan: Plan):
    signatures = [file_signature(b) for b in plan.batches]
    index = IdIndex()
    stats = {batch.name: scan(batch, plan, index) for batch in plan.batches}
    for batch, before in zip(plan.batches, signatures):
        if file_signature(batch) != before:
            raise Invalid("csv_changed", batch=batch.name)
    windows = coverage(plan, stats)
    ids = index.summary(stats)
    for item in stats.values():
        review = (not item["rows"] or item["issue_totals"] or item["repeated_rows"]
                  or item["shared_us"] or item["outside_us"])
        item["status"] = "review" if review else "ok"
    flagged = windows["gap_us"] or any(item["status"] == "review" for item in stats.values())
    return {
        "schema": 1, "version": __version__, "status": "review" if flagged else "ok",
        "timezone": str(plan.zone), "interval": "[start,end)",
        "source_completeness": "unknown", "coverage": windows,
        "rows": sum(item["rows"] for item in stats.values()),
        "batches": list(stats.values()), "ids": ids,
    }
