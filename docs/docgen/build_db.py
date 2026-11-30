"""生成《04 数据库设计说明书》，字段表直接从建表脚本和字段字典里取，避免手抄出错。"""

import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common import (PROJECT, bullets, caption, fill_cover, h1, h2,
                    open_template, p, reset_body, table)

ROOT = Path(r"D:\PythonProject2\BI_flatform")
OUT = ROOT / "docs" / "提交材料" / "04.数据库设计说明书.docx"

TABLE_TITLES = {
    "enterprise": "企业",
    "department": "部门",
    "user": "用户",
    "datasource": "数据源",
    "sales_order": "销售明细",
    "sales_target": "销售目标",
    "metric": "业务指标",
    "data_dictionary": "字段字典",
    "report": "分析报告",
    "faq": "常见问题",
    "knowledge_rule": "口径规则",
    "report_revision": "报告版本",
    "query_log": "问数日志",
    "audit_log": "审计日志",
}


def parse_schema():
    text = (ROOT / "db" / "schema.sql").read_text(encoding="utf-8")
    tables = []
    for match in re.finditer(r"CREATE TABLE IF NOT EXISTS (\w+) \((.*?)\n\);", text, re.S):
        name, body = match.group(1), match.group(2)
        fields, foreign = [], []
        for raw in body.splitlines():
            line = raw.strip().rstrip(",")
            if not line or line.startswith("--"):
                continue
            if line.upper().startswith("FOREIGN KEY"):
                found = re.search(r"FOREIGN KEY \((\w+)\) REFERENCES (\w+)", line)
                if found:
                    foreign.append((found.group(1), found.group(2)))
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            column, ctype = parts[0], parts[1]
            upper = line.upper()
            fields.append({
                "column": column,
                "type": ctype,
                "notnull": "NOT NULL" in upper,
                "pk": "PRIMARY KEY" in upper,
                "auto": "AUTOINCREMENT" in upper,
            })
        for column, ref in foreign:
            for item in fields:
                if item["column"] == column:
                    item["fk"] = f"{ref}.id"
        tables.append({"name": name, "fields": fields})
    return tables


def field_names():
    conn = sqlite3.connect(str(ROOT / "db" / "bi.db"))
    try:
        rows = conn.execute(
            "SELECT table_name, column_name, comment FROM data_dictionary"
        ).fetchall()
    finally:
        conn.close()
    return {(table, column): desc for table, column, desc in rows}


