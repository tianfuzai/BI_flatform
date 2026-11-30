"""FastAPI 应用入口：挂静态资源、注册接口、渲染页面。"""

import logging
import traceback
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import config
from .db import db
from .deps import optional_user
from .routers import admin, ask, auth, dashboard, reports

ROLE_NAMES = {"admin": "管理员", "analyst": "数据分析师", "manager": "业务管理者"}
logger = logging.getLogger("bi")


def _ensure_schema() -> None:
    """给老 SQLite 库补字段和审计表；知识库三张表在两种库上都要补。"""
    if db.is_sqlite:
        db.execute("""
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
            )
        """)
        try:
            db.execute("ALTER TABLE user ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass  # 字段已存在

    # 字段字典、常见问题、业务规则：旧库升级时自动补齐，幂等
    from .rag import knowledge
    knowledge.seed_defaults()
    from .rag.retriever import retriever
    retriever.refresh()


# 已经存在的库在导入时就补齐结构，测试里不跑 lifespan 也能用
if db.exists():
    _ensure_schema()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 第一次启动时如果库不存在，自动建库灌数据，省掉手工初始化
    if not db.exists():
        print("[startup] 未发现数据库，正在初始化 ...")
        from backend.scripts.init_db import seed
        seed()
    _ensure_schema()
    yield


app = FastAPI(
    title="智析 BI 数据洞察与报告生成平台", version="1.0.0", lifespan=lifespan,
    docs_url="/docs" if config.ENABLE_DOCS else None,
    redoc_url=None,
    openapi_url="/openapi.json" if config.ENABLE_DOCS else None,
)


@app.middleware("http")
async def csrf_guard(request: Request, call_next):
    """写接口挡一下跨站请求：同源页面发来的 Origin 必须和当前 Host 一致。

    浏览器跨站提交会带 Origin，跨站脚本又读不到 cookie、也过不了同源策略；
    curl / 测试客户端不带 Origin，直接放行，免得本地调试和自动化测试被误伤。
    """
    if request.method in ("POST", "PUT", "DELETE", "PATCH") and request.url.path.startswith("/api/"):
        length = request.headers.get("content-length")
        if length:
            try:
                if int(length) > config.MAX_BODY_BYTES:
                    return JSONResponse(status_code=413, content={"detail": "请求体过大"})
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Content-Length 不合法"})
        origin = request.headers.get("origin")
        if origin:
            parsed = urlparse(origin)
            if parsed.scheme not in ("http", "https"):
                return JSONResponse(status_code=403, content={"detail": "跨站请求被拒绝"})
            if parsed.netloc != request.headers.get("host", ""):
                return JSONResponse(status_code=403, content={"detail": "跨站请求被拒绝"})
    response = await call_next(request)
    # 基础安全响应头；CSP 暂不加，页面里有内联样式和 SVG，强 CSP 会影响演示
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(self), geolocation=()")
    return response

app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")

templates = Jinja2Templates(directory=str(config.TEMPLATES_DIR))

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(ask.router)
app.include_router(reports.router)
app.include_router(admin.router)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    """兜底异常：日志留完整堆栈，前端只看到一句人话，不暴露内部细节。"""
    logger.error("未处理异常 %s %s\n%s", request.method, request.url.path, traceback.format_exc())
    return JSONResponse(status_code=500, content={"detail": "服务内部错误，请稍后重试"})


def _render(request: Request, template: str, active: str, **context):
    user = optional_user(request)
    return templates.TemplateResponse(
        request, template,
        {"user": user, "active": active, "role_name": ROLE_NAMES.get(user["role"], user["role"]) if user else "",
         **context},
    )


@app.get("/login")
def login_page(request: Request):
    if optional_user(request):
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse(request, "login.html", {"user": None})


@app.get("/")
def dashboard_page(request: Request):
    if not optional_user(request):
        return RedirectResponse("/login", status_code=302)
    return _render(request, "dashboard.html", "dashboard")


@app.get("/ask")
def ask_page(request: Request):
    if not optional_user(request):
        return RedirectResponse("/login", status_code=302)
    return _render(request, "ask.html", "ask")


@app.get("/reports")
def reports_page(request: Request):
    if not optional_user(request):
        return RedirectResponse("/login", status_code=302)
    return _render(request, "reports.html", "reports")


@app.get("/history")
def history_page(request: Request):
    if not optional_user(request):
        return RedirectResponse("/login", status_code=302)
    return _render(request, "history.html", "history")


@app.get("/admin")
def admin_page(request: Request):
    user = optional_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)
    if user["role"] != "admin":
        return RedirectResponse("/", status_code=302)
    return _render(request, "admin.html", "admin")
