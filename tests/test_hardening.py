"""安全加固专项测试：会话吊销、审计、限流、CSRF、文件清理、只读授权。"""

import pytest
from fastapi.testclient import TestClient

from backend.app import config
from backend.app.db import db
from backend.app.main import app
from backend.app.deps import current_enterprise


@pytest.fixture(scope="module")
def admin_client():
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"username": "admin", "password": "123456"}).status_code == 200
    return c


def test_session_revoked_after_password_reset(admin_client):
    created = admin_client.post("/api/admin/users", json={
        "username": "tmp_revoke", "role": "analyst", "password": "abc123"}).json()
    uid = created["id"]

    victim = TestClient(app)
    assert victim.post("/api/auth/login", json={"username": "tmp_revoke", "password": "abc123"}).status_code == 200
    assert victim.get("/api/auth/me").status_code == 200

    reset = admin_client.put(f"/api/admin/users/{uid}", json={"password": "newpass123"})
    assert reset.status_code == 200
    # 旧会话版本对不上，立刻失效
    assert victim.get("/api/auth/me").status_code == 401

    old = TestClient(app)
    assert old.post("/api/auth/login", json={"username": "tmp_revoke", "password": "abc123"}).status_code == 401
    db.execute("DELETE FROM user WHERE username = 'tmp_revoke'")


def test_audit_log_records_admin_actions(admin_client):
    item = admin_client.post("/api/admin/enterprises", json={"name": "审计测试", "code": "ENT_AUDIT"})
    item_id = item.json()["id"]
    admin_client.delete(f"/api/admin/enterprises/{item_id}")
    db.execute("DELETE FROM enterprise WHERE code = 'ENT_AUDIT'")

    data = admin_client.get("/api/admin/audits").json()
    actions = {(row["action"], row["resource"]) for row in data["items"]}
    assert ("create", "enterprises") in actions
    assert ("delete", "enterprises") in actions
    assert ("login", "auth") in actions


def test_audit_is_readonly(admin_client):
    assert admin_client.post("/api/admin/audits", json={"action": "x"}).status_code == 403


def test_ask_rate_limit():
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"username": "manager", "password": "123456"}).status_code == 200
    for _ in range(20):
        assert c.post("/api/ask", json={"question": "本月销售额是多少"}).status_code == 200
    assert c.post("/api/ask", json={"question": "本月销售额是多少"}).status_code == 429


def test_cross_site_request_rejected():
    c = TestClient(app)
    response = c.post("/api/auth/login", json={"username": "admin", "password": "123456"},
                      headers={"Origin": "http://evil.example.com"})
    assert response.status_code == 403


def test_export_file_removed_with_report(admin_client):
    report = admin_client.post("/api/reports", json={"title": "文件清理测试"}).json()
    admin_client.get(f"/api/reports/{report['id']}/export")
    path = config.REPORT_OUT_DIR / f"report_{report['id']}.docx"
    assert path.exists()
    admin_client.delete(f"/api/reports/{report['id']}")
    assert not path.exists()


def test_readonly_connection_blocks_system_tables():
    with pytest.raises(Exception):
        db.query('SELECT * FROM "user" LIMIT 5', (), readonly=True)


def test_query_is_scoped_by_enterprise():
    from backend.app.services import query_service

    metric = query_service.get_metric("gmv")
    intent = query_service.Intent(question="", metric_code="gmv", metric=metric, start=None, end=None,
                                  period_label="", dimension=None)
    token = current_enterprise.set(None)
    try:
        with pytest.raises(PermissionError):
            query_service.build_sql(intent)
    finally:
        current_enterprise.reset(token)

    sql, params = query_service.build_sql(intent)
    assert "enterprise_id = ?" in sql
    assert 1 in params
