"""后台管理接口。

九类业务对象（企业、部门、数据源、指标、字段字典、常见问题、口径规则、报表、用户）
加只读的审计日志，共用一套通用的增删改查，字段白名单写死在 RESOURCES 里，
避免前端随便传个字段名就能改表结构。
"""

import sqlite3
from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request

from ..audit import record as audit_record
from ..db import db
from ..deps import require_admin
from ..security import hash_password
from ..services import query_service, report_service

router = APIRouter(prefix="/api/admin", tags=["后台管理"])

# 数值字段直接转 int，枚举字段只接受固定取值，文本字段统一截断长度
INT_FIELDS = {"status", "port", "enterprise_id", "department_id", "parent_id"}
ENUM_FIELDS = {
    "role": {"admin", "analyst", "manager"},
    "type": {"sqlite", "mysql", "api"},
}
REPORT_STATUS = {"draft", "published"}
# 这些字段在表里是 NOT NULL，传入空值不能当成“清空”，必须直接拒绝
NON_NULL_FIELDS = {"status", "enterprise_id", "parent_id"}
TEXT_LIMITS = {
    "name": 80, "code": 40, "title": 60, "username": 32, "display_name": 40,
    "manager": 40, "industry": 40, "contact": 40, "unit": 10, "category": 20,
    "expr": 500, "base_where": 300, "definition": 500, "formula": 300,
    "caliber": 500, "aliases": 300, "dims": 200, "host": 120, "db_name": 64,
    "username_datasource": 64, "description": 200, "period": 20,
    "content_md": 100000, "content": 1000, "question": 200, "comment": 200,
    "table_name": 64, "column_name": 64, "data_type": 40, "metric_code": 40,
}
MAX_TEXT_DEFAULT = 200


def _keyword(text: str) -> str:
    """去掉 LIKE 通配符，避免搜 % 就把整张表捞出来。"""
    return text.strip().replace("%", "").replace("_", "")

RESOURCES = {
    "enterprises": {
        "table": "enterprise",
        "label": "企业",
        "fields": ["name", "code", "industry", "contact", "status"],
        "required": ["name", "code"],
        "search": ["name", "code"],
    },
    "departments": {
        "table": "department",
        "label": "部门",
        "fields": ["enterprise_id", "name", "code", "manager", "parent_id", "status"],
        "required": ["enterprise_id", "name"],
        "search": ["name", "code"],
    },
    "datasources": {
        "table": "datasource",
        "label": "数据源",
        "fields": ["enterprise_id", "name", "type", "host", "port", "db_name", "username", "status", "description"],
        "required": ["enterprise_id", "name"],
        "search": ["name", "type"],
    },
    "metrics": {
        "table": "metric",
        "label": "业务指标",
        "fields": ["code", "name", "category", "expr", "table_name", "base_where", "unit",
                   "definition", "formula", "caliber", "aliases", "dims", "status"],
        "required": ["code", "name", "expr"],
        "search": ["name", "code"],
    },
    "dictionary": {
        "table": "data_dictionary",
        "label": "字段字典",
        "fields": ["table_name", "column_name", "data_type", "comment"],
        "required": ["table_name", "column_name"],
        "search": ["table_name", "column_name", "comment"],
        "status_filter": False,
        "hard_delete": True,
    },
    "faqs": {
        "table": "faq",
        "label": "常见问题",
        "fields": ["question", "metric_code", "category", "status"],
        "required": ["question"],
        "search": ["question", "category"],
    },
    "knowledge": {
        "table": "knowledge_rule",
        "label": "口径规则",
        "fields": ["title", "content", "status"],
        "required": ["title", "content"],
        "search": ["title", "content"],
    },
    "reports": {
        "table": "report",
        "label": "报表",
        "fields": ["title", "period", "status", "content_md"],
        "required": ["title"],
        "search": ["title"],
        "hard_delete": True,
        "status_filter": False,
    },
    "users": {
        "table": "user",
        "label": "用户",
        "fields": ["username", "display_name", "role", "enterprise_id", "department_id", "status"],
        "required": ["username"],
        "search": ["username", "display_name"],
        "has_password": True,
    },
    "audits": {
        "table": "audit_log",
        "label": "审计日志",
        "fields": [],
        "required": [],
        "search": ["username", "action", "resource"],
        "status_filter": False,
        "readonly": True,
    },
}


