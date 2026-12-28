# Export Window Proof

**Which slice should you export again?** Check a set of CSV downloads
before combining them. Supply the time filters used for each file, the
intended overall range, a time zone and a stable event ID column. Get
UTC intervals to revisit and source line numbers to compare. All checks
run locally. No file is merged, corrected or deduplicated.

**合并之前，先找出需要补导的时间段。** 按导出时填写的窗口核对每份 CSV，
定位断档、重叠、越界、重复 ID 和夏令时疑点。原文件保持不变。

[中文用法](docs/zh-CN.md) · [Input and report reference](docs/reference.md) ·
[Why this check](PRIOR-ART.md) · [Tests](docs/verification.md) · [MITNC-1.0](LICENSE)

## Two errors can cancel out

A team requests 00:00–04:00 in New York on 2 November 2025. The clock
repeats an hour. The three downloads add up to the expected five hours,
yet the [synthetic retry](examples/review.json) missed half an hour.

| UTC on 2 November | Requested by | What to do |
| --- | --- | --- |
| 04:00–05:30 | A | Covered once |
| **05:30–06:00** | **A and B** | Compare A line 3 and B line 2, which share an ID |
| 06:00–07:00 | B | Covered once |
| **07:00–07:30** | **No batch** | Request this interval. B line 4 is exactly at its excluded end |
| 07:30–09:00 | C | Covered once |

The local 01:45 on B line 3 could be 05:45 or 06:45 UTC. Confirm the
offset at the source before assigning that row to an interval.

A quiet interval in a file can be legitimate. Window coverage is computed
from the filters, independently of the rows. Even a clean report cannot
establish source completeness.

## Quick start

Extract the source and open a terminal in the directory containing
`windowproof/`. Use Python 3.9+ with IANA time-zone data for the New York
example. No installation is needed on systems with these prerequisites.
On Windows use `py -3` for `python3`. For systems without a time-zone
database see [offline setup](docs/reference.md#time-zones).

```sh
python3 -m windowproof examples/clean.json
python3 -m windowproof examples/review.json --html review.html
```

The first command prints **OK** and exits 0. The second intentionally
returns **Review** and exits 1. Open the newly created `review.html`
directly. On a second run choose a fresh filename or omit `--html`.
Use `--json` to print all locations as compact JSON. JSON diagnostics stay
in English. Ctrl+C exits 130. Discard incomplete output.

## 中文快速开始

解压后进入含有 `windowproof/` 的目录。需要 Python 3.9 或以上版本和本地
IANA 时区数据。Windows 可把 `python3` 换成 `py -3`。示例全部为合成数据。

```sh
python3 -m windowproof examples/clean.json --lang zh
python3 -m windowproof examples/review.json --lang zh --html review-zh.html
```

用 `python3 -m windowproof --lang zh --help` 查看中文帮助。
第一条应显示「通过」，退出码 0。第二条有意返回 1，双击新生成的
`review-zh.html`。报告中断档和重叠各半小时，另有一组跨批重复 ID。
再次运行请换一个新文件名。详见[填写清单与处理问题](docs/zh-CN.md)。

## Check your own files

1. Put a copy of [clean.json](examples/clean.json) beside the CSVs.
   Transcribe the intended target and the filters actually used for each
   download. Give every batch a short unique name. Windows include their
   start and exclude their end.
2. Set `timezone`, `id_column` and `time_column`. Use a key that identifies
   **one event across exports**. A repeat customer or a renumbered row
   is usually a poor key. Local clock times in a repeated hour need
   reliable offsets. You can also supply UTC timestamps ending in `Z`.
3. Run `python3 -m windowproof your-plan.json --json`. Exit 0 means no
   findings under these rules. Exit 1 means review the report. Exit 2
   means the audit could not finish. Check diagnostics on stderr.
4. Revisit the source filters, offsets and flagged lines before combining
   anything. Keep batch labels nonsensitive. Reports omit raw IDs, paths
   and payload columns but contain counts, time bounds and line numbers.

Run the tests with `python3 -B -m unittest discover -s tests -v`.

This branch licenses original project material under [MITNC-1.0](LICENSE), to the extent the project can grant those rights. Previously released versions and material with separate notices, including third-party components and vendored snapshots, retain their original terms.


### Bounded samples and extra exports (1.2.0)

Each issue code keeps up to 100 line-number samples in `issues`; `issue_totals` holds exact counts and `issues_truncated` marks truncated batches. `--dump-json NEW.json` saves the full JSON report to a new `.json` file and `--segments-csv NEW.csv` saves coverage segments (`start,end,duration_us,kind,batches`, UTF-8 BOM, formula-leading cells prefixed with `'`) to a new `.csv` file. Like `--html`, all destinations are preflighted before scanning and published before stdout, never overwriting existing files or symlinks; exit codes remain 0/1/2.
