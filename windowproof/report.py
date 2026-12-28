"""Human views of the same JSON-ready facts. Only batch labels identify inputs."""

import csv
import io
from datetime import datetime
from html import escape
from pathlib import Path

from .audit import ISSUE_LINES_LIMIT
from .plan import zone_for

LABELS = {
    "title": ("Export window audit", "分批导出核对"),
    "ok": ("OK", "通过"),
    "review": ("Review", "需复核"),
    "target": ("Target", "目标范围"),
    "rows": ("Rows", "记录数"),
    "batches": ("Batches", "批次"),
    "counts": ("{batches} batches  /  {rows} rows", "{batches} 个批次  /  {rows} 条记录"),
    "single": ("Covered once", "单次覆盖"),
    "gap": ("Gap", "断档"),
    "overlap": ("Overlap", "重叠"),
    "outside": ("Outside target", "超出目标"),
    "segments": ("Declared coverage", "声明窗口覆盖"),
    "segment": ("Coverage", "覆盖情况"),
    "interval": ("Interval in UTC", "UTC 区间"),
    "duration": ("Duration", "时长"),
    "nav": ("Report sections", "报告导航"),
    "back": ("Back to top", "返回顶部"),
    "request": ("Request these intervals", "补导区间"),
    "start": ("From (inclusive)", "起点（含）"),
    "end": ("To (exclusive)", "终点（不含）"),
    "declared": ("Declared window", "声明窗口"),
    "observed": ("First and last timestamps", "最早与最晚时间"),
    "inside": ("In window / rows", "窗内行数 / 总行数"),
    "shared": ("Shared time", "重叠时长"),
    "lines": ("lines", "行号"),
    "empty": ("Header only. Confirm that no events were expected.", "仅有表头，请确认该批确实没有事件。"),
    "ambiguous_time": ("Repeated local hour. Confirm the UTC offset.", "本地时间重复出现，请核实 UTC 偏移。"),
    "nonexistent_time": ("Skipped local time. Check the source clock.", "本地时间不存在，请核实源系统时钟。"),
    "invalid_time": ("Missing or invalid timestamp. Check the format.", "时间戳缺失或格式无效，请核实原值。"),
    "offset_mismatch": ("Offset disagrees with the zone. Check the export settings.", "偏移与时区不符，请检查导出设置。"),
    "outside_window": ("Outside the batch. Check the filter and end boundary.", "记录落在本批窗口外，请核对筛选条件和结束边界。"),
    "missing_id": ("Blank ID. Obtain a stable event key.", "缺少 ID，请从源系统获取稳定的事件标识。"),
    "ids": ("Repeated IDs", "重复 ID"),
    "unique": ("Distinct IDs", "不同 ID 数"),
    "cross": ("Across batches", "跨批重复"),
    "within": ("Within a batch", "批内重复"),
    "affected": ("Rows with repeated IDs", "重复 ID 涉及行数"),
    "group": ("Group", "组"),
    "policy": ("UTC unless an offset is shown. Start included, end excluded.", "除标有偏移的时间外，均为 UTC。窗口含起点、不含终点。"),
    "scope": ("Coverage comes from the requested windows. Even a clean result cannot prove that the source returned every event.",
              "覆盖按导出时填写的窗口计算。即使核对通过，也无法证明源系统已返回所有事件。"),
    "reexport": ("Request the missing intervals. Check the filters of the overlapping batches.",
                 "请补导断档区间，并核对重叠各批的筛选条件。"),
    "checkgap": ("Request the missing intervals below.", "请补导下方的断档区间。"),
    "checkoverlap": ("Check the filters of the overlapping batches.", "请核对重叠各批的筛选条件。"),
    "checkoutside": ("Check the target and any windows extending beyond it.", "请核对目标范围及超出范围的窗口。"),
    "checkrows": ("Review the marked batches and source lines below.", "请按下方批次和行号回查源文件。"),
    "clean": ("Every interval is covered once. No row or ID issues found.", "窗口无缝覆盖目标范围，未发现记录或 ID 异常。"),
    "guide": ("Line numbers start at 1 and point to the first physical line of each record. Compare repeats before taking action.",
              "行号从 1 开始，指向记录在 CSV 中的首个物理行。请核对重复记录的含义，再决定如何处理。"),
    "limit": ("Showing up to 10 groups and 10 lines per list. JSON keeps up to 100 line samples per code; see issue_totals.",
              "最多展示 10 组，每处最多列出 10 个行号。使用 --json 查看全部位置。"),
    "sample_note": (
        "Only the first {limit} line-number samples are listed for truncated codes; "
        "the count in parentheses is exact.",
        "截断的问题仅列前 {limit} 个行号样本；括号内为精确问题数。"),
}


def duration(us):
    seconds, fraction = divmod(us, 1_000_000)
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    tail = f".{fraction:06d}".rstrip("0") if fraction else ""
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{tail}"


def interval(item):
    return f"[{item['start']}, {item['end']})"


