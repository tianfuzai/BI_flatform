"""登录态依赖。

页面路由要的是"没登录就跳登录页"，接口要的是 401，所以拆成两个依赖。
"""

from contextvars import ContextVar

from fastapi import Depends, HTTPException, Request

from .db import db
from .security import parse_token

# 当前请求所属企业，问数生成 SQL 时用它拼数据范围条件
current_enterprise: ContextVar[int | None] = ContextVar("current_enterprise", default=None)


def _load_user(request: Request) -> dict | None:
    data = parse_token(request.cookies.get("bi_session"))
    if not data:
        return None
    user = db.query_one(
        "SELECT u.id, u.username, u.display_name, u.role, u.enterprise_id, u.department_id, u.token_version"
        " FROM user u JOIN enterprise e ON e.id = u.enterprise_id"
        " WHERE u.id = ? AND u.status = 1 AND e.status = 1",
        (data["uid"],),
    )
    if not user:
        return None
    # 未分配企业的账号没有合法数据范围，直接当未登录处理
    if not user.get("enterprise_id"):
        return None
    # 改过密码或后台重置过会话版本，旧 cookie 立刻失效
    if int(data.get("v", 0)) != int(user.get("token_version") or 0):
        return None
    current_enterprise.set(user.get("enterprise_id"))
    return user


def bind_enterprise(user: dict) -> None:
    """在同步接口线程里重新绑定企业范围。

    FastAPI 的同步依赖和同步接口可能跑在不同线程，ContextVar 不会自动传过去，
    所以每个会查业务数据的接口开头都要显式再绑一次。
    """
    current_enterprise.set(user.get("enterprise_id"))


def optional_user(request: Request) -> dict | None:
    return _load_user(request)


def current_user(request: Request) -> dict:
    user = _load_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="未登录或会话已过期")
    return user


def require_admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="该操作需要管理员权限")
    return user
