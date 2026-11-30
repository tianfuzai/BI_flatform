"""操作审计。

后台的增删改、登录成功/失败都往 audit_log 里记一条，出错不影响主流程。
"""

from datetime import datetime

from .db import db


def record(action: str, user: dict | None = None, resource: str = "", item_id: int | None = None,
           detail: str = "", ip: str = "", username: str = "") -> None:
    try:
        name = username or (user or {}).get("username") or ""
        db.execute(
            "INSERT INTO audit_log (user_id, username, action, resource, item_id, detail, ip, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            ((user or {}).get("id"), name, action, resource, item_id, detail[:300], ip,
             datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
    except Exception:
        # 审计是旁路，写失败不影响业务
        pass
