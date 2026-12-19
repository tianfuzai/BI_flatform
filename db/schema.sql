PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS enterprise (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    code        TEXT    NOT NULL UNIQUE,
    industry    TEXT,
    contact     TEXT,
    status      INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT    NOT NULL
);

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

CREATE TABLE IF NOT EXISTS user (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    display_name  TEXT,
    role          TEXT    NOT NULL DEFAULT 'analyst',
    enterprise_id INTEGER NOT NULL DEFAULT 1 REFERENCES enterprise(id),
    department_id INTEGER REFERENCES department(id),
    status        INTEGER NOT NULL DEFAULT 1,
    token_version INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT    NOT NULL
);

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

CREATE TABLE IF NOT EXISTS sales_order (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no        TEXT    NOT NULL,
    order_date      TEXT    NOT NULL,
    enterprise_id   INTEGER NOT NULL REFERENCES enterprise(id),
    department_id   INTEGER NOT NULL REFERENCES department(id),
    department_name TEXT    NOT NULL,
    region          TEXT    NOT NULL,
    channel         TEXT    NOT NULL,
    category        TEXT    NOT NULL,
    product         TEXT,
    customer        TEXT,
    quantity        INTEGER NOT NULL,
    unit_price      REAL    NOT NULL,
    amount          REAL    NOT NULL,
    cost            REAL    NOT NULL,
    status          TEXT    NOT NULL DEFAULT 'paid'
);

CREATE INDEX IF NOT EXISTS idx_sales_date ON sales_order(order_date);
CREATE INDEX IF NOT EXISTS idx_sales_region ON sales_order(region);
CREATE INDEX IF NOT EXISTS idx_sales_category ON sales_order(category);

CREATE TABLE IF NOT EXISTS sales_target (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    enterprise_id INTEGER NOT NULL REFERENCES enterprise(id),
    department_id INTEGER NOT NULL REFERENCES department(id),
    month         TEXT    NOT NULL,
    target_amount REAL    NOT NULL
);

CREATE TABLE IF NOT EXISTS metric (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT    NOT NULL UNIQUE,
    name        TEXT    NOT NULL,
    category    TEXT,
    expr        TEXT    NOT NULL,
    table_name  TEXT    NOT NULL DEFAULT 'sales_order',
    base_where  TEXT    NOT NULL DEFAULT '',
    unit        TEXT    NOT NULL DEFAULT '元',
    definition  TEXT,
    formula     TEXT,
    caliber     TEXT,
    aliases     TEXT,
    dims        TEXT,
    status      INTEGER NOT NULL DEFAULT 1,
    updated_at  TEXT
);

CREATE TABLE IF NOT EXISTS data_dictionary (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name  TEXT NOT NULL,
    column_name TEXT NOT NULL,
    data_type   TEXT,
    comment     TEXT
);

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

CREATE TABLE IF NOT EXISTS faq (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    question    TEXT    NOT NULL,
    metric_code TEXT,
    category    TEXT,
    hit_count   INTEGER NOT NULL DEFAULT 0,
    status      INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_rule (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT    NOT NULL,
    content     TEXT    NOT NULL,
    status      INTEGER NOT NULL DEFAULT 1,
    updated_at  TEXT
);

CREATE TABLE IF NOT EXISTS report_revision (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id   INTEGER NOT NULL,
    content_md  TEXT,
    editor_id   INTEGER,
    editor      TEXT,
    created_at  TEXT    NOT NULL
);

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

CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER,
    username   TEXT,
    action     TEXT NOT NULL,
    resource   TEXT,
    item_id    INTEGER,
    detail     TEXT,
    ip         TEXT,
    created_at TEXT NOT NULL
);
