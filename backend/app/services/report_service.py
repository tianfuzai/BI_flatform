"""报告生成与 Word 导出。

报告内容先拼成 Markdown 存库（方便前端预览），导出时再按行解析成 docx，
标题、表格、要点都能保留，答辩时可以直接打印。
"""

from datetime import date, datetime

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, Cm
from docx.oxml.ns import qn

from .. import config
from ..db import db
from ..llm.client import llm
from ..llm.prompts import REPORT_SYSTEM, SUGGESTION_SYSTEM
from . import anomaly_service, metric_service, periods, query_service


def _conclusion(overview: dict, anomalies: list[dict], region: dict, today: date) -> str:
    cards = {c["code"]: c for c in overview["cards"]}
    gmv = cards.get("gmv", {})
    completion = overview["target"]["completion"]
    top_region = region["rows"][0] if region["rows"] else None

    parts = [f"{overview['period_label']}销售额 {gmv.get('display', '—')}"]
    if completion is not None:
        parts.append(f"月度目标完成率 {completion}%")
    if top_region:
        parts.append(f"{top_region['name']}贡献最高，占 {top_region['share']}%")
    text = "，".join(parts) + "。"

    if anomalies:
        first = anomalies[0]
        text += f"需要重点关注 {first['month']} 的波动：{first['text']}"
    else:
        text += "近 12 个月未发现明显异常。"

    # 结论与建议分两段用两套提示词：REPORT_SYSTEM 写结论，SUGGESTION_SYSTEM 写行动建议。
    # 无 key 时各回退到规则文字，保证离线演示也有完整结论。
    if llm.available:
        prompt = (
            f"本期概览：{overview['cards']}\n目标：{overview['target']}\n"
            f"区域分布：{region['rows'][:3]}\n异常：{anomalies[:1]}\n"
            "请写一段经营结论。"
        )
        extra = llm.chat(REPORT_SYSTEM, prompt, temperature=0.4, max_tokens=300)
        if extra:
            text += "\n\n" + extra.strip()

    text += "\n\n" + _suggestions(overview, anomalies, region)
    return text


def _suggestions(overview: dict, anomalies: list[dict], region: dict) -> str:
    """分析建议：默认规则兜底；配了 key 时用 SUGGESTION_SYSTEM 生成可落地的行动项。"""
    cards = {c["code"]: c for c in overview["cards"]}
    top_region = region["rows"][0] if region.get("rows") else None
    rule = []
    if anomalies:
        first = anomalies[0]
        rule.append(f"- 针对 {first['month']} 的波动：核查该期的促销活动、渠道投放和大客户订单，"
                    "确认是真实增长还是一次性订单带来的虚高。")
    if top_region:
        rule.append(f"- 保持 {top_region['name']} 的投放优势，同时观察其他区域是否有增长空间。")
    rule.append("- 继续跟踪毛利率与退货率变化，若连续两期偏离则复核口径与成本。")
    default = "\n".join(rule)

    if not llm.available:
        return default
    prompt = (
        f"核心指标：{[c.get('display') for c in overview['cards']]}\n"
        f"目标完成率：{overview['target'].get('completion')}\n"
        f"异常与归因：{anomalies[:1]}\n"
        f"结构分布：{region.get('rows', [])[:3]}\n"
        "请给出 2-3 条下一步行动建议。"
    )
    text = llm.chat(SUGGESTION_SYSTEM, prompt, temperature=0.4, max_tokens=250)
    return text.strip() if text else default