def _conf(resource: str) -> dict:
    conf = RESOURCES.get(resource)
    if not conf:
        raise HTTPException(status_code=404, detail=f"未知的管理对象：{resource}")
    return conf


def _hide(conf: dict, row: dict) -> dict:
    if conf.get("has_password"):
        row.pop("password_hash", None)
    return row


def _active_enterprise(enterprise_id: int, field: str = "enterprise_id") -> None:
    row = db.query_one("SELECT status FROM enterprise WHERE id = ?", (enterprise_id,))
    if not row:
        raise HTTPException(status_code=409, detail=f"字段 {field} 指向的企业不存在")
    if row["status"] != 1:
        raise HTTPException(status_code=400, detail="目标企业已停用，不能继续挂载数据")


def _check_department(enterprise_id: int, department_id: int | None) -> None:
    if not department_id:
        return
    row = db.query_one(
        "SELECT enterprise_id FROM department WHERE id = ? AND status = 1", (department_id,)
    )
    if not row or int(row["enterprise_id"]) != int(enterprise_id):
        raise HTTPException(status_code=400, detail="部门不存在或不属于该企业")


def _clean_payload(conf: dict, payload: dict) -> dict:
    """只保留字段白名单里的字段，并且做类型和长度校验。"""
    data: dict = {}
    for key, value in payload.items():
        if key not in conf["fields"]:
            continue
        if value is None or value == "":
            if key in conf["required"] or key in NON_NULL_FIELDS:
                raise HTTPException(status_code=400, detail=f"字段 {key} 不能为空")
            data[key] = None
            continue
        if key == "status" and conf["table"] == "report":
            text = str(value).strip()
            if text not in REPORT_STATUS:
                raise HTTPException(status_code=400, detail="报表状态只能是 draft 或 published")
            data[key] = text
        elif key in INT_FIELDS:
            try:
                number = int(value)
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"字段 {key} 必须是整数")
            if key == "status" and number not in (0, 1):
                raise HTTPException(status_code=400, detail="字段 status 只能是 0 或 1")
            if key == "port" and not (0 <= number <= 65535):
                raise HTTPException(status_code=400, detail="端口必须在 0 到 65535 之间")
            if key in ("enterprise_id", "department_id") and number <= 0:
                # 部门可以为空，但传了正整数才允许写库
                if key == "department_id" and number == 0:
                    data[key] = None
                    continue
                raise HTTPException(status_code=400, detail=f"字段 {key} 必须是正整数")
            if key == "parent_id" and number < 0:
                raise HTTPException(status_code=400, detail="字段 parent_id 不能为负数")
            data[key] = number
        elif key in ENUM_FIELDS:
            text = str(value).strip()
            if text not in ENUM_FIELDS[key]:
                allowed = "/".join(sorted(ENUM_FIELDS[key]))
                raise HTTPException(status_code=400, detail=f"字段 {key} 只能是 {allowed}")
            data[key] = text
        else:
            text = str(value).strip()
            limit = TEXT_LIMITS.get(key, MAX_TEXT_DEFAULT)
            if len(text) > limit:
                raise HTTPException(status_code=400, detail=f"字段 {key} 超过 {limit} 个字符")
            data[key] = text
    return data


def _require_row(conf: dict, item_id: int) -> None:
    if not db.scalar(f"SELECT id FROM {conf['table']} WHERE id = ?", (item_id,)):
        raise HTTPException(status_code=404, detail="记录不存在")


