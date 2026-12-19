
from contextvars import ContextVar

from fastapi import Depends, HTTPException, Request

from .db import db
from .security import parse_token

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
    if not user.get("enterprise_id"):
        return None
    if int(data.get("v", 0)) != int(user.get("token_version") or 0):
        return None
    current_enterprise.set(user.get("enterprise_id"))
    return user


def bind_enterprise(user: dict) -> None:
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