def build():
    doc = open_template("4.数据库设计说明书")
    fill_cover(doc, "数据库设计说明书", "004")
    reset_body(doc)

    h1(doc, "1 引言")

    h2(doc, "1.1 编写目的")
    p(doc, "本文说明智能BI数据洞察与报告生成平台的数据库设计，包括表结构、字段含义、"
           "主外键关系和权限控制方式。开发时以本文和 db/schema.sql 为准，两边不一致时"
           "先改建表脚本，再同步修改本文。")

    h2(doc, "1.2 背景")
    p(doc, "系统面向企业经营数据分析场景，数据来源是企业销售明细和月度销售目标两张事实表，"
           "外围是用户、部门、指标、报告等管理类表。演示环境使用 SQLite，单文件放在 db/bi.db，"
           "随项目一起提交；正式环境可切换到 MySQL 8.0，表结构由 schema_mysql.sql 创建，字段保持一致。")

    h2(doc, "1.3 参考资料")
    bullets(doc, [
        "《智能BI数据洞察与报告生成平台》综合实训任务书",
        "db/schema.sql（SQLite 建表脚本）",
        "db/schema_mysql.sql（MySQL 建表脚本）",
        "backend/app/rag/knowledge.py（字段字典的种子数据）",
    ])

    h1(doc, "2 外部设计")

    h2(doc, "2.1 类型划分")
    p(doc, "十四张表按用途分成四类：租户与权限类包括企业、部门和用户；数据源类包括数据源登记、"
           "销售明细和销售目标；分析配置类包括业务指标、字段字典、常见问题和口径规则；"
           "运行记录类包括分析报告、报告版本、问数日志和审计日志。")

    h2(doc, "2.2 标识符和约定")
    p(doc, "表名和字段名统一用小写英文加下划线，不使用复数形式。主键统一叫 id，"
           "自增整数；外键统一叫“表名_id”，例如 enterprise_id、department_id。"
           "金额字段以元为单位，用 REAL 存储；比率字段存小数，例如毛利率 0.3472 表示 34.72%；"
           "日期字段用 TEXT 存 YYYY-MM-DD，月份用 TEXT 存 YYYY-MM；状态字段用 INTEGER，"
           "1 表示正常、0 表示停用，不用字符串。")

    h2(doc, "2.3 数据库表设计格式说明")
    p(doc, "下文每张表先给一行说明，再用表格列出字段。字段表六列分别是中文名、字段名、"
           "类型、是否允许为空、是否主键、外键指向。类型按 SQLite 的写法给出，"
           "MySQL 版对应为 INT、VARCHAR、DECIMAL、DATETIME 等。")

    h2(doc, "2.4 支持软件")
    table(doc, ["项目", "演示环境", "正式环境"], [
        ["数据库", "SQLite 3", "MySQL 8.0"],
        ["驱动", "Python 内置 sqlite3", "pymysql 1.1"],
        ["字符集", "UTF-8", "utf8mb4"],
        ["连接方式", "本地文件 db/bi.db", "TCP 3306，独立只读账号"],
        ["外键", "PRAGMA foreign_keys=ON", "InnoDB 外键约束"],
    ], widths=[3.0, 6.0, 6.6])

    h1(doc, "3 结构设计")
    p(doc, "下面按“租户与权限、数据源、分析配置、运行记录”的顺序逐表说明。"
           "字段中文名取自后台维护的字段字典，和页面上的说明保持一致。")

    names = field_names()
    order = ["enterprise", "department", "user", "datasource",
             "sales_order", "sales_target", "metric", "data_dictionary",
             "faq", "knowledge_rule", "report", "report_revision",
             "query_log", "audit_log"]
    parsed = {item["name"]: item for item in parse_schema()}

    for index, table_name in enumerate(order, start=1):
        item = parsed.get(table_name)
        if not item:
            continue
        title = TABLE_TITLES.get(table_name, table_name)
        h2(doc, f"3.{index} {title}表（{table_name}）")
        rows = []
        for field in item["fields"]:
            # 字段字典里的 comment 是完整说明，表格第一列只要一个短名
            desc = names.get((table_name, field["column"]), "")
            short = re.split(r"[，,。；;/、]", desc)[0].strip()[:14] if desc else ""
            rows.append([
                short,
                field["column"],
                field["type"],
                "否" if field["notnull"] else "是",
                "是" if field["pk"] else "",
                field.get("fk", ""),
            ])
        table(doc, ["字段中文名", "字段名", "类型", "允许为空", "主键", "外键"],
              rows, widths=[3.4, 3.2, 2.0, 1.6, 1.0, 2.8], font_size=8)
        caption(doc, f"表 3-{index} {title}表字段")

    h1(doc, "4 角色与权限")
    p(doc, "数据权限靠两层控制：接口层用角色判断能不能进，服务层用 enterprise_id 过滤能看到哪些行。"
           "普通账号即使改请求参数，也查不到其他企业的数据。")
    table(doc, ["角色", "可访问的数据", "典型操作"], [
        ["admin 系统管理员", "所属企业全部数据，外加盟主后台", "维护企业/部门/用户/指标/字典/FAQ/规则，查看审计日志"],
        ["analyst 数据分析师", "所属企业的销售数据与本人问数记录", "看看板、问数、生成和编辑自己的报告"],
        ["manager 业务管理者", "所属企业的销售数据与本人问数记录", "看看板、问数、查看同事报告但只读"],
    ], widths=[3.4, 6.2, 6.0])

    h1(doc, "5 设计与实现说明")
    p(doc, "建表脚本里所有外键都显式声明，SQLite 连接打开时必须执行 PRAGMA foreign_keys=ON，"
           "否则外键不生效。查询连接另外挂 authorizer，只允许 SELECT 和白名单表，"
           "从数据库层面再挡一次写操作和越权表访问。")
    p(doc, "销售明细表数据量约两万行，按 enterprise_id 和 order_date 建了索引，"
           "看板和问数的按月聚合走索引后单次查询在几十毫秒内。"
           "问数日志和审计日志只增不改，后台页面只提供查询和删除，不提供编辑。")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT))
    print("saved", OUT)


if __name__ == "__main__":
    build()
