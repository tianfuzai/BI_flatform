
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import config
from ..audit import record as audit_record
from ..db import db
from ..deps import current_user
from ..security import create_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["认证"])

MAX_FAILS = 5
LOCK_SECONDS = 60
MAX_FAIL_ENTRIES = 10000
_fails: dict[str, tuple[int, float]] = {}


def _fail_key(request: Request, username: str) -> str:
    ip = request.client.host if request.client else "-"
    return f"{ip}::{username.strip().casefold()}"


def _prune_fails(now: float) -> None:
    stale = [key for key, (_, at) in _fails.items() if now - at >= LOCK_SECONDS]
    for key in stale:
        _fails.pop(key, None)
    while len(_fails) > MAX_FAIL_ENTRIES:
        oldest = min(_fails, key=lambda key: _fails[key][1])
        _fails.pop(oldest, None)


def _check_lock(key: str) -> None:
    now = time.time()
    _prune_fails(now)
    count, locked_at = _fails.get(key, (0, 0.0))
    if count >= MAX_FAILS:
        if now - locked_at < LOCK_SECONDS:
            raise HTTPException(status_code=429, detail="登录失败次数过多，请 1 分钟后再试")
        _fails.pop(key, None)


def _record_fail(key: str) -> None:
    now = time.time()
    count = _fails.get(key, (0, 0.0))[0] + 1
    _fails[key] = (count, now)
    _prune_fails(now)


class LoginBody(BaseModel):
    username: str = Field(..., min_length=1, max_length=32)
    password: str = Field(..., min_length=1, max_length=128)


@router.post("/login")
def login(body: LoginBody, request: Request, response: Response):
    username = body.username.strip()
    key = _fail_key(request, username)
    _check_lock(key)

    user = db.query_one("SELECT * FROM user WHERE username = ? AND status = 1", (username,))
    if not user or not verify_password(body.password, user["password_hash"]):
        _record_fail(key)
        audit_record("login_fail", resource="auth", detail="密码错误", ip=request.client.host if request.client else "",
                     username=username)
        raise HTTPException(status_code=401, detail="用户名或密码不正确")

    if not user.get("enterprise_id"):
        raise HTTPException(status_code=403, detail="该账号未分配企业，请联系管理员")

    enterprise = db.query_one(
        "SELECT status FROM enterprise WHERE id = ?", (user["enterprise_id"],)
    )
    if not enterprise or enterprise["status"] != 1:
        raise HTTPException(status_code=403, detail="该账号所属企业已停用，请联系管理员")

    _fails.pop(key, None)
    token = create_token(user["id"], user["username"], user["role"], user.get("token_version") or 0)
    response.set_cookie(
        "bi_session", token, httponly=True, samesite="lax", secure=config.COOKIE_SECURE,
        max_age=config.SESSION_HOURS * 3600, path="/",
    )
    audit_record("login", user=user, resource="auth", ip=request.client.host if request.client else "")
    return {
        "id": user["id"],
        "username": user["username"],
        "display_name": user["display_name"],
        "role": user["role"],
    }


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("bi_session", path="/")
    return {"ok": True}

@router.get("/me")
def me(user: dict = Depends(current_user)):
    return user
