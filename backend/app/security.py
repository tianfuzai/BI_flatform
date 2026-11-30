"""会话与密码。

密码用 pbkdf2_hmac 加盐存，登录凭证放 cookie，内容用 HMAC 签名，服务端不存 session。
规模不大的实训项目这样够用，也不引入 redis 之类的额外服务。
"""

import base64
import hashlib
import hmac
import json
import os
import time

from . import config

_ITERATIONS = 60000


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or os.urandom(8).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), _ITERATIONS)
    return f"pbkdf2${_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, digest = stored.split("$")
        if algo != "pbkdf2":
            return False
        calc = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iterations))
        return hmac.compare_digest(calc.hex(), digest)
    except (ValueError, AttributeError):
        return False


def _sign(payload: bytes) -> str:
    return hmac.new(config.SECRET_KEY.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def create_token(user_id: int, username: str, role: str, version: int = 0) -> str:
    payload = json.dumps({
        "uid": user_id, "name": username, "role": role, "v": int(version),
        "exp": int(time.time()) + config.SESSION_HOURS * 3600,
    }).encode("utf-8")
    body = base64.urlsafe_b64encode(payload).decode("ascii")
    return f"{body}.{_sign(payload)}"


def parse_token(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    body, signature = token.split(".", 1)
    try:
        payload = base64.urlsafe_b64decode(body.encode("ascii"))
    except Exception:
        return None
    if not hmac.compare_digest(_sign(payload), signature):
        return None
    try:
        data = json.loads(payload.decode("utf-8"))
    except json.JSONDecodeError:
        return None
    if data.get("exp", 0) < time.time():
        return None
    return data
