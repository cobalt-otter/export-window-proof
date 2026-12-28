"""Command-line interface. Only explicitly requested new report files are written."""

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .audit import audit
from .delivery import save_html, save_new_text
from .diagnostics import Invalid
from .plan import load_plan
from .report import html_report, segments_csv, text_report

HELP = ("""Check CSV export windows and event IDs locally. No merging or row edits.

  python3 -m windowproof PLAN.json [--lang en|zh] [--json] [--html NEW.html]
                                    [--dump-json NEW.json] [--segments-csv NEW.csv]

PLAN.json         UTF-8 JSON manifest with a target, time zone and batch windows
--lang en|zh      Language for help, text diagnostics and reports (default en)
--json            Print all findings as JSON. JSON diagnostics stay in English.
--html NEW.html   Also save an offline report. Existing files are never replaced.
--dump-json FILE  Save the full JSON result to a new .json file (never overwrites).
--segments-csv F  Save coverage segments as UTF-8 BOM CSV to a new .csv file.
-h, --help        Show help
--version         Show version

Issue line samples keep at most 100 lines per code; issue_totals has exact counts.
All requested output files are published before anything is printed to stdout.

Try the examples from the directory containing windowproof/ and examples/.
  python3 -m windowproof examples/clean.json
  python3 -m windowproof examples/review.json --html review.html

Exit codes   0 clean   1 review   2 invalid input or I/O error   130 interrupted""",
"""在本地核对 CSV 导出时间窗和事件 ID。原始文件保持不变。

  python3 -m windowproof PLAN.json [--lang en|zh] [--json] [--html NEW.html]
                                    [--dump-json NEW.json] [--segments-csv NEW.csv]

PLAN.json         UTF-8 JSON 清单，填写目标范围、时区和每批导出时间窗
--lang en|zh      帮助、文本错误和报告的语言，默认英文
--json            输出全部问题及行号样本。JSON 字段和错误详情始终用英文。
--html NEW.html   另存一份离线网页报告，已有文件不会被覆盖
--dump-json FILE  将完整 JSON 结果写入新的 .json 文件，不覆盖已有文件
--segments-csv F  将覆盖分段以带 BOM 的 UTF-8 CSV 写入新的 .csv 文件
-h, --help        查看帮助
--version         查看版本

问题行号每种最多保留 100 个样本；精确数量见 issue_totals。
所有指定输出文件均在 stdout 输出之前发布。

在包含 windowproof/ 和 examples/ 的目录试用示例。
  python3 -m windowproof examples/clean.json --lang zh
  python3 -m windowproof examples/review.json --lang zh --html review-zh.html

退出码   0 通过   1 需复核   2 输入或读写错误   130 已中断""")


def emit(stream, message):
    """Keep reports readable on legacy pipes and preserve the exit code on a failed flush."""
    if stream is None:
        raise OSError("unavailable stream")
    try:
        encoding = stream.encoding
        if encoding and encoding.lower() != "utf-8" and not message.isascii():
            # stderr normally escapes unencodable characters without raising.
            try:
                message.encode(encoding)
            except UnicodeEncodeError:
                if not stream.isatty() and hasattr(stream, "buffer"):
                    stream.buffer.write((message + "\n").encode("utf-8"))
                    stream.buffer.flush()
                    return
                message = message.encode(encoding, "backslashreplace").decode(encoding)
        print(message, file=stream, flush=True)
    except OSError:
        with open(os.devnull, "wb") as sink:
            os.dup2(sink.fileno(), stream.fileno())
        raise


def parse(argv, args):
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False, exit_on_error=False)
    parser.add_argument("manifest", nargs="?")
    parser.add_argument("--lang", choices=("en", "zh"))
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--html")
    parser.add_argument("--dump-json")
    parser.add_argument("--segments-csv")
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("--version", action="store_true")
    try:
        _, extra = parser.parse_known_args(argv, namespace=args)
    except argparse.ArgumentError as exc:
        code = {
            "--lang": "language", "--html": "html_extension",
            "--dump-json": "json_extension", "--segments-csv": "segments_csv_extension",
        }.get(exc.argument_name, "arguments")
        raise Invalid(code) from exc
    if extra:
        raise Invalid("arguments")
    if not (args.manifest or args.help or args.version):
        raise Invalid("no_manifest")