def _guard_admin_account(item_id: int, actor_id: int, new_status: int | None = None,
                         new_role: str | None = None) -> None:
    """不能停用/降级自己，也不能把最后一个管理员弄掉，否则后台就进不去了。"""
    row = db.query_one("SELECT role, status FROM user WHERE id = ?", (item_id,))
    if not row:
        return
    target_status = row["status"] if new_status is None else new_status
    target_role = row["role"] if new_role is None else new_role

    if item_id == actor_id and (target_status == 0 or target_role != "admin"):
        raise HTTPException(status_code=400, detail="不能停用或降级当前登录的账号")

    if row["role"] == "admin" and row["status"] == 1 and (target_status == 0 or target_role != "admin"):
        active_admins = db.scalar("SELECT COUNT(*) FROM user WHERE role = 'admin' AND status = 1")
        if active_admins <= 1:
            raise HTTPException(status_code=400, detail="至少要保留一个启用状态的管理员")


@router.get("/stats")
def stats(user: dict = Depends(require_admin)):
    return {
        "enterprise": db.scalar("SELECT COUNT(*) FROM enterprise WHERE status = 1"),
        "department": db.scalar("SELECT COUNT(*) FROM department WHERE status = 1"),
        "datasource": db.scalar("SELECT COUNT(*) FROM datasource WHERE status = 1"),
        "metric": db.scalar("SELECT COUNT(*) FROM metric WHERE status = 1"),
        "report": db.scalar("SELECT COUNT(*) FROM report"),
        "user": db.scalar("SELECT COUNT(*) FROM user WHERE status = 1"),
        "order_rows": db.scalar("SELECT COUNT(*) FROM sales_order"),
        "query_count": db.scalar("SELECT COUNT(*) FROM query_log"),
    }


@router.get("/{resource}")
def list_items(resource: str, q: str = "", page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
               user: dict = Depends(require_admin)):
    conf = _conf(resource)
    conditions, params = [], []

    # 列表默认只显示启用状态的数据，停用的记录仍留在库里可追溯
    if conf.get("status_filter", True):
        conditions.append("status = 1")
    if q.strip() and conf["search"]:
        keyword = _keyword(q)
        if keyword:
            search_sql = " OR ".join(f"{field} LIKE ?" for field in conf["search"])
            conditions.append(f"({search_sql})")
            params.extend([f"%{keyword}%"] * len(conf["search"]))

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    total = db.scalar(f"SELECT COUNT(*) FROM {conf['table']} {where}", params) or 0
    rows = db.query(
        f"SELECT * FROM {conf['table']} {where} ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [size, (page - 1) * size],
    )
    return {"total": total, "page": page, "size": size,
            "items": [_hide(conf, row) for row in rows], "label": conf["label"]}


def _write(sql: str, values: list) -> int:
    """写库统一入口：唯一键/外键冲突转 409，NOT NULL 等输入问题转 400。"""
    try:
        return db.execute(sql, values)
    except Exception as exc:
        message = str(exc).upper()
        if "NOT NULL" in message or "(1048" in message or "1048," in message:
            raise HTTPException(status_code=400, detail="必填字段不能为空")
        if "FOREIGN KEY" in message or "(1452" in message or "1452," in message:
            raise HTTPException(status_code=409, detail="引用的企业或部门不存在")
        if "UNIQUE" in message or "(1062" in message or "1062," in message:
            raise HTTPException(status_code=409, detail="唯一键冲突：该编码或名称已存在")
        if "IntegrityError" in type(exc).__name__:
            raise HTTPException(status_code=400, detail="数据不合法，请检查必填项和字段类型")
        raise


