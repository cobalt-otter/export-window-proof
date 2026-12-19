"""Strict local manifest and conversion of civil times to UTC instants."""

import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone, tzinfo
from pathlib import Path, PureWindowsPath
from stat import S_ISREG
from typing import Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .diagnostics import Invalid

UTC = timezone.utc
STAMP = re.compile(
    r"(\d{4}-\d\d-\d\d[T ](?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.(\d{1,6}))?)?)"
    r"(Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)?", re.ASCII
)


class TimeProblem(ValueError):
    """A short issue code safe to publish without the original value."""


def instant(value: str, zone: tzinfo) -> datetime:
    match = STAMP.fullmatch(value)
    if not match or match[3] == "-00:00":
        raise TimeProblem("invalid_time")
    local, fraction, offset = match.groups()
    # Normalize fractional seconds for Python 3.9's fromisoformat.
    if fraction:
        local += "0" * (6 - len(fraction))
    try:
        if offset in ("Z", "+00:00") or (zone is UTC and not offset):
            return datetime.fromisoformat(local + "+00:00")
        wall = datetime.fromisoformat(local)
        first = wall.replace(tzinfo=zone).astimezone(UTC)
        second = wall.replace(tzinfo=zone, fold=1).astimezone(UTC)
        # Only gaps and folds give two different UTC projections under PEP 495.
        if first == second:
            candidates = (first,)
        else:
            candidates = tuple(utc for utc in (first, second)
                               if utc.astimezone(zone).replace(tzinfo=None) == wall)
        if not candidates:
            raise TimeProblem("nonexistent_time")
        if offset:
            stated = datetime.fromisoformat(local + offset).astimezone(UTC)
            if stated not in candidates:
                raise TimeProblem("offset_mismatch")
            return stated
        if len(candidates) != 1:
            raise TimeProblem("ambiguous_time")
        return candidates[0]
    except TimeProblem:
        raise
    except (ValueError, OverflowError) as exc:
        raise TimeProblem("invalid_time") from exc


def iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def zone_for(key, where):
    if key == "UTC":
        return UTC
    if (not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z0-9_+./-]{1,128}", key)
            or key.casefold() in ("localtime", "posixrules")
            or key.casefold().startswith(("posix/", "right/"))):
        raise Invalid("zone_name", where=where)
    try:
        return ZoneInfo(key)
    except (ValueError, OSError, ZoneInfoNotFoundError) as exc:
        raise Invalid("zone_unknown", where=where) from exc


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime


@dataclass(frozen=True)
class Batch:
    name: str
    path: Path
    zone: tzinfo
    window: Window


@dataclass(frozen=True)
class Plan:
    zone: tzinfo
    target: Window
    id_column: str
    time_column: str
    batches: Tuple[Batch, ...]


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise Invalid("duplicate_key")
    return obj


def fields(obj, where, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= obj.keys():
        raise Invalid("fields_required", where=where, fields=", ".join(required))
    if obj.keys() - set(required) - set(optional):
        raise Invalid("field_unknown", where=where)


def label(value, where):
    if (not isinstance(value, str) or not value.strip()
            or any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") for c in value)):
        raise Invalid("label", where=where)
    return value


def read_window(obj, zone, where):
    def boundary(key):
        try:
            return instant(label(obj[key], f"{where}.{key}"), zone)
        except TimeProblem as exc:
            raise Invalid(str(exc), where=f"{where}.{key}") from exc

    window = Window(boundary("start"), boundary("end"))
    if window.start >= window.end:
        raise Invalid("window_order", where=where)
    return window


def local_csv(base, value, where):
    file = label(value, f"{where}.file")
    relative = Path(file)
    # Path normalizes trailing directory markers, even after a file name.
    if (relative.is_absolute() or PureWindowsPath(file).anchor or "\\" in file
            or file.endswith(("/", "/."))
            or ".." in relative.parts or ":" in file or relative.suffix.lower() != ".csv"):
        raise Invalid("csv_relative", where=where)
    try:
        path = (base / relative).resolve(strict=True)
        if path.is_relative_to(base) and S_ISREG(path.stat().st_mode):
            return path
    except PermissionError as exc:
        raise Invalid("input_access", where=f"{where}.file") from exc
    except (OSError, ValueError, RuntimeError):
        pass
    raise Invalid("csv_missing", where=where)


def load_plan(path: Path) -> Plan:
    try:
        # Path.is_file() can suppress access errors on newer Python versions.
        if not S_ISREG(path.stat().st_mode):
            raise Invalid("manifest_file")
        base = path.resolve(strict=True).parent
        raw = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    except Invalid:
        raise
    except PermissionError as exc:
        raise Invalid("input_access", where="manifest") from exc
    except (FileNotFoundError, NotADirectoryError) as exc:
        raise Invalid("manifest_file") from exc
    except json.JSONDecodeError as exc:
        raise Invalid("json_syntax", line=exc.lineno, column=exc.colno) from exc
    except (ValueError, RecursionError, OSError, RuntimeError) as exc:
        raise Invalid("manifest_read") from exc
    keys = ("version", "timezone", "id_column", "time_column", "target", "batches")
    fields(raw, "manifest", keys)
    if type(raw["version"]) is not int or raw["version"] != 1:
        raise Invalid("version")
    zone = zone_for(raw["timezone"], "manifest")
    ids = label(raw["id_column"], "id_column")
    times = label(raw["time_column"], "time_column")
    if ids == times:
        raise Invalid("columns_differ")
    fields(raw["target"], "target", ("start", "end"))
    target = read_window(raw["target"], zone, "target")
    if not isinstance(raw["batches"], list) or not raw["batches"]:
        raise Invalid("batches_empty")
    batches = []
    names = set()
    for i, item in enumerate(raw["batches"]):
        where = f"batches[{i}]"
        fields(item, where, ("name", "file", "start", "end"), ("timezone",))
        name = label(item["name"], f"{where}.name")
        if name != name.strip() or len(name) > 64 or name in names:
            raise Invalid("batch_name", where=where)
        names.add(name)
        local = zone_for(item["timezone"], where) if "timezone" in item else zone
        window = read_window(item, local, where)
        batches.append(Batch(name, local_csv(base, item["file"], where), local, window))
    return Plan(zone, target, ids, times, tuple(batches))
