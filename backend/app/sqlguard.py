
import re

from . import config

ALLOWED_TABLES = {"sales_order", "sales_target", "department", "enterprise"}

FORBIDDEN_KEYWORDS = [
    "insert", "update", "delete", "drop", "alter", "create", "truncate",
    "attach", "detach", "pragma", "vacuum", "grant", "revoke", "replace",
    "into outfile", "load_file", "call", "exec", "execute",
]

_QUOTED_IDENT = re.compile(r"\"|`|\[[^\]]*\]")
_PAREN_TABLE = re.compile(r"\b(?:from|join)\s*\(", re.I)
_COMMA_TABLE = re.compile(
    r"\b(?:from|join|straight_join)\s+[a-zA-Z_][a-zA-Z0-9_.]*"
    r"(?:\s+(?:as\s+)?[a-zA-Z_][a-zA-Z0-9_]*)?\s*,\s*(?:\(|[a-zA-Z_])",
    re.I,
)

_COMMENT_BLOCK = re.compile(r"/\*.*?\*/", re.S)
_COMMENT_LINE = re.compile(r"--[^\n]*")
_TABLE_REF = re.compile(r"\b(?:from|join|straight_join)\s+([a-zA-Z_][a-zA-Z0-9_]*)", re.I)


def clean(sql: str) -> str:
    sql = _COMMENT_BLOCK.sub(" ", sql or "")
    sql = _COMMENT_LINE.sub(" ", sql)
    return re.sub(r"\s+", " ", sql).strip()


def validate(sql: str) -> tuple[bool, str, str]:
    if not sql or not sql.strip():
        return False, "", "SQL 为空"

    text = clean(sql)
    if len(text) > 4000:
        return False, text, "SQL 过长"

    if ";" in text.rstrip(";"):
        return False, text, "检测到多条语句，已拒绝执行"

    if _QUOTED_IDENT.search(text):
        return False, text, "SQL 中包含带引号的标识符，已拒绝执行"
    if _PAREN_TABLE.search(text):
        return False, text, "不允许用括号包裹表名或子查询"
    if _COMMA_TABLE.search(text):
        return False, text, "不允许用逗号连接多张表"

    lowered = text.lower()
    first_word = lowered.split(" ")[0]
    if first_word not in ("select", "with"):
        return False, text, "只允许 SELECT 查询"

    for kw in FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", lowered):
            return False, text, f"包含被禁止的关键字：{kw}"

    tables = {t.lower() for t in _TABLE_REF.findall(text)}
    illegal = tables - ALLOWED_TABLES
    if illegal:
        return False, text, f"访问了未授权的表：{', '.join(sorted(illegal))}"

    if not re.search(r"\blimit\s+\d+", lowered):
        text = text.rstrip(";") + f" LIMIT {config.MAX_RESULT_ROWS}"

    text = re.sub(r"\blimit\s+(\d+)", lambda m: f"LIMIT {min(int(m.group(1)), config.MAX_RESULT_ROWS)}",
                  text, flags=re.I)
    return True, text, ""


def is_safe(sql: str) -> bool:
    return validate(sql)[0]