def local_gaps(report):
    """Give operators the original target clock, including both sides of a fold."""
    cov = report["coverage"]
    if not cov["gap_us"] or report["timezone"] == "UTC":
        return []
    zone = zone_for(report["timezone"], "manifest")
    gaps = []
    for part in cov["segments"]:
        if part["kind"] != "gap":
            continue
        try:
            pair = [datetime.fromisoformat(part[k].replace("Z", "+00:00")).astimezone(zone)
                    for k in ("start", "end")]
        except OverflowError:
            return []  # Keep the full UTC table if a local date falls outside years 1–9999.
        if any(value.utcoffset().total_seconds() % 60 for value in pair):
            return []  # Historical sub-minute offsets cannot be pasted into a plan.
        gaps.append(tuple(value.isoformat() for value in pair))
    return gaps


def lines(numbers):
    return ", ".join(map(str, numbers[:10])) + (" …" if len(numbers) > 10 else "")


def action(report):
    cov = report["coverage"]
    if cov["gap_us"]:
        return "reexport" if cov["overlap_us"] else "checkgap"
    if cov["overlap_us"]:
        return "checkoverlap"
    if cov["outside_us"]:
        return "checkoutside"
    return "clean" if report["status"] == "ok" else "checkrows"


def issues(item, tr):
    if not item["rows"]:
        yield tr("empty")
    totals = item.get("issue_totals", {})
    for code, places in item["issues"].items():
        yield f"{tr(code)}  ({totals.get(code, len(places))})  {tr('lines')} {lines(places)}"


def _csv_cell(value):
    text = str(value)
    if text.lstrip(" ").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def segments_csv(report):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(("start", "end", "duration_us", "kind", "batches"))
    for part in report["coverage"]["segments"]:
        writer.writerow((
            _csv_cell(part["start"]), _csv_cell(part["end"]), part["duration_us"],
            _csv_cell(part["kind"]), _csv_cell("|".join(part["batches"])),
        ))
    return stream.getvalue()


def id_summary(ids, tr):
    keys = (("unique", "distinct_ids"), ("ids", "repeated_ids"),
            ("cross", "cross_ids"), ("within", "within_ids"))
    return "  ·  ".join(f"{tr(label)} {ids[key]}" for label, key in keys)


def groups(ids, tr):
    for n, group in enumerate(ids["groups"][:10], 1):
        places = "  /  ".join(f"{name} {tr('lines')} {lines(pos)}" for name, pos in group.items())
        yield f"{tr('group')} {n}   {places}"


def text_report(report, lang):
    tr = lambda k: LABELS[k][lang == "zh"]
    cov, ids = report["coverage"], report["ids"]
    output = [
        f"{tr('title')}  |  {tr(report['status'])}  ·  {report['timezone']}",
        f"{tr('target')}  {interval(cov)}  {duration(cov['duration_us'])}",
        tr("policy"), tr(action(report)),
        "  ·  ".join(f"{tr(k)} {duration(cov[k + '_us'])}"
                     for k in ("single", "overlap", "gap", "outside")),
    ]
    gaps = local_gaps(report)
    if gaps:
        output.append(f"{tr('request')}  ·  {report['timezone']}")
        output.extend(f"  [{start}, {end})" for start, end in gaps)
    printed_heading = False
    for piece in cov["segments"]:
        if piece["kind"] != "single":
            if not printed_heading:
                output.append(tr("interval"))
                printed_heading = True
            output.append(f"  {tr(piece['kind'])}  {interval(piece)}  {' + '.join(piece['batches'])}".rstrip())
    output.extend(["", f"{tr('batches')} {len(report['batches'])}  ·  {tr('rows')} {report['rows']}"])
    for b in report["batches"]:
        output.extend([
            f"{b['name']}  {tr(b['status'])}  {b['timezone']}  {interval(b)}",
            f"  {tr('inside')}  {b['inside_rows']}/{b['rows']}  ·  {tr('shared')} {duration(b['shared_us'])}"
            f"  ·  {tr('outside')} {duration(b['outside_us'])}  ·  {tr('affected')} {b['repeated_rows']}",
            f"  {tr('observed')}  {b['observed_min'] or '—'}  /  {b['observed_max'] or '—'}",
        ])
        output.extend(f"  {issue}" for issue in issues(b, tr))
        if b.get("issues_truncated"):
            output.append(f"  {tr('sample_note').format(limit=ISSUE_LINES_LIMIT)}")
    output.extend(["", id_summary(ids, tr), *groups(ids, tr), tr("guide"), tr("limit"), tr("scope")])
    return "\n".join(output)


def date_pair(first, last):
    if first is None:
        return "—"
    return f'<time>{first}</time><time>{last}</time>'


