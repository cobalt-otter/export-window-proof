# Verification scope

Run from the extracted project root with Python and local IANA data.

```sh
python3 -B -m unittest discover -s tests -v
```

All 53 tests passed on macOS arm64 with CPython 3.9.6 and 3.15.2 on
2026-12-12 for version 1.1.0. All inputs were synthetic.

- [Delivery tests](../tests/test_delivery.py) use a 512-byte child process
  file limit to check failed writes and retries. The previous version left
  a 512-byte report that blocked retry. The new version leaves the name free.
  Tests also cover concurrent writers and a simulated keyboard interrupt.
- [Source tests](../tests/test_sources.py) distinguish invalid UTF-8 at
  physical lines 42 and 43 from quoting, NUL and field-size problems. They
  also check a simulated file change. [Entry tests](../tests/test_entry.py)
  exercise bilingual help, diagnostics and output paths.
- A local offscreen WebKit check of both languages at 320, 390, 481, 512,
  568, 768 and 1024 CSS pixels found zero horizontal overflows. At 481 and
  512 the original English table overflowed by 54 and 26 pixels. The five
  focus targets were checked programmatically. Physical keyboard, focus
  ring visibility and screen reader behavior were not verified.

- [CLI tests](../tests/test_cli.py) start a fresh interpreter at
  `python3 -m windowproof` for the shipped plans and temporary inputs.
  They check exit codes, JSON, both terminal languages, the generated HTML
  text, file protection, line numbers, input errors and repeated IDs.
- Clock cases include both New York folds, a skipped hour, a half-hour
  transition on Lord Howe Island, a Shanghai override, microseconds, an
  unavailable time-zone database, reserved zone names, 24:00 and explicit
  offsets. A closed output pipe must produce exit 2.
- [Interval tests](../tests/test_coverage.py) compare the internal sweep
  against direct membership at each microsecond on a small grid. They
  cover equal, nested and disjoint windows plus 500 seeded random cases.
- The clean example should return 0 with three batches, seven records and
  five elapsed hours. The retry example should return 1 with 30 minutes
  missing, 30 minutes shared, one repeated ID, one ambiguous local time
  and one event at the excluded end.

This does not test real exports, an upstream service, Windows, Linux,
installation from a wheel, every time-zone database version or large-file
capacity. The checks do not infer records that the source failed to send.

## Local comparison with 1.0.0

On the same Mac with Python 3.15.2, four synthetic files of 25,000 rows
each were read through the CLI with `--json`. The versions alternated
order after a warmup. Medians of three fresh processes include interpreter
startup and output. Parsed reports matched after excluding the version.

| Input | 1.0.0 | 1.1.0 |
| --- | ---: | ---: |
| New York wall times in January | 5.000 s | 3.372 s |
| UTC with 25,000 IDs repeated across all four files | 2.391 s | 1.649 s |

The second report shrank from 4,558,876 to 1,207,850 bytes with compact
JSON. Timings reflect concurrent machine load and filesystem caching.
These measurements do not predict performance on other machines.
