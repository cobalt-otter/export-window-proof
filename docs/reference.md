# Input and report reference

## Manifest

Use [clean.json](../examples/clean.json) as a template. All six top-level
fields are required. Unknown or duplicate JSON fields invalidate the plan.

| Field | Contract |
| --- | --- |
| `version` | Integer 1 |
| `timezone` | IANA name such as `America/New_York` or `UTC` |
| `id_column`, `time_column` | Different, nonblank, exact headers shared by the files |
| `target` | Object with `start` and `end` giving the overall range to cover |
| `batches` | Nonempty array, one entry per download |

Each entry needs a distinct, trimmed `name` of at most 64 characters, a
`file`, a `start` and an `end`. Optional `timezone` replaces the default for
the batch bounds and its local CSV times. The target keeps the global zone.
Labels may appear verbatim in reports. Use short non-sensitive names.

Use relative `.csv` paths beneath the resolved manifest directory. Use
forward slashes for subdirectories. Absolute paths, parent traversal,
URLs and links resolving outside that directory are rejected. Work with
trusted local files that are stable for the whole run. No network calls
are made. Use a local disk when working offline.

Both formats use UTF-8 with optional BOM. The CSV parser is Python's
`csv.reader` in strict mode using the default comma and double-quote
dialect and field-size limit. One header record is required. No blank or
duplicate headers, NUL characters, ragged records or blank lines. Additional columns are
ignored. Column order can vary. A file with only the header triggers review.
An unreadable or structurally invalid file stops the audit.

IDs are compared as exact strings. Case, leading zeros, spaces and Unicode
forms are preserved. All-whitespace IDs are missing and excluded from the
ID index. A missing ID does not suppress timestamp checks. An invalid time
does not suppress ID checks. A repeated ID suggests review even when all
windows are disjoint. There is no matching by content or fuzzy key.

## Time zones

Use a local IANA database or the Python [tzdata package](https://docs.python.org/3/library/zoneinfo.html#data-sources).
For offline setup in a Python environment without system zone data, supply a
previously obtained wheel in a local directory and run
`python3 -m pip install --no-index --find-links ./wheels tzdata` in that
environment. `UTC` works without any database. An unavailable named zone is
an error. Zone rules come from the local installation and can change
between database releases.

- Use `YYYY-MM-DDTHH:MM` with optional `:SS` and one to six fractional second
  digits after seconds. A single space can replace T. No date-only values,
  implicit rounding, 24:00 rollover or leap seconds. Write 00:00 on the next day.
- With no suffix, a local timestamp must map to one UTC instant. When
  [fold values](https://peps.python.org/pep-0495/) yield different UTC
  candidates, both are round-tripped. Zero matches means nonexistent,
  two means ambiguous.
- `Z` and `+00:00` always express UTC. A nonzero `±HH:MM` suffix must match
  the specified zone at the stated wall time. `-00:00` is rejected. Use
  UTC when the source offsets and the declared local zone differ.
- UTC determines ordering. Each interval must satisfy start < end and
  means **[start, end)**. Convert an inclusive end from the source using
  its actual precision. For an inclusive local date use the following
  midnight. A local day need not last 24 hours.
- A bad boundary invalidates the plan. A bad row produces a finding and
  scanning continues. Resolve ambiguous times using independent evidence.

## Reading a report

Human reports display UTC instants and elapsed `HH:MM:SS[.ffffff]`, with
hours allowed above 23. Missing intervals are also shown in the target
zone with explicit offsets when representable. Use the UTC table for
out-of-range local dates or historical offsets finer than a minute.
The HTML bar spans the target. The table is
authoritative for short intervals and extends to any out-of-target windows.
Use `--json` for every issue and duplicate location. The JSON fields are
language-independent. On success or review stdout contains one report.

| Schema 1 field | Interpretation |
| --- | --- |
| `coverage.segments` | Atomic spans between distinct boundaries, with active batch names. Target edges are always included. Inactive periods outside the target are omitted. |
| `single_us`, `overlap_us`, `gap_us` | Microseconds in the target requested once, at least twice or never. Sum equals target `duration_us`. Three concurrent batches count only once toward overlap. |
| `outside_us` | Union of requested time beyond the target. Those spans are classified as outside, with all active batch names retained. |
| `batches[]` | Manifest order. Each has UTC bounds, duration, total time shared with other batches (including outside), time beyond target, counts and findings. A gap can exist even if each batch is individually OK. |
| `inside_rows`, `observed_min`, `observed_max` | Count of timestamps inside their batch, and extrema of all resolved timestamps, including out-of-window rows. Extrema are null when no time resolves. |
| `issues` | Map from problem code to CSV start lines. A multiline record is located by its first physical line. Line numbers include the header and begin at 1. |
| `ids.groups` | One object per repeated exact ID. Each maps batch labels to all source lines including the first occurrence. Raw ID values are omitted. |
| `within_ids`, `cross_ids` | Distinct IDs repeated in a batch or present in multiple batches. Categories may overlap. The overall `repeated_ids` counts each ID once. Batch `repeated_rows` includes all rows with any repeated ID. |
| `source_completeness` | Always `unknown`. Use an independent source count, watermark or pagination evidence to establish completeness. |

Exit **0** requires exact single coverage, no excess time, nonempty batches
and no row or ID findings. Exit **1** produces a review report. Exit **2**
indicates an incomplete audit. Input and I/O errors use stderr, with JSON
diagnostics under `--json`. Argument errors use plain text. Ctrl+C during
the audit exits **130**. Only accept parsed output from a completed run.
`--html` stages the page in the destination directory before publishing
it under a new name. On POSIX choose a local disk with hard link support.
An abrupt kill may leave a hidden temporary file. A failure writing stdout
can occur after the HTML was successfully saved. Avoid shell
redirection to an input file, which would truncate it before the tool starts.

## Scale and privacy

The scanner checks file identity, size and modification time before and
after scanning. These checks can detect common changes during download
but do not guarantee a consistent snapshot. Use stable local copies.
The scanner reads one CSV record at a time. It retains exact keys, first
locations, repeated locations and finding line numbers in process memory.
Memory grows with distinct IDs and findings. The timeline also stores active
members per segment, which can grow quadratically for heavily nested batches.
Use a database for workloads that exceed local memory. There is no upload,
external script, raw-row output, editing, derived merged dataset or ID
removal. Treat metadata in the report as potentially sensitive.