@router.post("/{resource}")
def create(resource: str, payload: dict = Body(...), request: Request = None,
           user: dict = Depends(require_admin)):
    conf = _conf(resource)
    if conf.get("readonly"):
        raise HTTPException(status_code=403, detail="该对象只允许查看")
    data = _clean_payload(conf, payload)

    if conf["table"] == "report":
        # 后台新增报表也必须带企业和作者，否则会落成“全局报告”
        data["enterprise_id"] = user.get("enterprise_id")
        if not data["enterprise_id"]:
            raise HTTPException(status_code=400, detail="当前管理员未分配企业，不能创建报表")
        data.setdefault("author", user.get("display_name") or user["username"])
        data["author_id"] = user["id"]
        data.setdefault("status", "draft")
        data.setdefault("content_md", "")

    if conf["table"] == "user":
        # 用户必须落在某个企业下，否则数据范围会退化成全量可见
        data["enterprise_id"] = data.get("enterprise_id") or user.get("enterprise_id")
        if not data["enterprise_id"]:
            raise HTTPException(status_code=400, detail="用户必须指定所属企业")
        _active_enterprise(data["enterprise_id"])
        _check_department(data["enterprise_id"], data.get("department_id"))

    if conf["table"] in ("department", "datasource"):
        if not data.get("enterprise_id"):
            raise HTTPException(status_code=400, detail="字段 enterprise_id 不能为空")
        _active_enterprise(data["enterprise_id"])

    for field in conf["required"]:
        if not str(data.get(field) or "").strip():
            raise HTTPException(status_code=400, detail=f"字段 {field} 不能为空")

    if conf["table"] == "data_dictionary":
        exists = db.scalar(
            "SELECT id FROM data_dictionary WHERE table_name = ? AND column_name = ?",
            (data.get("table_name"), data.get("column_name")),
        )
        if exists:
            raise HTTPException(status_code=409, detail="该表该字段的说明已存在")
    if conf["table"] == "faq" and data.get("metric_code"):
        if not db.scalar("SELECT id FROM metric WHERE code = ?", (data["metric_code"],)):
            raise HTTPException(status_code=400, detail="关联的指标编码不存在")

    if conf["table"] == "department" and data.get("parent_id"):
        parent = db.query_one(
            "SELECT enterprise_id FROM department WHERE id = ? AND status = 1",
            (data["parent_id"],),
        )
        if not parent or int(parent["enterprise_id"]) != int(data["enterprise_id"]):
            raise HTTPException(status_code=400, detail="上级部门不存在或不属于该企业")

    columns = list(data.keys())
    values = [data[c] for c in columns]

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if conf["table"] in ("metric", "knowledge_rule"):
        data["updated_at"] = now
        columns.append("updated_at")
        values.append(now)
    if conf["table"] in ("enterprise", "user", "datasource", "report", "faq"):
        columns.append("created_at")
        values.append(now)
    if conf.get("has_password"):
        password = str(payload.get("password") or "")
        if len(password) < 6:
            raise HTTPException(status_code=400, detail="请设置至少 6 位的初始密码")
        if len(password) > 128:
            raise HTTPException(status_code=400, detail="初始密码不能超过 128 位")
        columns.append("password_hash")
        values.append(hash_password(password))

    placeholders = ",".join("?" * len(columns))
    sql = f"INSERT INTO {conf['table']} ({','.join(columns)}) VALUES ({placeholders})"
    new_id = _write(sql, values)

    if conf["table"] in ("metric", "data_dictionary", "faq", "knowledge_rule"):
        query_service.reload_cache()
    audit_record("create", user, resource, new_id, detail=f"新增{conf['label']}",
                 ip=request.client.host if request and request.client else "")
    return {"ok": True, "id": new_id}


