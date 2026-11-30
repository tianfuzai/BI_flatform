"""异常路径与边界回归：登录锁定、令牌、企业范围、外键、超时、导出、审计等。"""

import base64
import io
import json
import time

import pytest
from fastapi.testclient import TestClient

from backend.app import config, security
from backend.app.audit import db as _audit_db
from backend.app.db import db
from backend.app.deps import current_enterprise
from backend.app.main import app
from backend.app.routers import ask as ask_router
from backend.app.services import query_service


@pytest.fixture(scope="module")
def admin_client():
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"username": "admin", "password": "123456"}).status_code == 200
    return c


def _login(username="admin", password="123456"):
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"username": username, "password": password}).status_code == 200
    return c


def test_null_enterprise_user_defaulted(admin_client):
    created = admin_client.post("/api/admin/users", json={
        "username": "tmp_no_ent", "role": "analyst", "password": "abc123"})
    assert created.status_code == 200
    uid = created.json()["id"]
    row = db.query_one("SELECT enterprise_id FROM user WHERE id = ?", (uid,))
    assert row["enterprise_id"] == 1
    db.execute("DELETE FROM user WHERE id = ?", (uid,))


def test_admin_cannot_clear_user_enterprise(admin_client):
    created = admin_client.post("/api/admin/users", json={
        "username": "tmp_clear_ent", "role": "analyst", "password": "abc123"}).json()
    uid = created["id"]
    response = admin_client.put(f"/api/admin/users/{uid}", json={"enterprise_id": None})
    assert response.status_code == 400
    db.execute("DELETE FROM user WHERE id = ?", (uid,))


def test_invalid_foreign_key_returns_409(admin_client):
    response = admin_client.post("/api/admin/users", json={
        "username": "tmp_bad_fk", "role": "analyst", "password": "abc123", "enterprise_id": 99999})
    assert response.status_code == 409


def test_login_lockout_after_five_failures():
    ask_router._recent.clear()
    c = TestClient(app)
    for _ in range(5):
        assert c.post("/api/auth/login", json={
            "username": "lock_probe", "password": "wrong"}).status_code == 401
    assert c.post("/api/auth/login", json={
        "username": "lock_probe", "password": "wrong"}).status_code == 429
    # 清掉内存计数，避免影响别的用例
    from backend.app.routers import auth as auth_router
    auth_router._fails.clear()


def test_token_tampered_rejected():
    c = _login()
    token = c.cookies.get("bi_session")
    bad = token[:-1] + ("0" if token[-1] != "0" else "1")
    other = TestClient(app)
    other.cookies.set("bi_session", bad)
    assert other.get("/api/auth/me").status_code == 401


def test_token_expired_rejected():
    payload = json.dumps({"uid": 1, "name": "admin", "role": "admin", "v": 0,
                          "exp": int(time.time()) - 10}).encode("utf-8")
    body = base64.urlsafe_b64encode(payload).decode("ascii")
    token = f"{body}.{security._sign(payload)}"
    c = TestClient(app)
    c.cookies.set("bi_session", token)
    assert c.get("/api/auth/me").status_code == 401


def test_cookie_flags_and_secure_switch(monkeypatch):
    c = TestClient(app)
    response = c.post("/api/auth/login", json={"username": "admin", "password": "123456"})
    header = response.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header
    assert "secure" not in header

    monkeypatch.setattr(config, "COOKIE_SECURE", True)
    response = c.post("/api/auth/login", json={"username": "admin", "password": "123456"})
    assert "secure" in response.headers["set-cookie"].lower()


def test_docs_disabled_by_default(admin_client):
    assert config.ENABLE_DOCS is False
    assert admin_client.get("/docs").status_code == 404
    assert admin_client.get("/openapi.json").status_code == 404


def test_csrf_same_origin_allowed():
    response = TestClient(app).post(
        "/api/auth/login", json={"username": "admin", "password": "123456"},
        headers={"Origin": "http://testserver", "Host": "testserver"},
    )
    assert response.status_code == 200


def test_search_wildcard_does_not_change_result(admin_client):
    plain = admin_client.get("/api/admin/enterprises").json()["total"]
    wildcard = admin_client.get("/api/admin/enterprises", params={"q": "%"}).json()["total"]
    assert wildcard == plain


def test_export_filename_is_sanitized(admin_client):
    report = admin_client.post("/api/reports", json={"title": "报告/测试:<>?*|"}).json()
    response = admin_client.get(f"/api/reports/{report['id']}/export")
    assert response.status_code == 200
    disposition = response.headers["content-disposition"]
    assert "/" not in disposition and "\\" not in disposition
    admin_client.delete(f"/api/reports/{report['id']}")


def test_report_docx_has_real_content(admin_client):
    import docx

    report = admin_client.post("/api/reports", json={"title": "DOCX 内容核对"}).json()
    response = admin_client.get(f"/api/reports/{report['id']}/export")
    document = docx.Document(io.BytesIO(response.content))
    text = "\n".join(p.text for p in document.paragraphs)
    assert "核心指标概览" in text
    assert "DOCX 内容核对" in text
    admin_client.delete(f"/api/reports/{report['id']}")


def test_empty_enterprise_report_does_not_crash(admin_client):
    code = f"ENT_EMPTY_{int(time.time())}"
    ent = admin_client.post("/api/admin/enterprises", json={
        "name": "空数据企业", "code": code}).json()
    token = current_enterprise.set(ent["id"])
    try:
        from backend.app.services import report_service
        report = report_service.generate("空数据月报", author="测试", author_id=1)
    finally:
        current_enterprise.reset(token)
    assert report and "暂无" in report["content_md"]
    db.execute("DELETE FROM report WHERE id = ?", (report["id"],))
    db.execute("DELETE FROM enterprise WHERE id = ?", (ent["id"],))


