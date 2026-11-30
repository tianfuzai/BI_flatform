"""安全边界回归：空企业报告、作者 id、停用企业、锁定计数、SQL 逗号表、目标范围。"""

import time

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app import config
from backend.app.routers import auth as auth_module
from backend.app import sqlguard
from backend.app.agent import registry as agent_registry
from backend.app.db import db
from backend.app.deps import current_enterprise
from backend.app.main import app
from backend.app.services import metric_service, query_service
from backend.app.routers import ask as ask_router
from backend.app.routers import reports as reports_router


@pytest.fixture(scope="module")
def admin_client():
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"username": "admin", "password": "123456"}).status_code == 200
    return c


def _login(username="admin", password="123456"):
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"username": username, "password": password}).status_code == 200
    return c


def test_sqlguard_blocks_comma_joins():
    for sql in [
        "SELECT amount FROM sales_order a, user b LIMIT 1",
        "SELECT amount FROM sales_order a, audit_log b LIMIT 1",
        "SELECT amount FROM sales_order a, (SELECT 1) b LIMIT 1",
    ]:
        ok, _, reason = sqlguard.validate(sql)
        assert not ok, sql
        assert "逗号" in reason or "未授权" in reason


def test_admin_report_status_and_required_fields(admin_client):
    created = admin_client.post("/api/admin/reports", json={
        "title": "后台状态报表", "status": "draft"})
    assert created.status_code == 200, created.text
    rid = created.json()["id"]
    assert admin_client.put(f"/api/admin/reports/{rid}", json={"status": "published"}).status_code == 200
    assert admin_client.put(f"/api/admin/reports/{rid}", json={"status": "drafting"}).status_code == 400
    assert admin_client.delete(f"/api/admin/reports/{rid}").status_code == 200

    assert admin_client.put("/api/admin/enterprises/1", json={"name": ""}).status_code == 400
    assert admin_client.put("/api/admin/metrics/1", json={"expr": ""}).status_code == 400
    assert admin_client.put("/api/admin/users/1", json={"username": ""}).status_code == 400


def test_admin_report_has_enterprise_and_author(admin_client):
    created = admin_client.post("/api/admin/reports", json={"title": "归属核对报表"})
    assert created.status_code == 200
    rid = created.json()["id"]
    row = db.query_one("SELECT enterprise_id, author_id FROM report WHERE id = ?", (rid,))
    assert row["enterprise_id"] == 1
    assert row["author_id"] == 1
    admin_client.delete(f"/api/admin/reports/{rid}")


def test_admin_delete_report_removes_docx(admin_client):
    report = admin_client.post("/api/reports", json={"title": "后台删除文件核对"}).json()
    admin_client.get(f"/api/reports/{report['id']}/export")
    path = config.REPORT_OUT_DIR / f"report_{report['id']}.docx"
    assert path.exists()
    assert admin_client.delete(f"/api/admin/reports/{report['id']}").status_code == 200
    assert not path.exists()


def test_legacy_null_report_is_not_visible():
    with pytest.raises(HTTPException) as exc:
        reports_router._visible({"enterprise_id": None}, {"enterprise_id": 1})
    assert exc.value.status_code == 404


def test_report_author_is_user_id_not_display_name(admin_client):
    report = admin_client.post("/api/reports", json={"title": "显示名越权回归"}).json()
    users = admin_client.get("/api/admin/users", params={"q": "analyst"}).json()["items"]
    analyst = next(u for u in users if u["username"] == "analyst")
    old_name = analyst["display_name"]
    analyst_client = _login("analyst")
    try:
        assert admin_client.put(f"/api/admin/users/{analyst['id']}", json={
            "display_name": "系统管理员"}).status_code == 200
        assert analyst_client.delete(f"/api/reports/{report['id']}").status_code == 403
    finally:
        admin_client.put(f"/api/admin/users/{analyst['id']}", json={"display_name": old_name})
        admin_client.delete(f"/api/reports/{report['id']}")


