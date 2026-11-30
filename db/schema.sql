-- 建库脚本（SQLite 版）。字段名与《数据库设计说明书》保持一致，改表时两边一起改。
-- 金额单位统一为元，日期统一存 YYYY-MM-DD 文本。

PRAGMA foreign_keys = ON;

-- 企业（多租户最外层）
CREATE TABLE IF NOT EXISTS enterprise (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    code        TEXT    NOT NULL UNIQUE,
    industry    TEXT,
    contact     TEXT,
    status      INTEGER NOT NULL DEFAULT 1,   -- 1 正常 0 停用
    created_at  TEXT    NOT NULL
);

-- 部门，挂在企业下面
CREATE TABLE IF NOT EXISTS department (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    enterprise_id INTEGER NOT NULL,
    name          TEXT    NOT NULL,
    code          TEXT,
    manager       TEXT,
    parent_id     INTEGER NOT NULL DEFAULT 0,
    status        INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (enterprise_id) REFERENCES enterprise(id)
);

-- 用户，角色分管理员 / 分析师 / 管理者
CREATE TABLE IF NOT EXISTS user (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    display_name  TEXT,
    role          TEXT    NOT NULL DEFAULT 'analyst',
    enterprise_id INTEGER NOT NULL DEFAULT 1 REFERENCES enterprise(id),
    department_id INTEGER REFERENCES department(id),
    status        INTEGER NOT NULL DEFAULT 1,
    token_version INTEGER NOT NULL DEFAULT 0,   -- 重置密码后加一，旧会话立即失效
    created_at    TEXT    NOT NULL
);

-- 数据源登记，后台管理里维护，当前分析仍走本地库
CREATE TABLE IF NOT EXISTS datasource (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    enterprise_id INTEGER NOT NULL REFERENCES enterprise(id),
    name          TEXT    NOT NULL,
    type          TEXT    NOT NULL DEFAULT 'sqlite',
    host          TEXT,
    port          INTEGER,
    db_name       TEXT,
    username      TEXT,
    status        INTEGER NOT NULL DEFAULT 1,
    description   TEXT,
    created_at    TEXT    NOT NULL
);

-- 销售明细，BI 的事实表
CREATE TABLE IF NOT EXISTS sales_order (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no        TEXT    NOT NULL,
    order_date      TEXT    NOT NULL,
    enterprise_id   INTEGER NOT NULL REFERENCES enterprise(id),
    department_id   INTEGER NOT NULL REFERENCES department(id),
    department_name TEXT    NOT NULL,   -- 冗余存一份，聚合时少一次 join
    region          TEXT    NOT NULL,
    channel         TEXT    NOT NULL,
    category        TEXT    NOT NULL,
    product         TEXT,
    customer        TEXT,
    quantity        INTEGER NOT NULL,
    unit_price      REAL    NOT NULL,
    amount          REAL    NOT NULL,
    cost            REAL    NOT NULL,
    status          TEXT    NOT NULL DEFAULT 'paid'   -- paid / refund / pending
);

CREATE INDEX IF NOT EXISTS idx_sales_date ON sales_order(order_date);
CREATE INDEX IF NOT EXISTS idx_sales_region ON sales_order(region);
CREATE INDEX IF NOT EXISTS idx_sales_category ON sales_order(category);

-- 月度销售目标，用来算完成率
CREATE TABLE IF NOT EXISTS sales_target (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    enterprise_id INTEGER NOT NULL REFERENCES enterprise(id),
    department_id INTEGER NOT NULL REFERENCES department(id),
    month         TEXT    NOT NULL,
    target_amount REAL    NOT NULL
);

-- 指标字典，问数时从这里取口径和表达式
CREATE TABLE IF NOT EXISTS metric (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT    NOT NULL UNIQUE,
    name        TEXT    NOT NULL,
    category    TEXT,
    expr        TEXT    NOT NULL,          -- 聚合表达式，如 SUM(amount)
    table_name  TEXT    NOT NULL DEFAULT 'sales_order',
    base_where  TEXT    NOT NULL DEFAULT '',  -- 指标自带的口径过滤，如 status <> 'pending'
    unit        TEXT    NOT NULL DEFAULT '元',
    definition  TEXT,
    formula     TEXT,
    caliber     TEXT,
    aliases     TEXT,                      -- 别名用竖线分隔，供问数匹配
    dims        TEXT,                      -- 可用维度，竖线分隔
    status      INTEGER NOT NULL DEFAULT 1,
    updated_at  TEXT
);

-- 数据字典，进知识库检索，也给后台看
CREATE TABLE IF NOT EXISTS data_dictionary (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name  TEXT NOT NULL,
    column_name TEXT NOT NULL,
    data_type   TEXT,
    comment     TEXT
);

-- 报告：必须归属企业和作者，避免空企业报告被任意账号按 id 读到
CREATE TABLE IF NOT EXISTS report (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT NOT NULL,
    enterprise_id INTEGER NOT NULL REFERENCES enterprise(id),
    author_id     INTEGER NOT NULL REFERENCES user(id),
    period        TEXT,
    question      TEXT,
    content_md    TEXT,
    status        TEXT NOT NULL DEFAULT 'draft',
    author        TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT
);

-- 常见分析问题，推荐问题从库里取，后台可维护
CREATE TABLE IF NOT EXISTS faq (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    question    TEXT    NOT NULL,
    metric_code TEXT,
    category    TEXT,
    hit_count   INTEGER NOT NULL DEFAULT 0,
    status      INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT    NOT NULL
);

-- 业务口径规则，进知识库检索
CREATE TABLE IF NOT EXISTS knowledge_rule (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT    NOT NULL,
    content     TEXT    NOT NULL,
    status      INTEGER NOT NULL DEFAULT 1,
    updated_at  TEXT
);

-- 报告正文版本，保存一次留一个快照，可回滚
CREATE TABLE IF NOT EXISTS report_revision (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id   INTEGER NOT NULL,
    content_md  TEXT,
    editor_id   INTEGER,
    editor      TEXT,
    created_at  TEXT    NOT NULL
);

-- 问数日志，既做审计也做"历史记录"页面
CREATE TABLE IF NOT EXISTS query_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER,
    question    TEXT,
    metric_code TEXT,
    sql_text    TEXT,
    row_count   INTEGER,
    elapsed_ms  INTEGER,
    status      TEXT,
    created_at  TEXT NOT NULL
);

-- 后台操作审计，登录、增删改都留一条
CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER,
    username   TEXT,
    action     TEXT NOT NULL,        -- login / create / update / delete / export
    resource   TEXT,                 -- enterprises / users / reports ...
    item_id    INTEGER,
    detail     TEXT,
    ip         TEXT,
    created_at TEXT NOT NULL
);