def generate(title: str, question: str = "", author: str = "系统", author_id: int | None = None,
             today: date | None = None) -> dict:
    """生成一份报告并落库，返回报告记录。"""
    if not author_id:
        raise PermissionError("缺少作者 id，无法生成报告")
    today = today or periods.demo_today()
    overview = metric_service.overview(today)
    trend = metric_service.trend("gmv", 12, today)
    region = metric_service.breakdown("gmv", "region", "current_month", today)
    channel = metric_service.breakdown("gmv", "channel", "current_month", today)
    anomalies = anomaly_service.scan("gmv", 12, today)

    lines: list[str] = [f"# {title}", ""]
    lines.append(f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"- 统计期间：{overview['period_label']}")
    lines.append(f"- 数据口径：销售额只统计已支付订单，金额单位为元，时间按下单日期归属")
    if question:
        lines.append(f"- 关联问题：{question}")
    lines.append("")

    lines.append("## 一、核心指标概览")
    lines.append("| 指标 | 本期 | 环比 | 同比 |")
    lines.append("| --- | --- | --- | --- |")
    for card in overview["cards"]:
        mom = f"{card['mom']:+.1f}%" if card["mom"] is not None else "—"
        yoy = f"{card['yoy']:+.1f}%" if card["yoy"] is not None else "—"
        lines.append(f"| {card['name']} | {card['display']} | {mom} | {yoy} |")
    lines.append("")

    lines.append("## 二、销售趋势")
    months = [c for c in trend["chart"]["categories"]]
    values = trend["chart"]["series"][0]["data"]
    if values:
        lines.append(f"近 12 个月销售额（万元）：{values[0]} → {values[-1]}，"
                     f"区间最高 {max(values)}（{months[values.index(max(values))]}），"
                     f"最低 {min(values)}（{months[values.index(min(values))]}）。")
    else:
        lines.append("近 12 个月没有可比数据。")
    lines.append("")

    lines.append("## 三、结构分析")
    region_rows = region.get("rows") or []
    channel_rows = channel.get("rows") or []
    if region_rows:
        second = region_rows[1]["name"] if len(region_rows) > 1 else "—"
        lines.append(f"区域：{region_rows[0]['name']}占比最高（{region_rows[0]['share']}%），其后为 {second}。")
    else:
        lines.append("区域：本期暂无销售数据。")
    if channel_rows:
        lines.append(f"渠道：{channel_rows[0]['name']}占比最高（{channel_rows[0]['share']}%）。")
    else:
        lines.append("渠道：本期暂无销售数据。")
    lines.append("")

    lines.append("## 四、异常与归因")
    if anomalies:
        for idx, item in enumerate(anomalies, 1):
            lines.append(f"{idx}. {item['text']}")
    else:
        lines.append("- 近 12 个月未检测到明显异常波动。")
    lines.append("")

    lines.append("## 五、结论与建议")
    conclusion = _conclusion(overview, anomalies, region, today)
    for paragraph in conclusion.split("\n\n"):
        lines.append(paragraph)
    lines.append("")

    content = "\n".join(lines)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    from ..deps import current_enterprise

    enterprise_id = current_enterprise.get()
    if not enterprise_id:
        raise PermissionError("缺少企业范围，无法生成报告")
    if not author_id:
        raise ValueError("缺少作者标识，无法生成报告")
    report_id = db.execute(
        "INSERT INTO report (title, enterprise_id, author_id, period, question, content_md, status, author, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (title, enterprise_id, author_id, overview["period_label"], question, content, "draft", author, now, now),
    )
    return get(report_id)


def get(report_id: int) -> dict | None:
    return db.query_one("SELECT * FROM report WHERE id = ?", (report_id,))


def save_revision(report: dict, editor: dict) -> int:
    """编辑前把旧正文存一份快照，误改可以回滚。"""
    return db.execute(
        "INSERT INTO report_revision (report_id, content_md, editor_id, editor, created_at)"
        " VALUES (?,?,?,?,?)",
        (report["id"], report.get("content_md") or "", editor.get("id"),
         editor.get("display_name") or editor.get("username") or "", _now()),
    )


def list_revisions(report_id: int, limit: int = 20) -> list[dict]:
    return db.query(
        "SELECT id, report_id, editor, created_at, length(content_md) AS content_length"
        " FROM report_revision WHERE report_id = ? ORDER BY id DESC LIMIT ?",
        (report_id, limit),
    )