def check_output(value, extension, extension_code, exists_code, directory_code):
    """Reject obvious output path problems before scanning. Publication checks races."""
    if os.path.splitext(value)[1].lower() != extension:
        raise Invalid(extension_code)
    path = Path(value)
    if os.path.lexists(path):
        raise Invalid(exists_code)
    if not path.parent.is_dir():
        raise Invalid(directory_code)
    return path


def check_html(value):
    """Reject obvious problems before scanning. Publication still checks for races."""
    return check_output(value, ".html", "html_extension", "html_exists", "html_directory")


def publish_output(action, exists_code, write_code):
    try:
        action()
    except Invalid:
        raise
    except FileExistsError as exc:
        raise Invalid(exists_code) from exc
    except (OSError, UnicodeError) as exc:
        raise Invalid(write_code) from exc


def run(args):
    if args.help:
        emit(sys.stdout, HELP[args.lang == "zh"])
        return 0
    if args.version:
        emit(sys.stdout, f"Export Window Proof {__version__}")
        return 0
    dump_value = getattr(args, "dump_json", None)
    csv_value = getattr(args, "segments_csv", None)
    try:
        # Preflight every requested destination before scanning or writing any file.
        html_path = check_html(args.html) if args.html is not None else None
        json_path = check_output(dump_value, ".json", "json_extension",
                                 "json_exists", "json_directory") if dump_value is not None else None
        csv_path = check_output(csv_value, ".csv", "segments_csv_extension",
                                "segments_csv_exists", "segments_csv_directory") if csv_value is not None else None
        # Path drops trailing directory separators and final dot components.
        if os.path.basename(args.manifest) in ("", "."):
            raise Invalid("manifest_file")
        result = audit(load_plan(Path(args.manifest)))
        # Render everything before publication so a rendering failure leaves no new files.
        page = html_report(result, args.lang) if html_path else None
        payload = json.dumps(result, ensure_ascii=True, separators=(",", ":")) if json_path else None
        csv_text = segments_csv(result) if csv_path else None
    except Invalid:
        raise
    except FileExistsError as exc:
        raise Invalid("html_exists") from exc
    except (OSError, UnicodeError) as exc:
        raise Invalid("html_write") from exc

    jobs = []
    if html_path:
        jobs.append((lambda: save_html(html_path, page), "html_exists", "html_write"))
    if json_path:
        jobs.append((
            lambda: save_new_text(json_path, payload, encoding="utf-8", newline="\n",
                                  unsupported_code="json_unsupported"),
            "json_exists", "json_write",
        ))
    if csv_path:
        jobs.append((
            lambda: save_new_text(csv_path, csv_text, encoding="utf-8-sig", newline="",
                                  unsupported_code="segments_csv_unsupported"),
            "segments_csv_exists", "segments_csv_write",
        ))
    for action, exists_code, write_code in jobs:
        publish_output(action, exists_code, write_code)

    output = (json.dumps(result, ensure_ascii=True, separators=(",", ":"))
              if args.json else text_report(result, args.lang))
    emit(sys.stdout, output)
    return 1 if result["status"] == "review" else 0


def main(argv=None):
    args = argparse.Namespace(lang="en", json=False)
    parsed = False
    try:
        parse(argv, args)
        parsed = True
        return run(args)
    except Invalid as exc:
        error = exc
    except KeyboardInterrupt:
        error = Invalid("interrupted")
    except (OSError, UnicodeError):
        error = Invalid("stdout")
    if parsed and args.json:
        message = json.dumps({"schema": 1, "status": "invalid", "error": str(error)})
    else:
        prefix = "无法完成核对" if args.lang == "zh" else "Invalid"
        message = f"{prefix} | {error.message(args.lang)}"
    try:
        emit(sys.stderr, message)
    except (OSError, UnicodeError):
        pass
    return 130 if error.code == "interrupted" else 2


if __name__ == "__main__":
    sys.exit(main())
