"""知识库维护：字段字典、常见问题、业务规则统一落在库里。

任务书要求“指标与数据字典知识库”，这里把三类内容都做成可维护的表：
- data_dictionary：11 张表的字段说明，后台可增删改，检索器直接读；
- faq：常见分析问题，推荐问题从库里取，不再写死在页面；
- knowledge_rule：业务口径规则，改了不用重启。

旧库升级靠 ensure_schema() 和 seed_defaults()，两者都是幂等的，
服务启动时跑一次，已有数据不会重复插入。
"""

from datetime import datetime

from ..db import db


DEFAULT_RULES = [
    ("金额与单位", "所有金额字段单位为元，展示时按万元换算（除以 10000，保留两位）。成本取 sales_order.cost，只含商品成本，不含运费和营销费用。"),
    ("时间口径", "所有时间归属按下单日期 order_date 计算，不使用付款时间。本月指自然月 1 日到今天，近 N 个月含本月。"),
    ("订单状态口径", "paid 表示已支付，计入销售额和订单量；refund 表示已退款，不计入销售额，但计入退货率分子；pending 表示待支付，所有交易指标都排除。"),
    ("分析维度", "支持五个分析维度：区域（华东/华北/华南/西南/全国）、渠道（直营门店/电商平台/经销商/大客户）、品类（家用电器/数码配件/家居生活/个护美妆/食品饮料）、部门（五个事业部）、月份。"),
]

DEFAULT_FAQ = [
    ("本月销售额是多少", "gmv", "经营概览"),
    ("近6个月销售额趋势", "gmv", "趋势分析"),
    ("各区域的销售额排名", "gmv", "结构分析"),
    ("各渠道销售额占比", "gmv", "结构分析"),
    ("本月各品类的毛利率", "gross_margin", "盈利能力"),
    ("近3个月退货率变化", "refund_rate", "质量分析"),
    ("各部门的订单量", "orders", "结构分析"),
    ("2026年6月华南区域的销售额", "gmv", "异常复盘"),
    ("客单价最近有什么变化", "aov", "趋势分析"),
    ("哪个区域的毛利额最高", "gross_profit", "盈利能力"),
    ("本月活跃客户数是多少", "active_customers", "客户分析"),
    ("销量最高的品类是哪个", "units", "结构分析"),
]