def get_revision(report_id: int, revision_id: int) -> dict | None:
    return db.query_one(
        "SELECT id, report_id, content_md, editor, created_at FROM report_revision"
        " WHERE id = ? AND report_id = ?", (revision_id, report_id),
    )


def update(report_id: int, title: str | None = None, content_md: str | None = None,
           status: str | None = None) -> None:
    fields: dict = {}
    if title is not None:
        fields["title"] = title
    if content_md is not None:
        fields["content_md"] = content_md
    if status is not None:
        fields["status"] = status
    if not fields:
        return
    fields["updated_at"] = _now()
    assignments = ",".join(f"{key} = ?" for key in fields)
    db.execute(f"UPDATE report SET {assignments} WHERE id = ?", list(fields.values()) + [report_id])


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def list_reports(limit: int = 50, enterprise_id: int | None = None) -> list[dict]:
    if not enterprise_id:
        return []
    return db.query(
        "SELECT id, title, period, status, author, author_id, created_at, updated_at FROM report"
        " WHERE enterprise_id = ? ORDER BY id DESC LIMIT ?", (enterprise_id, limit),
    )


def delete(report_id: int) -> None:
    db.execute("DELETE FROM report WHERE id = ?", (report_id,))
    # 库里删了，导出的 docx 也一起清掉，避免 reports_out 越积越多
    try:
        (config.REPORT_OUT_DIR / f"report_{report_id}.docx").unlink(missing_ok=True)
    except OSError:
        pass


# ---------------- 导出 ----------------
def _set_font(run, size=10.5, bold=False):
    run.font.name = "宋体"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    run.font.size = Pt(size)
    run.bold = bold


def export_docx(report: dict) -> str:
    config.REPORT_OUT_DIR.mkdir(parents=True, exist_ok=True)
    doc = Document()

    style = doc.styles["Normal"]
    style.font.name = "宋体"
    style.font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    table_rows: list[list[str]] = []

    def flush_table():
        nonlocal table_rows
        if not table_rows:
            return
        cols = len(table_rows[0])
        table = doc.add_table(rows=0, cols=cols)
        table.style = "Table Grid"
        for r_index, row in enumerate(table_rows):
            cells = table.add_row().cells
            for c_index in range(cols):
                text = row[c_index] if c_index < len(row) else ""
                cells[c_index].text = text
                for paragraph in cells[c_index].paragraphs:
                    for run in paragraph.runs:
                        _set_font(run, 9, bold=(r_index == 0))
        doc.add_paragraph()
        table_rows = []

    for raw in (report["content_md"] or "").splitlines():
        line = raw.rstrip()
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(set(c) <= {"-", ":"} and c for c in cells):
                continue
            table_rows.append(cells)
            continue
        flush_table()

        if line.startswith("# "):
            title = doc.add_paragraph()
            title.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _set_font(title.add_run(line[2:].strip()), 18, bold=True)
        elif line.startswith("## "):
            doc.add_paragraph()
            _set_font(doc.add_paragraph().add_run(line[3:].strip()), 14, bold=True)
        elif line.startswith("- "):
            paragraph = doc.add_paragraph(style="List Bullet")
            _set_font(paragraph.add_run(line[2:].strip()))
        elif line.startswith(tuple(f"{i}. " for i in range(1, 10))):
            paragraph = doc.add_paragraph(style="List Number")
            _set_font(paragraph.add_run(line.split(". ", 1)[1]))
        elif line.strip():
            paragraph = doc.add_paragraph()
            paragraph.paragraph_format.first_line_indent = Cm(0.74)
            _set_font(paragraph.add_run(line.strip()))

    flush_table()
    path = config.REPORT_OUT_DIR / f"report_{report['id']}.docx"
    doc.save(path)
    return str(path)