def test_disabled_enterprise_blocks_new_and_existing_sessions(admin_client):
    stamp = int(time.time())
    ent = admin_client.post("/api/admin/enterprises", json={
        "name": "停用回归企业", "code": f"OFFREG{stamp}", "status": 1}).json()
    user = admin_client.post("/api/admin/users", json={
        "username": f"offreg{stamp}", "password": "abc123", "enterprise_id": ent["id"]}).json()
    member = _login(f"offreg{stamp}", "abc123")
    try:
        assert admin_client.put(f"/api/admin/enterprises/{ent['id']}", json={"status": 0}).status_code == 200
        assert member.get("/api/auth/me").status_code == 401
        assert TestClient(app).post("/api/auth/login", json={
            "username": f"offreg{stamp}", "password": "abc123"}).status_code == 403
    finally:
        db.execute("DELETE FROM user WHERE username = ?", (f"offreg{stamp}",))
        db.execute("DELETE FROM enterprise WHERE id = ?", (ent["id"],))


def test_invalid_period_and_window_are_400(admin_client):
    ask_router._recent.clear()
    for question in ["2026年13月销售额是多少", "近999999个月销售额趋势", "近0个月销售额趋势"]:
        response = admin_client.post("/api/ask", json={"question": question})
        assert response.status_code == 400, (question, response.text)
        assert "月份" in response.text or "时间范围" in response.text


def test_target_and_period_value_are_enterprise_scoped():
    stamp = int(time.time())
    ent = db.execute(
        "INSERT INTO enterprise (name, code, status, created_at) VALUES (?,?,?,?)",
        (f"目标回归企业{stamp}", f"TARGETREG{stamp}", 1, "2026-11-28 00:00:00"),
    )
    dep = db.execute("INSERT INTO department (enterprise_id, name, status) VALUES (?,?,1)",
                     (ent, f"目标回归部门{stamp}"))
    db.execute("INSERT INTO sales_target (enterprise_id, department_id, month, target_amount)"
               " VALUES (?,?,?,?)", (ent, dep, "2026-11", 100000))
    try:
        from datetime import date
        token = current_enterprise.set(1)
        try:
            original = metric_service.overview(date(2026, 11, 28))["target"]["amount"]
        finally:
            current_enterprise.reset(token)
        token = current_enterprise.set(ent)
        try:
            isolated = metric_service.overview(date(2026, 11, 28))["target"]["amount"]
        finally:
            current_enterprise.reset(token)
        assert isolated == 100000
        assert original != isolated
    finally:
        db.execute("DELETE FROM sales_target WHERE enterprise_id = ?", (ent,))
        db.execute("DELETE FROM department WHERE enterprise_id = ?", (ent,))
        db.execute("DELETE FROM enterprise WHERE id = ?", (ent,))

    metric = query_service.get_metric("gmv")
    intent = query_service.Intent(question="", metric_code="gmv", metric=metric,
                                  start="2026-11-01", end="2026-11-30", period_label="")
    token = current_enterprise.set(None)
    try:
        with pytest.raises(PermissionError):
            query_service._period_value(metric, intent, "2026-10-01", "2026-10-31")
    finally:
        current_enterprise.reset(token)


def test_lockout_is_not_flushed_by_noise():
    auth_module._fails.clear()
    key = "127.0.0.1::lock-proof"
    for _ in range(auth_module.MAX_FAILS):
        auth_module._record_fail(key)
    for i in range(2001):
        auth_module._record_fail(f"127.0.0.1::noise:{i}")
    assert key in auth_module._fails
    with pytest.raises(HTTPException) as exc:
        auth_module._check_lock(key)
    assert exc.value.status_code == 429
    auth_module._fails.clear()


def test_lockout_key_is_casefolded():
    from types import SimpleNamespace

    request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))
    assert auth_module._fail_key(request, "Admin") == auth_module._fail_key(request, "admin")


def test_schema_is_admin_only():
    member = _login("analyst")
    assert member.get("/api/schema").status_code == 403
    admin = _login("admin")
    assert admin.get("/api/schema").status_code == 200


def test_health_headers_and_body_limit(admin_client):
    health = admin_client.get("/api/health")
    assert health.status_code == 200
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"
    huge = admin_client.post("/api/auth/login", content=b"x" * (config.MAX_BODY_BYTES + 1),
                             headers={"Content-Type": "application/json"})
    assert huge.status_code == 413


def test_tool_trace_does_not_leak_exception():
    @agent_registry.register("__boom_test", "测试用抛出工具")
    def _boom():
        raise RuntimeError("SELECT secret FROM internal_table D:/secret/path")

    result = agent_registry.run("__boom_test")
    assert result["ok"] is False
    assert result["error"] == "工具执行失败"
    assert "secret" not in str(result)