def html_report(report, lang):
    tr = lambda k: LABELS[k][lang == "zh"]
    cov, ids = report["coverage"], report["ids"]
    style = Path(__file__).with_name("report.css").read_text(encoding="utf-8")
    status = report["status"]
    doc = [
        '<!doctype html>',
        f'<html lang="{"zh-CN" if lang == "zh" else "en"}"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
        f'<title>{tr("title")} · {tr(status)}</title><style>{style}</style></head><body><main id="top" tabindex="-1">',
        '<header><strong><i></i> EXPORT WINDOW PROOF</strong>'
        f'<span>{tr("counts").format(batches=len(report["batches"]), rows=report["rows"])}</span></header>',
        f'<div class="heading"><h1>{tr("title")}</h1><b class="{status}">{tr(status)}</b></div>',
        f'<p class="action">{tr(action(report))}</p><p>{tr("scope")}</p>',
        f'<nav aria-label="{tr("nav")}"><a href="#coverage">{tr("segments")}</a>'
        f'<a href="#batches">{tr("batches")} · {len(report["batches"])}</a>'
        f'<a href="#ids">{tr("ids")} · {ids["repeated_ids"]}</a></nav>',
        f'<section id="coverage" tabindex="-1"><h2>01 &nbsp; {tr("segments")}</h2>',
        f'<p>{tr("target")} &nbsp; {escape(report["timezone"])} · {duration(cov["duration_us"])}'
        f' &nbsp; / &nbsp; {tr("policy")}</p><div class="metrics">',
    ]
    for kind in ("single", "overlap", "gap", "outside"):
        doc.append(f'<div><span><i class="{kind}"></i>{tr(kind)}</span>'
                   f'<strong>{duration(cov[kind + "_us"])}</strong></div>')
    doc.append('</div><div class="track" aria-hidden="true">')
    for part in cov["segments"]:
        if part["kind"] != "outside":
            doc.append(f'<div class="{part["kind"]}" style="flex:{part["duration_us"]}"></div>')
    doc.append(f'</div><div class="axis"><time>{cov["start"]}</time><time>{cov["end"]}</time></div>')
    gaps = local_gaps(report)
    if gaps:
        doc.append(f'<aside><strong>{tr("request")} · {escape(report["timezone"])}</strong>')
        for start, end in gaps:
            doc.append(f'<dl><div><dt>{tr("start")}</dt><dd>{start}</dd></div>'
                       f'<div><dt>{tr("end")}</dt><dd>{end}</dd></div></dl>')
        doc.append('</aside>')
    doc.append(f'<div class="scroll" tabindex="0" role="region" aria-label="{tr("interval")}"><table><thead><tr>')
    for key in ("segment", "interval", "duration", "batches"):
        doc.append(f'<th scope="col">{tr(key)}</th>')
    doc.append('</tr></thead><tbody>')
    for part in cov["segments"]:
        members = " + ".join(escape(name) for name in part["batches"]) or "—"
        doc.append(f'<tr><th scope="row"><i class="{part["kind"]}"></i>{tr(part["kind"])}</th>'
                   f'<td>{date_pair(part["start"], part["end"])}</td>'
                   f'<td class="num">{duration(part["duration_us"])}</td><td>{members}</td></tr>')
    doc.append(f'</tbody></table></div></section><section id="batches" tabindex="-1"><h2>02 &nbsp; {tr("batches")}</h2>')
    for b in report["batches"]:
        doc.append(f'<article><div class="heading"><h3>{escape(b["name"])}</h3>'
                   f'<b class="{b["status"]}">{tr(b["status"])}</b><span>{escape(b["timezone"])}</span></div>'
                   '<dl>')
        for key, value in (
            ("declared", date_pair(b["start"], b["end"])),
            ("observed", date_pair(b["observed_min"], b["observed_max"])),
            ("inside", f'{b["inside_rows"]} / {b["rows"]}'),
            ("affected", str(b["repeated_rows"])),
        ):
            doc.append(f'<div><dt>{tr(key)}</dt><dd>{value}</dd></div>')
        doc.append(f'</dl><p>{tr("shared")} {duration(b["shared_us"])} &nbsp; · &nbsp; '
                   f'{tr("outside")} {duration(b["outside_us"])} &nbsp; · &nbsp; '
                   f'{tr("cross")} {b["cross_ids"]} &nbsp; · &nbsp; {tr("within")} {b["within_ids"]}</p>')
        doc.extend(f'<p class="note">{escape(issue)}</p>' for issue in issues(b, tr))
        if b.get("issues_truncated"):
            note = escape(tr("sample_note").format(limit=ISSUE_LINES_LIMIT))
            doc.append(f'<p class="note">{note}</p>')
        doc.append('</article>')
    doc.extend([f'</section><section id="ids" tabindex="-1"><h2>03 &nbsp; {tr("ids")}</h2>',
                f'<strong>{id_summary(ids, tr)}</strong>'])
    doc.extend(f'<p class="note">{escape(group)}</p>' for group in groups(ids, tr))
    doc.extend([f'<p>{tr("guide")}</p><p>{tr("limit")}</p></section>',
                f'<footer>Export Window Proof &nbsp; / &nbsp; v{report["version"]}'
                f'<a href="#top">{tr("back")} ↑</a></footer>',
                '</main></body></html>'])
    return "\n".join(doc)
