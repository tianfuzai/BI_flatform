"""数据库访问层。

设计上只暴露 query / execute / executemany 三个方法，上层服务不直接碰驱动，
换库的时候只改这一个文件。开发期用 SQLite，答辩前把 BI_DB_URL 换成 MySQL 即可。
"""

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse

from . import config

# 只读连接上额外挂一道数据库级授权：只允许 SELECT 和读白名单表，挡在校验器之后
_ALLOWED_READ_TABLES = {"sales_order", "sales_target", "department", "enterprise"}
_DENIED_FUNCTIONS = {"load_extension", "readfile", "writefile"}


def _readonly_authorizer(action, arg1, arg2, dbname, source):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_OK if (arg1 or "").lower() in _ALLOWED_READ_TABLES else sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_DENY if (arg2 or "").lower() in _DENIED_FUNCTIONS else sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_RECURSIVE:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


class Database:
    def __init__(self, url: str | None = None):
        self.url = url or config.DB_URL
        self.is_sqlite = self.url.startswith("sqlite:///")
        self.path: Path | None = None
        self._mysql: dict | None = None

        if self.is_sqlite:
            self.path = Path(self.url[len("sqlite:///"):])
        else:
            # mysql+pymysql://user:pass@host:port/db
            raw = self.url.replace("mysql+pymysql://", "mysql://")
            parsed = urlparse(raw)
            self._mysql = {
                "host": parsed.hostname or "127.0.0.1",
                "port": parsed.port or 3306,
                "user": parsed.username or "root",
                "password": parsed.password or "",
                "database": (parsed.path or "/bi_platform").lstrip("/"),
                "charset": "utf8mb4",
            }

    # ---------- 连接 ----------
    def exists(self) -> bool:
        if self.is_sqlite:
            return bool(self.path and self.path.exists())
        return True

    def ping(self) -> bool:
        """健康检查用：MySQL 的 exists() 只表示“配置存在”，必须真查一次 SELECT 1。"""
        if self.is_sqlite:
            return self.exists()
        try:
            self.query("SELECT 1", readonly=True)
            return True
        except Exception:
            return False

    @contextmanager
    def connection(self, readonly: bool = False):
        """yield 一个连接。readonly=True 时 SQLite 用只读模式打开。"""
        if self.is_sqlite:
            if readonly:
                uri = f"file:{self.path.as_posix()}?mode=ro"
                conn = sqlite3.connect(uri, uri=True, check_same_thread=False, timeout=10)
                conn.execute("PRAGMA foreign_keys = ON")
                # 只读查询加超时：写库（初始化灌数据）不受影响
                deadline = time.time() + config.QUERY_TIMEOUT
                conn.set_progress_handler(
                    lambda: 1 if time.time() > deadline else 0, 1000
                )
                conn.set_authorizer(_readonly_authorizer)
            else:
                conn = sqlite3.connect(self.path, check_same_thread=False, timeout=15)
                conn.execute("PRAGMA foreign_keys = ON")
            conn.row_factory = sqlite3.Row
        else:
            import pymysql

            # 只读业务查询也加 socket 读超时，长查询不会把连接一直占住
            timeout = config.QUERY_TIMEOUT if readonly else 15
            conn = pymysql.connect(
                cursorclass=pymysql.cursors.DictCursor, autocommit=True,
                read_timeout=timeout, write_timeout=timeout, connect_timeout=5,
                **self._mysql
            )
        try:
            yield conn
        finally:
            conn.close()

    def _adapt(self, sql: str) -> str:
        """上层统一写 ? 占位符，MySQL 这边换成 %s。"""
        if self.is_sqlite:
            return sql
        return sql.replace("?", "%s")

    # ---------- 查询 ----------
    def query(self, sql: str, params: tuple | list = (), readonly: bool = False) -> list[dict]:
        with self.connection(readonly=readonly) as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(self._adapt(sql), tuple(params))
                rows = cursor.fetchall()
            except sqlite3.OperationalError as exc:
                message = str(exc).lower()
                if "interrupted" in message:
                    raise RuntimeError(f"查询超时，已中止（上限 {config.QUERY_TIMEOUT} 秒）")
                if "locked" in message:
                    raise RuntimeError("数据库正忙，请稍后重试")
                raise
            except Exception as exc:
                if not self.is_sqlite:
                    message = str(exc).lower()
                    if "timed out" in message or "lost connection" in message or "(2013" in message:
                        raise RuntimeError(f"查询超时，已中止（上限 {config.QUERY_TIMEOUT} 秒）")
                raise
            if self.is_sqlite:
                return [dict(row) for row in rows]
            return [dict(row) for row in rows]

    def query_one(self, sql: str, params: tuple | list = (), readonly: bool = False) -> dict | None:
        rows = self.query(sql, params, readonly=readonly)
        return rows[0] if rows else None

    # ---------- 写入 ----------
    def execute(self, sql: str, params: tuple | list = ()) -> int:
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(self._adapt(sql), tuple(params))
            if self.is_sqlite:
                conn.commit()
            return cursor.lastrowid or cursor.rowcount

    def executemany(self, sql: str, rows: list[tuple]) -> None:
        if not rows:
            return
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.executemany(self._adapt(sql), rows)
            if self.is_sqlite:
                conn.commit()

    def scalar(self, sql: str, params: tuple | list = (), readonly: bool = False):
        rows = self.query(sql, params, readonly=readonly)
        if not rows:
            return None
        return list(rows[0].values())[0]

    # ---------- 方言差异 ----------
    def month_expr(self, column: str) -> str:
        """把日期列截成 YYYY-MM，SQLite 和 MySQL 的写法不一样。"""
        if self.is_sqlite:
            return f"substr({column}, 1, 7)"
        return f"DATE_FORMAT({column}, '%%Y-%%m')"


db = Database()
