"""接口级测试：登录、权限、看板、问数、报告。"""

import pytest
from fastapi.testclient import TestClient

from backend.app.db import db
from backend.app.main import app


@pytest.fixture(scope="module")
def client():
    c = TestClient(app)
    response = c.post("/api/auth/login", json={"username": "admin", "password": "123456"})
    assert response.status_code == 200
    return c


def test_login_wrong_password():
    c = TestClient(app)
    response = c.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert response.status_code == 401


def test_dashboard_requires_login():
    c = TestClient(app)
    assert c.get("/api/dashboard").status_code == 401


def test_dashboard_ok(client):
    data = client.get("/api/dashboard").json()
    assert data["overview"]["cards"]
    assert len(data["trend"]["categories"]) == 12
    assert data["overview"]["target"]["completion"] is not None


def test_ask_ok(client):
    data = client.post("/api/ask", json={"question": "近6个月销售额趋势"}).json()
    assert data["status"] == "ok"
    assert len(data["rows"]) == 6
    assert data["chart"]["type"] == "line"
    assert [step["tool"] for step in data["trace"]][0] == "rag_retrieve"
    assert data["sql"]


def test_ask_clarify(client):
    data = client.post("/api/ask", json={"question": "今天天气怎么样"}).json()
    assert data["status"] == "clarify"
    assert data["suggestions"]


def test_ask_invalid_input(client):
    assert client.post("/api/ask", json={"question": "  "}).status_code == 400


def test_report_generate_and_export(client):
    created = client.post("/api/reports", json={"title": "测试报告", "question": "本月销售额"}).json()
    assert created["id"]
    assert "核心指标概览" in created["content_md"]

    exported = client.get(f"/api/reports/{created['id']}/export")
    assert exported.status_code == 200
    assert "wordprocessingml" in exported.headers["content-type"]

    client.delete(f"/api/reports/{created['id']}")


def test_admin_permission(client):
    """后台管理只允许管理员访问。"""
    c = TestClient(app)
    c.post("/api/auth/login", json={"username": "analyst", "password": "123456"})
    assert c.get("/api/admin/stats").status_code == 403
    assert client.get("/api/admin/stats").status_code == 200


def test_admin_crud(client):
    created = client.post("/api/admin/enterprises", json={"name": "测试企业", "code": "ENT_TEST"})
    assert created.status_code == 200
    item_id = created.json()["id"]

    updated = client.put(f"/api/admin/enterprises/{item_id}", json={"industry": "测试行业"})
    assert updated.status_code == 200

    deleted = client.delete(f"/api/admin/enterprises/{item_id}")
    assert deleted.status_code == 200

    # 接口是软删除（status=0），测试结束把这条记录真正清掉，避免污染演示数据
    db.execute("DELETE FROM enterprise WHERE code = 'ENT_TEST'")


def test_admin_create_requires_password(client):
    response = client.post("/api/admin/users", json={"username": "tmp_no_pwd", "role": "analyst"})
    assert response.status_code == 400
    assert "密码" in response.json()["detail"]


def test_admin_input_validation_and_conflict(client):
    bad_role = client.post("/api/admin/users", json={
        "username": "tmp_role", "role": "root", "password": "123456"})
    assert bad_role.status_code == 400

    bad_status = client.put("/api/admin/enterprises/1", json={"status": "abc"})
    assert bad_status.status_code == 400

    duplicate = client.post("/api/admin/enterprises", json={"name": "重复企业", "code": "ENT001"})
    assert duplicate.status_code == 409


def test_admin_cannot_disable_self(client):
    response = client.put("/api/admin/users/1", json={"status": 0})
    assert response.status_code == 400
    assert "当前登录" in response.json()["detail"]


def test_admin_delete_missing_row(client):
    assert client.delete("/api/admin/enterprises/99999").status_code == 404
    assert client.put("/api/admin/enterprises/99999", json={"industry": "x"}).status_code == 404


def test_logs_only_for_admin():
    c = TestClient(app)
    c.post("/api/auth/login", json={"username": "manager", "password": "123456"})
    assert c.get("/api/logs").status_code == 403


def test_query_params_validated(client):
    assert client.get("/api/trend?metric_code=not_exist").status_code == 404
    assert client.get("/api/breakdown?dimension=not_exist").status_code == 400
    assert client.get("/api/breakdown?period=not_exist").status_code == 400


def test_report_delete_only_for_author(client):
    created = client.post("/api/reports", json={"title": "权限测试报告"}).json()
    other = TestClient(app)
    other.post("/api/auth/login", json={"username": "analyst", "password": "123456"})
    assert other.delete(f"/api/reports/{created['id']}").status_code == 403
    assert other.get(f"/api/reports/{created['id']}").status_code == 200
    client.delete(f"/api/reports/{created['id']}")
