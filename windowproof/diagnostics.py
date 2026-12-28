"""Localized diagnostics. Keep paths, raw values and arbitrary field names out."""

MESSAGES = {
    "arguments": (
        "Check the options and supply one JSON manifest. Run python3 -m windowproof --help.",
        "请检查选项，并且只指定一份 JSON 清单。用 python3 -m windowproof --lang zh --help 查看用法。"),
    "language": (
        "Choose --lang en or --lang zh. Run python3 -m windowproof --help.",
        "请选择 --lang en 或 --lang zh。用 python3 -m windowproof --lang zh --help 查看用法。"),
    "no_manifest": (
        "Supply a JSON manifest with the export windows. Try the bundled example.\n"
        "  python3 -m windowproof examples/clean.json\n"
        "  python3 -m windowproof --help  (add --lang zh for Chinese)",
        "请指定包含导出时间窗的 JSON 清单。可先试用自带的示例。\n"
        "  python3 -m windowproof examples/clean.json --lang zh\n"
        "  python3 -m windowproof --lang zh --help"),
    "manifest_file": (
        "manifest must be a regular file. Check the path to your JSON plan, e.g. examples/clean.json.",
        "找不到清单文件，或路径指向目录。请检查 JSON 文件路径，例如 examples/clean.json。"),
    "input_access": (
        "{where} permission denied. Check read access to the file and access to its parent directories.",
        "{where} 权限不足。请检查文件的读取权限和上级目录的访问权限。"),
    "manifest_read": (
        "cannot read UTF-8 JSON manifest. Check the encoding, file permissions and JSON structure.",
        "无法读取 JSON 清单。请检查 UTF-8 编码、文件读取权限和 JSON 结构。"),
    "json_syntax": (
        "invalid JSON at line {line}, column {column}. Check quotes, commas and brackets.",
        "JSON 清单第 {line} 行第 {column} 列附近有语法错误。请检查双引号、逗号和括号。"),
    "duplicate_key": (
        "duplicate JSON key. Keep each field only once per object.",
        "JSON 字段名重复。每个对象内的同名字段只能出现一次。"),
    "fields_required": (
        "{where} requires {fields}. See examples/clean.json.",
        "{where} 必须包含 {fields}。请对照 examples/clean.json。"),
    "field_unknown": (
        "{where} has an unknown field. Check spelling against examples/clean.json.",
        "{where} 有未识别的字段。请对照 examples/clean.json 检查字段名。"),
    "label": (
        "{where} needs nonblank text without control characters.",
        "{where} 必须填写非空白文本，且不能含控制字符。"),
    "version": (
        'version must be integer 1. Remove any quotes around the number.',
        'version 必须是整数 1，数字两侧不要加引号。'),
    "columns_differ": (
        "id_column and time_column must differ. Use the exact CSV header names.",
        "id_column 和 time_column 不能相同。请分别填写 CSV 表头中的准确列名。"),
    "batches_empty": (
        "batches must be a nonempty array. Add one entry per CSV download.",
        "batches 必须为非空数组。请为每份已下载的 CSV 填写一项。"),
    "batch_name": (
        "{where}.name must be unique, trimmed and at most 64 characters.",
        "{where}.name 不得与其他批次重名，首尾不能有空白，长度不能超过 64 个字符。"),
    "zone_name": (
        "{where}.timezone needs an IANA zone such as Asia/Shanghai or UTC.",
        "{where}.timezone 请填写 IANA 时区名称，例如 Asia/Shanghai 或 UTC。"),
    "zone_unknown": (
        "{where}.timezone unknown or IANA data unavailable. Check the zone name "
        "and local tzdata. See docs/reference.md.",
        "{where}.timezone 无法识别或缺少 IANA 时区数据。请检查时区名和本机 tzdata，详见 docs/zh-CN.md。"),
    "invalid_time": (
        "{where} invalid_time. Check the date and time format, e.g. 2025-11-02T06:45Z.",
        "{where} 时间无效。请核对日期与时间格式，例如 2025-11-02T06:45Z。"),
    "ambiguous_time": (
        "{where} ambiguous_time. The clock repeated. Verify the UTC offset at the source and include it.",
        "{where} 本地时间重复出现。请向源系统确认 UTC 偏移并在时间末尾标明。"),
    "nonexistent_time": (
        "{where} nonexistent_time. The clock skipped this time. Verify the source filter and zone.",
        "{where} 在当地时钟跳过的时段内。请核对实际导出条件和时区。"),
    "offset_mismatch": (
        "{where} offset_mismatch. Verify the zone and UTC offset or use the confirmed UTC instant with Z.",
        "{where} 偏移与时区不符。请核实两者，或填写经确认的 UTC 时间并以 Z 结尾。"),
    "window_order": (
        "{where} needs start < end in UTC. Check the dates and offsets.",
        "{where} 换算为 UTC 后，start 必须早于 end。请核对日期和偏移。"),
    "csv_relative": (
        "{where}.file needs a relative .csv path under the manifest directory, e.g. data/events.csv.",
        "{where}.file 请填写相对清单目录的 .csv 路径，例如 data/events.csv。"),
    "csv_missing": (
        "{where}.file must be an existing local CSV under the manifest directory. Check the relative path.",
        "{where}.file 找不到可用的 CSV。请确认文件在清单目录或其子目录内，并核对相对路径。"),
    "csv_header": (
        "{batch} requires a nonempty, unique header. Give each column a distinct name.",
        "{batch} 的 CSV 表头缺失、列名为空或有重复。请核对第一条记录。"),
    "csv_columns": (
        "{batch} missing ID or timestamp column. Match id_column and time_column to the CSV header exactly.",
        "{batch} 缺少 ID 列或时间列。请检查 id_column、time_column 与 CSV 表头是否完全一致。"),
    "csv_width": (
        "{batch} line {line} wrong field count. Check commas, quotes and blank lines against the header.",
        "{batch} 第 {line} 行起的记录与表头列数不一致。请检查逗号、双引号和空行。"),
    "csv_nul": (
        "{batch} line {line} contains a NUL character. Check the export encoding and obtain a UTF-8 CSV.",
        "{batch} 第 {line} 行含 NUL 字符。请检查导出编码，重新获取 UTF-8 CSV。"),
    "csv_read": (
        "{batch} cannot read CSV near line {line}. Check file access and UTF-8 encoding.",
        "{batch} 在第 {line} 行附近无法读取 CSV。请检查读取权限和 UTF-8 编码。"),
    "csv_encoding": (
        "{batch} line {line} is not valid UTF-8. Export the CSV again in UTF-8.",
        "{batch} 第 {line} 行含无效的 UTF-8 字节。请按 UTF-8 编码重新导出 CSV。"),
    "csv_syntax": (
        "{batch} line {line} starts a malformed CSV record. Check quoting and double any embedded quotes.",
        "{batch} 第 {line} 行起的 CSV 记录格式有误。请检查双引号是否成对、字段内的双引号是否已转义。"),
    "csv_limit": (
        "{batch} line {line} exceeds the CSV field size limit. Check quoting and the length of each field.",
        "{batch} 第 {line} 行起的记录超出 CSV 单个字段长度限制。请检查双引号和字段长度。"),
    "csv_changed": (
        "{batch} CSV changed or became unavailable during the scan. Retry with a stable local copy.",
        "{batch} 的 CSV 在核对期间发生变化或无法访问。请等下载完成后，用固定的本地副本重试。"),
    "html_unsupported": (
        "--html needs hard link support on this filesystem. Choose a different local disk or omit --html.",
        "--html 所在文件系统不支持硬链接。请选择其他本地磁盘或省略 --html。"),
    "html_extension": (
        "--html needs a new .html file, e.g. --html audit.html.",
        "--html 需要新的 .html 文件名，例如 --html audit.html。"),
    "html_exists": (
        "--html destination exists. Choose a new filename or omit --html.",
        "--html 目标已存在。请换一个新文件名或省略 --html。"),
    "html_directory": (
        "--html needs an existing output directory. Create it first or choose another folder.",
        "--html 的输出目录不存在或无法访问。请先创建目录，或选择其他目录。"),
    "html_write": (
        "cannot create the HTML report. Check the output directory, permissions and free space.",
        "无法生成 HTML 报告。请检查输出目录、写入权限和可用空间。"),
    "json_extension": (
        "--dump-json needs a new .json file, e.g. --dump-json report.json.",
        "--dump-json 需要新的 .json 文件名，例如 --dump-json report.json。"),
    "json_exists": (
        "--dump-json destination exists. Choose a new filename or omit --dump-json.",
        "--dump-json 目标已存在。请换一个新文件名或省略 --dump-json。"),
    "json_directory": (
        "--dump-json needs an existing output directory. Create it first or choose another folder.",
        "--dump-json 的输出目录不存在或无法访问。请先创建目录，或选择其他目录。"),
    "json_write": (
        "cannot create the JSON report. Check the output directory, permissions and free space.",
        "无法生成 JSON 报告文件。请检查输出目录、写入权限和可用空间。"),
    "json_unsupported": (
        "--dump-json needs hard link support on this filesystem. Choose a different local disk or omit it.",
        "--dump-json 所在文件系统不支持硬链接。请选择其他本地磁盘或省略该参数。"),
    "segments_csv_extension": (
        "--segments-csv needs a new .csv file, e.g. --segments-csv segments.csv.",
        "--segments-csv 需要新的 .csv 文件名，例如 --segments-csv segments.csv。"),
    "segments_csv_exists": (
        "--segments-csv destination exists. Choose a new filename or omit --segments-csv.",
        "--segments-csv 目标已存在。请换一个新文件名或省略 --segments-csv。"),
    "segments_csv_directory": (
        "--segments-csv needs an existing output directory. Create it first or choose another folder.",
        "--segments-csv 的输出目录不存在或无法访问。请先创建目录，或选择其他目录。"),
    "segments_csv_write": (
        "cannot create the segments CSV. Check the output directory, permissions and free space.",
        "无法生成覆盖分段 CSV。请检查输出目录、写入权限和可用空间。"),
    "segments_csv_unsupported": (
        "--segments-csv needs hard link support on this filesystem. Choose a local disk or omit it.",
        "--segments-csv 所在文件系统不支持硬链接。请选择其他本地磁盘或省略该参数。"),
    "stdout": (
        "cannot write to standard output. Check the pipe or destination and retry.",
        "无法写入标准输出。请检查管道或输出位置后重试。"),
    "interrupted": (
        "Interrupted. Discard any partial terminal output.",
        "核对已中断。请丢弃未完成的终端输出。"),
}


class Invalid(ValueError):
    """An incomplete audit, with English diagnostics for machine-readable output."""

    def __init__(self, code, **values):
        self.code = code
        self.values = values
        super().__init__(self.message("en"))

    def message(self, lang):
        return MESSAGES[self.code][lang == "zh"].format(**self.values)