# 覆盖 schema.sql 里全部 11 张表；已有条目按 (table_name, column_name) 去重
EXTRA_DICTIONARY = [
    ("enterprise", "id", "INTEGER", "企业主键，多租户隔离的最外层编号"),
    ("enterprise", "name", "TEXT", "企业名称，后台和报表里展示"),
    ("enterprise", "code", "TEXT", "企业编码，全局唯一，接口和导入时用来定位企业"),
    ("enterprise", "industry", "TEXT", "所属行业，用于同行业对比分析"),
    ("enterprise", "contact", "TEXT", "企业联系人及电话"),
    ("enterprise", "status", "INTEGER", "企业状态：1 正常 / 0 停用，停用后该企业账号无法登录"),
    ("enterprise", "created_at", "TEXT", "企业创建时间"),

    ("department", "id", "INTEGER", "部门主键"),
    ("department", "enterprise_id", "INTEGER", "所属企业编号，对应 enterprise.id"),
    ("department", "name", "TEXT", "部门（事业部）名称，销售明细里冗余一份"),
    ("department", "code", "TEXT", "部门编码，如 D01"),
    ("department", "manager", "TEXT", "部门负责人"),
    ("department", "parent_id", "INTEGER", "上级部门编号，0 表示一级部门"),
    ("department", "status", "INTEGER", "部门状态：1 启用 / 0 停用"),

    ("user", "id", "INTEGER", "用户主键，报告作者和审计日志都引用它"),
    ("user", "username", "TEXT", "登录账号，全局唯一"),
    ("user", "password_hash", "TEXT", "PBKDF2 密码哈希，任何接口都不返回"),
    ("user", "display_name", "TEXT", "显示名称，用于页面和报告作者展示"),
    ("user", "role", "TEXT", "角色：admin 管理员 / analyst 数据分析师 / manager 业务管理者"),
    ("user", "enterprise_id", "INTEGER", "所属企业，决定能看到哪些业务数据"),
    ("user", "department_id", "INTEGER", "所属部门，可为空"),
    ("user", "status", "INTEGER", "账号状态：1 启用 / 0 停用，停用后会话立即失效"),
    ("user", "token_version", "INTEGER", "会话版本，重置密码后加一，让旧 cookie 失效"),
    ("user", "created_at", "TEXT", "账号创建时间"),

    ("datasource", "id", "INTEGER", "数据源主键"),
    ("datasource", "enterprise_id", "INTEGER", "所属企业编号"),
    ("datasource", "name", "TEXT", "数据源名称，如“本地分析库”"),
    ("datasource", "type", "TEXT", "数据源类型：sqlite / mysql / api"),
    ("datasource", "host", "TEXT", "数据库主机地址"),
    ("datasource", "port", "INTEGER", "数据库端口，0 表示默认端口"),
    ("datasource", "db_name", "TEXT", "数据库名或文件路径"),
    ("datasource", "username", "TEXT", "连接账号，只读账号优先"),
    ("datasource", "status", "INTEGER", "数据源状态：1 启用 / 0 停用"),
    ("datasource", "description", "TEXT", "数据源用途说明"),
    ("datasource", "created_at", "TEXT", "登记时间"),

    ("sales_order", "id", "INTEGER", "销售明细行主键"),
    ("sales_order", "order_no", "TEXT", "订单号，同一订单多行商品时重复，统计订单量需去重"),
    ("sales_order", "order_date", "TEXT", "下单日期，格式 YYYY-MM-DD，所有时间口径都按它归属"),
    ("sales_order", "enterprise_id", "INTEGER", "所属企业，所有业务查询必须带这个条件"),
    ("sales_order", "department_id", "INTEGER", "所属事业部编号，对应 department.id"),
    ("sales_order", "department_name", "TEXT", "事业部名称，冗余字段，聚合时直接分组"),
    ("sales_order", "region", "TEXT", "销售区域：华东/华北/华南/西南/全国"),
    ("sales_order", "channel", "TEXT", "销售渠道：直营门店/电商平台/经销商/大客户"),
    ("sales_order", "category", "TEXT", "商品品类，共 5 个一级品类"),
    ("sales_order", "product", "TEXT", "商品名称"),
    ("sales_order", "customer", "TEXT", "客户编号，形如 客户0123"),
    ("sales_order", "quantity", "INTEGER", "购买件数"),
    ("sales_order", "unit_price", "REAL", "成交单价（元）"),
    ("sales_order", "amount", "REAL", "订单行成交金额 = 数量 × 单价（元）"),
    ("sales_order", "cost", "REAL", "订单行商品成本（元）"),
    ("sales_order", "status", "TEXT", "订单状态：paid 已支付 / refund 已退款 / pending 待支付"),

    ("sales_target", "id", "INTEGER", "月度目标主键"),
    ("sales_target", "enterprise_id", "INTEGER", "所属企业，目标完成率必须按企业加总"),
    ("sales_target", "department_id", "INTEGER", "目标归属部门"),
    ("sales_target", "month", "TEXT", "目标月份，格式 YYYY-MM"),
    ("sales_target", "target_amount", "REAL", "该部门当月销售目标（元）"),

    ("metric", "id", "INTEGER", "指标主键"),
    ("metric", "code", "TEXT", "指标编码，如 gmv，接口和 SQL 生成用它定位指标"),
    ("metric", "name", "TEXT", "指标中文名"),
    ("metric", "category", "TEXT", "指标分类：交易/盈利/客户/质量"),
    ("metric", "expr", "TEXT", "聚合表达式，问数生成 SQL 时直接引用"),
    ("metric", "table_name", "TEXT", "指标来源表，默认 sales_order"),
    ("metric", "base_where", "TEXT", "指标自带的口径过滤，如 status = 'paid'"),
    ("metric", "unit", "TEXT", "单位：元 / % / 单 / 件 / 人"),
    ("metric", "definition", "TEXT", "指标业务定义，进知识库供检索"),
    ("metric", "formula", "TEXT", "指标计算公式"),
    ("metric", "caliber", "TEXT", "统计口径说明，解释和报告里引用"),
    ("metric", "aliases", "TEXT", "别名，竖线分隔，问数匹配用"),
    ("metric", "dims", "TEXT", "可用分析维度，竖线分隔"),
    ("metric", "status", "INTEGER", "指标状态：1 启用 / 0 停用"),
    ("metric", "updated_at", "TEXT", "最后修改时间"),

    ("data_dictionary", "id", "INTEGER", "字典条目主键"),
    ("data_dictionary", "table_name", "TEXT", "字段所属数据表"),
    ("data_dictionary", "column_name", "TEXT", "字段名"),
    ("data_dictionary", "data_type", "TEXT", "字段类型"),
    ("data_dictionary", "comment", "TEXT", "字段含义说明，进检索语料"),

    ("report", "id", "INTEGER", "报告主键"),
    ("report", "title", "TEXT", "报告标题"),
    ("report", "enterprise_id", "INTEGER", "报告所属企业，可见性按它判断"),
    ("report", "author_id", "INTEGER", "作者用户编号，删除权限按它判断"),
    ("report", "period", "TEXT", "报告统计期间，如 2026年11月"),
    ("report", "question", "TEXT", "生成报告时关联的分析问题"),
    ("report", "content_md", "TEXT", "报告正文，Markdown 格式，可在线编辑"),
    ("report", "status", "TEXT", "报告状态：draft 草稿 / published 已发布"),
    ("report", "author", "TEXT", "作者显示名，仅展示用"),
    ("report", "created_at", "TEXT", "生成时间"),
    ("report", "updated_at", "TEXT", "最后编辑时间"),

    ("query_log", "id", "INTEGER", "问数日志主键"),
    ("query_log", "user_id", "INTEGER", "提问用户编号"),
    ("query_log", "question", "TEXT", "用户原始问题"),
    ("query_log", "metric_code", "TEXT", "识别出的指标编码"),
    ("query_log", "sql_text", "TEXT", "实际执行的只读 SQL"),
    ("query_log", "row_count", "INTEGER", "返回行数"),
    ("query_log", "elapsed_ms", "INTEGER", "整条链路耗时（毫秒）"),
    ("query_log", "status", "TEXT", "执行状态：ok / error"),
    ("query_log", "created_at", "TEXT", "提问时间"),

    ("audit_log", "id", "INTEGER", "审计日志主键"),
    ("audit_log", "user_id", "INTEGER", "操作人编号"),
    ("audit_log", "username", "TEXT", "操作人账号，冗余存一份便于追溯"),
    ("audit_log", "action", "TEXT", "动作：login / login_fail / create / update / delete / export"),
    ("audit_log", "resource", "TEXT", "操作对象，如 enterprises / reports"),
    ("audit_log", "item_id", "INTEGER", "对象记录编号"),
    ("audit_log", "detail", "TEXT", "操作说明"),
    ("audit_log", "ip", "TEXT", "来源 IP"),
    ("audit_log", "created_at", "TEXT", "操作时间"),
]

