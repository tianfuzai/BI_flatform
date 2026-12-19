
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DB_DIR = BASE_DIR / "db"
DEFAULT_SQLITE_PATH = DB_DIR / "bi.db"


def _load_env_file() -> None:
    path = BASE_DIR / ".env"
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if value[:1] == value[-1:] and value[:1] in ("'", '"'):
            value = value[1:-1]
        os.environ.setdefault(key, value)


_load_env_file()

FRONTEND_DIR = BASE_DIR / "backend" / "frontend"
TEMPLATES_DIR = FRONTEND_DIR / "templates"
STATIC_DIR = FRONTEND_DIR / "static"
REPORT_OUT_DIR = BASE_DIR / "reports_out"


def _get(key: str, default: str = "") -> str:
    value = os.environ.get(key)
    if value is None or value.strip() == "":
        return default
    return value.strip()


DB_URL = _get("BI_DB_URL", f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}")


def _load_secret_key() -> str:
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
COOKIE_SECURE = _get("BI_COOKIE_SECURE", "0") == "1"

LLM_API_KEY = _get("BI_LLM_API_KEY", "")
LLM_BASE_URL = _get("BI_LLM_BASE_URL", "https://api.deepseek.com/v1")
LLM_MODEL = _get("BI_LLM_MODEL", "deepseek-chat")
LLM_TIMEOUT = int(_get("BI_LLM_TIMEOUT", "12"))
LLM_ENABLE_SQL = _get("BI_LLM_ENABLE_SQL", "0") == "1"
LLM_FAIL_THRESHOLD = 3
LLM_COOLDOWN_SECONDS = 300

DEMO_DATE = _get("BI_DEMO_DATE", "2026-11-30")

ASK_RATE_LIMIT = 20
ASK_RATE_WINDOW = 60

ENABLE_DOCS = _get("BI_ENABLE_DOCS", "0") == "1"

MAX_RESULT_ROWS = 200
QUERY_TIMEOUT = 5
MAX_BODY_BYTES = 1024 * 1024
