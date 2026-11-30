"""全局配置。

所有可变参数都从环境变量读，代码里不写死数据库地址和密钥，
这样开发机（SQLite）和答辩机（MySQL）可以用同一套代码。
"""

import os
from pathlib import Path

# backend/app/config.py -> 上三层才是项目根目录
BASE_DIR = Path(__file__).resolve().parents[2]
DB_DIR = BASE_DIR / "db"
DEFAULT_SQLITE_PATH = DB_DIR / "bi.db"

FRONTEND_DIR = BASE_DIR / "backend" / "frontend"
TEMPLATES_DIR = FRONTEND_DIR / "templates"
STATIC_DIR = FRONTEND_DIR / "static"
REPORT_OUT_DIR = BASE_DIR / "reports_out"


def _get(key: str, default: str = "") -> str:
    """读环境变量，空字符串按默认值处理。"""
    value = os.environ.get(key)
    if value is None or value.strip() == "":
        return default
    return value.strip()


DB_URL = _get("BI_DB_URL", f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}")


def _load_secret_key() -> str:
    """优先读环境变量；没配就生成一次并落盘，避免仓库里出现固定密钥。"""
    env_key = _get("BI_SECRET_KEY", "")
    if env_key:
        return env_key
    key_file = DB_DIR / ".secret_key"
    if key_file.exists():
        value = key_file.read_text(encoding="utf-8").strip()
        if value:
            return value
    import secrets

    DB_DIR.mkdir(parents=True, exist_ok=True)
    value = secrets.token_hex(32)
    key_file.write_text(value, encoding="utf-8")
    return value


SECRET_KEY = _load_secret_key()
SESSION_HOURS = int(_get("BI_SESSION_HOURS", "8"))
# 部署到 HTTPS 时把 BI_COOKIE_SECURE 设为 1，本地 http 演示保持 0
COOKIE_SECURE = _get("BI_COOKIE_SECURE", "0") == "1"

LLM_API_KEY = _get("BI_LLM_API_KEY", "")
LLM_BASE_URL = _get("BI_LLM_BASE_URL", "https://api.deepseek.com/v1")
LLM_MODEL = _get("BI_LLM_MODEL", "deepseek-chat")
LLM_TIMEOUT = int(_get("BI_LLM_TIMEOUT", "12"))
LLM_ENABLE_SQL = _get("BI_LLM_ENABLE_SQL", "0") == "1"
# 连续失败几次就暂停调用模型，避免每次问数都白等一个超时
LLM_FAIL_THRESHOLD = 3
LLM_COOLDOWN_SECONDS = 300

# 问数接口的单人频率限制
ASK_RATE_LIMIT = 20
ASK_RATE_WINDOW = 60

# 接口文档默认关闭，需要看 /docs 时设 BI_ENABLE_DOCS=1
ENABLE_DOCS = _get("BI_ENABLE_DOCS", "0") == "1"

# 问数结果最多取多少行，防止一次查询把页面拖死
MAX_RESULT_ROWS = 200
# 单条只读查询的执行上限（秒），防止笛卡尔积把进程卡住
QUERY_TIMEOUT = 5
# 请求体上限，防止超大 JSON 在解析阶段占满内存
MAX_BODY_BYTES = 1024 * 1024
