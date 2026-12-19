"""Command-line interface. Only a new, explicitly requested HTML file is written."""

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .audit import audit
from .delivery import save_html
from .diagnostics import Invalid
from .plan import load_plan
from .report import html_report, text_report

HELP = ("""Check CSV export windows and event IDs locally. No merging or row edits.

  python3 -m windowproof PLAN.json [--lang en|zh] [--json] [--html NEW.html]

PLAN.json         UTF-8 JSON manifest with a target, time zone and batch windows
--lang en|zh      Language for help, text diagnostics and reports (default en)
--json            Print all findings as JSON. JSON diagnostics stay in English.
--html NEW.html   Also save an offline report. Existing files are never replaced.
-h, --help        Show help
--version         Show version

Try the examples from the directory containing windowproof/ and examples/.
  python3 -m windowproof examples/clean.json
  python3 -m windowproof examples/review.json --html review.html

Exit codes   0 clean   1 review   2 invalid input or I/O error   130 interrupted""",
"""在本地核对 CSV 导出时间窗和事件 ID。原始文件保持不变。

  python3 -m windowproof PLAN.json [--lang en|zh] [--json] [--html NEW.html]

PLAN.json         UTF-8 JSON 清单，填写目标范围、时区和每批导出时间窗
--lang en|zh      帮助、文本错误和报告的语言，默认英文
--json            输出全部问题及行号。JSON 字段和错误详情始终用英文。
--html NEW.html   另存一份离线网页报告，已有文件不会被覆盖
-h, --help        查看帮助
--version         查看版本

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
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("--version", action="store_true")
    try:
        _, extra = parser.parse_known_args(argv, namespace=args)
    except argparse.ArgumentError as exc:
        code = {"--lang": "language", "--html": "html_extension"}.get(exc.argument_name, "arguments")
        raise Invalid(code) from exc
    if extra:
        raise Invalid("arguments")
    if not (args.manifest or args.help or args.version):
        raise Invalid("no_manifest")


def check_html(value):
    """Reject obvious problems before scanning. Publication still checks for races."""
    if os.path.splitext(value)[1].lower() != ".html":
        raise Invalid("html_extension")
    path = Path(value)
    if os.path.lexists(path):
        raise Invalid("html_exists")
    if not path.parent.is_dir():
        raise Invalid("html_directory")
    return path


def run(args):
    if args.help:
        emit(sys.stdout, HELP[args.lang == "zh"])
        return 0
    if args.version:
        emit(sys.stdout, f"Export Window Proof {__version__}")
        return 0
    try:
        path = check_html(args.html) if args.html is not None else None
        # Path drops trailing directory separators and final dot components.
        if os.path.basename(args.manifest) in ("", "."):
            raise Invalid("manifest_file")
        result = audit(load_plan(Path(args.manifest)))
        if path:
            save_html(path, html_report(result, args.lang))
    except FileExistsError as exc:
        raise Invalid("html_exists") from exc
    except (OSError, UnicodeError) as exc:
        raise Invalid("html_write") from exc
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