SQLITE_DDL = [
    """CREATE TABLE IF NOT EXISTS faq (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        question    TEXT    NOT NULL,
        metric_code TEXT,
        category    TEXT,
        hit_count   INTEGER NOT NULL DEFAULT 0,
        status      INTEGER NOT NULL DEFAULT 1,
        created_at  TEXT    NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS knowledge_rule (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        title       TEXT    NOT NULL,
        content     TEXT    NOT NULL,
        status      INTEGER NOT NULL DEFAULT 1,
        updated_at  TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS report_revision (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        report_id   INTEGER NOT NULL,
        content_md  TEXT,
        editor_id   INTEGER,
        editor      TEXT,
        created_at  TEXT    NOT NULL
    )""",
]

MYSQL_DDL = [
    """CREATE TABLE IF NOT EXISTS faq (
        id          BIGINT AUTO_INCREMENT PRIMARY KEY,
        question    VARCHAR(200) NOT NULL,
        metric_code VARCHAR(40),
        category    VARCHAR(20),
        hit_count   INT NOT NULL DEFAULT 0,
        status      TINYINT NOT NULL DEFAULT 1,
        created_at  VARCHAR(19) NOT NULL,
        KEY idx_faq_status (status)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS knowledge_rule (
        id          BIGINT AUTO_INCREMENT PRIMARY KEY,
        title       VARCHAR(80) NOT NULL,
        content     VARCHAR(1000) NOT NULL,
        status      TINYINT NOT NULL DEFAULT 1,
        updated_at  VARCHAR(19)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS report_revision (
        id          BIGINT AUTO_INCREMENT PRIMARY KEY,
        report_id   BIGINT NOT NULL,
        content_md  MEDIUMTEXT,
        editor_id   BIGINT,
        editor      VARCHAR(40),
        created_at  VARCHAR(19) NOT NULL,
        KEY idx_revision_report (report_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]


def ensure_schema() -> None:
    """建三张知识库表和报告版本表；旧库启动时自动补齐。"""
    for ddl in (SQLITE_DDL if db.is_sqlite else MYSQL_DDL):
        try:
            db.execute(ddl)
        except Exception as exc:  # 建表失败不能挡住服务启动，但要留痕
            print(f"[knowledge] 建表失败：{exc}")


def seed_defaults() -> None:
    """补全字段字典、常见问题和业务规则，已有条目跳过。"""
    ensure_schema()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    existing = {(row["table_name"], row["column_name"])
                for row in db.query("SELECT table_name, column_name FROM data_dictionary")}
    for table, column, dtype, comment in EXTRA_DICTIONARY:
        if (table, column) in existing:
            continue
        db.execute(
            "INSERT INTO data_dictionary (table_name, column_name, data_type, comment) VALUES (?,?,?,?)",
            (table, column, dtype, comment),
        )

    faq_count = db.scalar("SELECT COUNT(*) FROM faq") or 0
    if not faq_count:
        db.executemany(
            "INSERT INTO faq (question, metric_code, category, hit_count, status, created_at)"
            " VALUES (?,?,?,0,1,?)",
            [(q, code, cat, now) for q, code, cat in DEFAULT_FAQ],
        )

    rule_count = db.scalar("SELECT COUNT(*) FROM knowledge_rule") or 0
    if not rule_count:
        db.executemany(
            "INSERT INTO knowledge_rule (title, content, status, updated_at) VALUES (?,?,1,?)",
            [(title, content, now) for title, content in DEFAULT_RULES],
        )


def list_faq(limit: int = 12) -> list[dict]:
    try:
        return db.query(
            "SELECT id, question, metric_code, category, hit_count FROM faq"
            " WHERE status = 1 ORDER BY hit_count DESC, id ASC LIMIT ?", (limit,),
        )
    except Exception:
        return []


def bump_faq(question: str) -> None:
    """问句和常见问题完全一致时累加热度，用于“热门问题”排序。"""
    try:
        db.execute("UPDATE faq SET hit_count = hit_count + 1 WHERE question = ? AND status = 1", (question,))
    except Exception:
        pass


def list_rules() -> list[dict]:
    try:
        return db.query("SELECT id, title, content FROM knowledge_rule WHERE status = 1 ORDER BY id")
    except Exception:
        return []