def test_query_timeout_returns_readable_error(monkeypatch):
    monkeypatch.setattr(config, "QUERY_TIMEOUT", 0.2)
    if db.is_sqlite:
        sql = "SELECT COUNT(*) FROM sales_order a, sales_order b, sales_order c"
    else:
        # MySQL 会优化大表 COUNT 的交叉连接，用 SLEEP 稳定触发 socket 读超时
        sql = "SELECT SLEEP(2)"
    with pytest.raises(RuntimeError) as exc:
        db.query(sql, readonly=True)
    assert "查询超时" in str(exc.value)


def test_audit_export_is_recorded(admin_client):
    report = admin_client.post("/api/reports", json={"title": "审计导出"}).json()
    admin_client.get(f"/api/reports/{report['id']}/export")
    rows = admin_client.get("/api/admin/audits").json()["items"]
    assert any(r["action"] == "export" and r["item_id"] == report["id"] for r in rows)
    admin_client.delete(f"/api/reports/{report['id']}")


def test_audit_failure_does_not_break_login(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("audit down")

    monkeypatch.setattr(_audit_db, "execute", boom)
    c = TestClient(app)
    response = c.post("/api/auth/login", json={"username": "admin", "password": "123456"})
    assert response.status_code == 200


def test_known_values_cache_is_per_enterprise(admin_client):
    code = f"ENT_TWO_{int(time.time())}"
    ent = admin_client.post("/api/admin/enterprises", json={
        "name": "第二企业", "code": code}).json()
    query_service.reload_cache()
    token = current_enterprise.set(1)
    try:
        assert query_service.known_values()["region"]
    finally:
        current_enterprise.reset(token)
    token = current_enterprise.set(ent["id"])
    try:
        assert query_service.known_values()["region"] == []
    finally:
        current_enterprise.reset(token)
        db.execute("DELETE FROM enterprise WHERE id = ?", (ent["id"],))


def test_cross_enterprise_report_is_invisible(admin_client):
    stamp = int(time.time())
    ent = admin_client.post("/api/admin/enterprises", json={
        "name": "外部企业", "code": f"ENT_OUT_{stamp}"}).json()
    user = admin_client.post("/api/admin/users", json={
        "username": f"tmp_ent2_{stamp}", "role": "analyst", "password": "abc123",
        "enterprise_id": ent["id"]}).json()
    report = admin_client.post("/api/reports", json={"title": "企业一报告"}).json()

    outsider = _login(f"tmp_ent2_{stamp}", "abc123")
    assert outsider.get("/api/reports").json() == []
    assert outsider.get(f"/api/reports/{report['id']}").status_code == 404
    assert outsider.get(f"/api/reports/{report['id']}/export").status_code == 404

    admin_client.delete(f"/api/reports/{report['id']}")
    db.execute("DELETE FROM user WHERE id = ?", (user["id"],))
    db.execute("DELETE FROM enterprise WHERE id = ?", (ent["id"],))


def test_report_and_question_length_limits(admin_client):
    assert admin_client.post("/api/reports", json={"title": "标" * 61}).status_code == 400
    assert admin_client.post("/api/reports", json={"title": "正常标题", "question": "问" * 201}).status_code == 400
    assert admin_client.post("/api/ask", json={"question": "问" * 201}).status_code == 400


def test_ask_rate_window_recovers():
    from collections import deque
    from backend.app.routers import ask as ask_router

    queue = deque([time.time() - config.ASK_RATE_WINDOW - 1] * config.ASK_RATE_LIMIT)
    ask_router._recent[999] = queue
    ask_router._check_rate(999)
    assert len(queue) == 1


def test_admin_crud_all_resources(admin_client):
    stamp = int(time.time())
    cases = [
        ("departments", {"enterprise_id": 1, "name": f"测试部门{stamp}", "code": f"D{stamp}"}),
        ("datasources", {"enterprise_id": 1, "name": f"测试数据源{stamp}", "type": "sqlite"}),
        ("metrics", {"code": f"m{stamp}", "name": "测试指标", "expr": "SUM(amount)"}),
        ("reports", {"title": f"后台报表{stamp}"}),
        ("users", {"username": f"tmp_crud_{stamp}", "role": "analyst", "password": "abc123"}),
    ]
    created = []
    for resource, payload in cases:
        response = admin_client.post(f"/api/admin/{resource}", json=payload)
        assert response.status_code == 200, (resource, response.text)
        created.append((resource, response.json()["id"]))
    for resource, item_id in created:
        assert admin_client.delete(f"/api/admin/{resource}/{item_id}").status_code == 200
    for resource, item_id in created:
        table = {"departments": "department", "datasources": "datasource", "metrics": "metric",
                 "reports": "report", "users": "user"}[resource]
        db.execute(f"DELETE FROM {table} WHERE id = ?", (item_id,))


def test_internal_error_returns_json(monkeypatch):
    from backend.app.services import metric_service

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(metric_service, "dashboard", boom)
    c = TestClient(app, raise_server_exceptions=False)
    c.post("/api/auth/login", json={"username": "admin", "password": "123456"})
    response = c.get("/api/dashboard")
    assert response.status_code == 500
    assert response.json()["detail"] == "服务内部错误，请稍后重试"