@router.put("/{resource}/{item_id}")
def update(resource: str, item_id: int, payload: dict = Body(...), request: Request = None,
           user: dict = Depends(require_admin)):
    conf = _conf(resource)
    if conf.get("readonly"):
        raise HTTPException(status_code=403, detail="该对象只允许查看")
    data = _clean_payload(conf, payload)

    # 用户支持重置密码：哈希换掉的同时把会话版本加一，旧 cookie 立即失效
    if conf.get("has_password") and payload.get("password"):
        password = str(payload.get("password") or "")
        if len(password) < 6:
            raise HTTPException(status_code=400, detail="新密码至少 6 位")
        if len(password) > 128:
            raise HTTPException(status_code=400, detail="新密码不能超过 128 位")
        row = db.query_one("SELECT token_version FROM user WHERE id = ?", (item_id,))
        if not row:
            raise HTTPException(status_code=404, detail="记录不存在")
        data["password_hash"] = hash_password(password)
        data["token_version"] = int(row.get("token_version") or 0) + 1

    if not data:
        raise HTTPException(status_code=400, detail="没有可更新的字段")

    if conf["table"] == "user" and "enterprise_id" in data and data["enterprise_id"] is None:
        raise HTTPException(status_code=400, detail="用户必须保留所属企业")

    _require_row(conf, item_id)
    current = db.query_one(f"SELECT * FROM {conf['table']} WHERE id = ?", (item_id,))
    if conf["table"] == "user":
        enterprise_id = data.get("enterprise_id", current["enterprise_id"])
        _active_enterprise(enterprise_id)
        department_id = data.get("department_id", current["department_id"])
        _check_department(enterprise_id, department_id)
    if conf["table"] in ("department", "datasource") and "enterprise_id" in data:
        _active_enterprise(data["enterprise_id"])
    if conf["table"] == "department":
        enterprise_id = data.get("enterprise_id", current["enterprise_id"])
        parent_id = data.get("parent_id", current["parent_id"])
        if parent_id:
            parent = db.query_one(
                "SELECT enterprise_id FROM department WHERE id = ? AND status = 1", (parent_id,)
            )
            if not parent or int(parent["enterprise_id"]) != int(enterprise_id) or int(parent_id) == item_id:
                raise HTTPException(status_code=400, detail="上级部门不存在、跨企业或形成自引用")
    if conf["table"] == "user":
        _guard_admin_account(item_id, user["id"], new_status=data.get("status"), new_role=data.get("role"))
    if conf["table"] == "faq" and data.get("metric_code"):
        if not db.scalar("SELECT id FROM metric WHERE code = ?", (data["metric_code"],)):
            raise HTTPException(status_code=400, detail="关联的指标编码不存在")
    if conf["table"] == "data_dictionary":
        table_name = data.get("table_name", current.get("table_name"))
        column_name = data.get("column_name", current.get("column_name"))
        duplicate = db.scalar(
            "SELECT id FROM data_dictionary WHERE table_name = ? AND column_name = ? AND id <> ?",
            (table_name, column_name, item_id),
        )
        if duplicate:
            raise HTTPException(status_code=409, detail="该表该字段的说明已存在")

    if conf["table"] in ("metric", "knowledge_rule", "report"):
        data["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    assignments = ",".join(f"{k} = ?" for k in data)
    _write(f"UPDATE {conf['table']} SET {assignments} WHERE id = ?", list(data.values()) + [item_id])

    if conf["table"] in ("metric", "data_dictionary", "faq", "knowledge_rule"):
        query_service.reload_cache()
    audit_record("update", user, resource, item_id,
                 detail="更新字段：" + ",".join(k for k in data if k != "password_hash"),
                 ip=request.client.host if request and request.client else "")
    return {"ok": True}


@router.delete("/{resource}/{item_id}")
def remove(resource: str, item_id: int, request: Request = None,
           user: dict = Depends(require_admin)):
    conf = _conf(resource)
    if conf.get("readonly"):
        raise HTTPException(status_code=403, detail="该对象只允许查看")
    _require_row(conf, item_id)
    if conf["table"] == "user":
        _guard_admin_account(item_id, user["id"], new_status=0)

    try:
        if conf["table"] == "report":
            # 后台删除报告也必须走带文件清理的服务，不能只删库留下孤儿 docx
            report_service.delete(item_id)
        elif conf.get("hard_delete"):
            db.execute(f"DELETE FROM {conf['table']} WHERE id = ?", (item_id,))
        else:
            db.execute(f"UPDATE {conf['table']} SET status = 0 WHERE id = ?", (item_id,))
    except Exception as exc:
        if "IntegrityError" in type(exc).__name__ or "FOREIGN KEY" in str(exc).upper():
            raise HTTPException(status_code=409, detail="该记录仍被其他数据引用，无法删除")
        raise

    if conf["table"] in ("metric", "data_dictionary", "faq", "knowledge_rule"):
        query_service.reload_cache()
    audit_record("delete", user, resource, item_id, detail=f"删除{conf['label']}",
                 ip=request.client.host if request and request.client else "")
    return {"ok": True}
