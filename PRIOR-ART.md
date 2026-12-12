# Before combining exports

**Question.** Given independent, possibly sparse CSV downloads and the time
filters used to request them, which slice should I request again? Did the
same event appear in two batches? A pause between events can be legitimate.
A missing export interval still matters when there were no events nearby.

This is a workflow comparison from project documentation and source, checked
2026-12-12. It is not a benchmark or a claim that custom implementations
elsewhere are impossible. None of the reviewed entry points documented this
whole workflow as a ready-made operation.

## Closest matches

| Project and first-party material | Steps already covered | What remains for these exports |
| --- | --- | --- |
| [windowcross](https://pypi.org/project/windowcross/) | Supply one CSV of entity, split and explicit row intervals. Count cross-split overlaps per entity, allow touching boundaries and return JSON plus an exit status. | Check all download intervals against a requested outer range, including missing edges. Check the separate event files, their local clocks and repeated event IDs. |
| [dbt-utils mutually_exclusive_ranges](https://github.com/dbt-labs/dbt-utils#mutually_exclusive_ranges) and [macro](https://github.com/dbt-labs/dbt-utils/blob/main/macros/generic_tests/mutually_exclusive_ranges.sql) | In a dbt model choose lower and upper columns, partition if needed, and use the gap policy to test adjacency or permit gaps. | Model which events belong to which download, resolve local clock ambiguity, check IDs and turn failures into a per-download report. |
| [timeseries-qc](https://github.com/nagusubra/timeseries-qc) | Load a DataFrame with timestamps, tags and measurements. Check time health including gaps, duplicate timestamps, frequency drift and DST ambiguity. Inspect an offline report. | Check irregular events against the actual requested ranges even for empty files. Distinct events can share a timestamp. Duplicate event IDs can have different timestamps. |
| [Dataset Split Auditor](https://github.com/DatadrivenAlex/dataset-split-auditor) | Feed labeled train, validation and test JSONL rows. Check duplicate IDs, feature or entity leakage and optional ordering or minimum time separation. | Reconcile arbitrary CSV batch windows against a continuous target with local wall times and explicit gap locations. |

## Tools worth reusing

* [csvkit csvstack](https://csvkit.readthedocs.io/en/latest/scripts/csvstack.html)
  stacks rows with source labels. [csvsql](https://csvkit.readthedocs.io/en/latest/scripts/csvsql.html)
  can query files directly and group records. Supply SQL and time-zone
  handling to audit the windows. Use csvstack separately if a stack is wanted.
* [DuckDB](https://duckdb.org/docs/stable/data/multiple_files/overview.html)
  reads multiple CSVs with filename provenance. With [timestamp types](https://duckdb.org/docs/current/sql/data_types/timestamp)
  and SQL, one can join a window table, group IDs and derive coverage.
  That is a good fit for an existing analytical pipeline. An operator still
  needs a policy for ambiguous wall times, exact text IDs and review output.
* [Frictionless](https://framework.frictionlessdata.io/docs/guides/validating-data.html)
  validates files and packages, including schema and key checks.
  [Custom checks](https://framework.frictionlessdata.io/docs/framework/checklist.html)
  can implement additional rules. Use it for broad data contracts. This
  tool specializes in the window and cross-file checks.

## Other work by cobalt-otter

* [SurveyDelta](https://github.com/cobalt-otter/survey-delta) compares two
  survey definitions by question and option codes to assess a codebook
  migration. It does not consume response batches.
* [Denominator Check](https://github.com/cobalt-otter/denominator-check)
  reconciles percentages using aggregate counts, inclusion rules and
  rounding across two editions. It needs no event-level rows.
* [ExportContract](https://github.com/cobalt-otter/export-contract)
  compares CSV and JSON from one export against independent expected
  values. Window Proof needs the requested intervals but no list of expected
  records. It cannot establish value accuracy or completeness.

## Why keep the two checks separate?

[Zendesk's incremental export guide](https://developer.zendesk.com/documentation/api-basics/working-with-data/using-the-incremental-export-api/)
describes overlapping time requests and intentional boundary replays.
Those are real reasons for a repeat. A record that changes over time may
also legitimately reuse a business key. Use a stable per-event key for
this checker, inspect the reported locations and follow the source system's
pagination rules. There is no Zendesk integration or automatic deletion.

已有工具可以查区间相交、时间序列异常或主键冲突。本工具把用户在导出界面
填写的范围和每一份明细文件对应起来。先找需要补导或重查的区间，再回到
原文件核对行号。没有事件的时段可以完全正常，时间窗接得上也不能证明源系统
交付了所有记录。已有 dbt 或 DuckDB 流程能实施这些规则时，可继续使用原流程。
