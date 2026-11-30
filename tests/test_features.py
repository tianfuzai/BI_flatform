"""任务1/3/4 新增能力的回归测试：知识库、筛选、流式问数、报告版本、问数历史。"""

import json
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.db import db
from backend.app.main import app
from backend.app.services import asr_service, query_service

EXPECTED_TABLES = {
    "enterprise", "department", "user", "datasource", "sales_order",
    "sales_target", "metric", "data_dictionary", "report", "query_log", "audit_log",
}


def login(username: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/api/auth/login", json={"username": username, "password": "123456"})
    assert response.status_code == 200, response.text
    return client


@pytest.fixture(scope="module")
def admin():
    return login("admin")


@pytest.fixture(scope="module")
def analyst():
    return login("analyst")


@pytest.fixture(scope="module")
def manager():
    return login("manager")


# ---------------- 任务1：知识库 ----------------
def test_dictionary_covers_all_tables():
    rows = db.query("SELECT DISTINCT table_name FROM data_dictionary")
    tables = {row["table_name"] for row in rows}
    missing = EXPECTED_TABLES - tables
    assert not missing, f"字段字典缺少表：{missing}"


def test_dictionary_columns_match_real_schema():
    """字典里的字段名必须真实存在，否则检索到的口径会指向不存在的列。"""
    if not db.is_sqlite:
        pytest.skip("PRAGMA 反射只在 SQLite 下验证，MySQL 侧由建表脚本保证")
    rows = db.query("SELECT table_name, column_name FROM data_dictionary")
    for row in rows:
        table, column = row["table_name"], row["column_name"]
        if table not in EXPECTED_TABLES:
            continue
        columns = db.query(f"PRAGMA table_info({table})")
        names = {item["name"] for item in columns}
        assert column in names, f"字段字典里的 {table}.{column} 在库里不存在"


def test_faq_seeded_and_served(admin):
    data = admin.get("/api/suggestions").json()
    assert data["items"]
    assert len(data["items"]) >= 8
    faqs = admin.get("/api/admin/faqs").json()
    assert faqs["total"] >= 8


def test_faq_requires_existing_metric(admin):
    response = admin.post("/api/admin/faqs", json={"question": "口径问题", "metric_code": "not_exists"})
    assert response.status_code == 400


def test_dictionary_crud(admin):
    payload = {"table_name": "sales_order", "column_name": "test_col", "data_type": "TEXT", "comment": "测试列"}
    created = admin.post("/api/admin/dictionary", json=payload)
    assert created.status_code == 200
    item_id = created.json()["id"]
    try:
        duplicate = admin.post("/api/admin/dictionary", json=payload)
        assert duplicate.status_code == 409

        updated = admin.put(f"/api/admin/dictionary/{item_id}", json={"comment": "测试列已改"})
        assert updated.status_code == 200
    finally:
        assert admin.delete(f"/api/admin/dictionary/{item_id}").status_code == 200


def test_knowledge_rule_crud(admin):
    created = admin.post("/api/admin/knowledge", json={"title": "测试规则", "content": "测试口径说明"})
    assert created.status_code == 200
    item_id = created.json()["id"]
    assert admin.put(f"/api/admin/knowledge/{item_id}", json={"content": "新的口径说明"}).status_code == 200
    assert admin.delete(f"/api/admin/knowledge/{item_id}").status_code == 200


# ---------------- 任务4：看板筛选 ----------------
def test_dashboard_periods_and_filters(admin):
    data = admin.get("/api/dashboard?period=last_month").json()
    assert data["period"] == "last_month"
    assert data["overview"]["period_label"]

    filtered = admin.get("/api/dashboard?period=current_month&region=华东").json()
    assert filtered["filters"] == {"region": "华东"}
    # 带筛选时不再计算月度目标完成率，避免口径错位
    assert filtered["overview"]["target"]["completion"] is None


def test_dashboard_rejects_bad_input(admin):
    assert admin.get("/api/dashboard?period=last_decade").status_code == 400
    assert admin.get("/api/dashboard?region=不存在的区域").status_code == 400
    assert admin.get("/api/dashboard?region=" + "长" * 30).status_code == 400


def test_filters_endpoint(admin):
    data = admin.get("/api/filters").json()
    assert data["region"] and data["channel"] and data["category"]


def test_breakdown_with_filter(admin):
    data = admin.get("/api/breakdown?dimension=channel&period=last_month&region=华东").json()
    assert data["rows"]
    assert data["period"] == "last_month"
    assert abs(sum(row["share"] for row in data["rows"]) - 100) < 1.5


# ---------------- 任务3：Agent 主链路与流式 ----------------
def test_ask_returns_snippet_and_tools(admin):
    data = admin.post("/api/ask", json={"question": "近6个月销售额趋势"}).json()
    assert data["status"] == "ok"
    assert data["snippet"]
    tools = [step["tool"] for step in data["trace"]]
    for expected in ("metric_calc", "chart_gen", "anomaly_detect", "report_snippet"):
        assert expected in tools


def test_anomaly_has_three_layer_attribution(admin):
    data = admin.get("/api/anomalies").json()
    if not data["items"]:
        pytest.skip("当前数据没有异常点")
    item = data["items"][0]
    dims = {a["dimension"] for a in item["attribution"]}
    assert {"region", "channel", "category"} <= dims


def test_ask_stream_events(admin):
    with admin.stream("POST", "/api/ask/stream", json={"question": "本月销售额"}) as response:
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        body = "".join(response.iter_text())

    events = [line[6:] for line in body.splitlines() if line.startswith("data: ")]
    assert events
    payloads = [json.loads(item) for item in events]
    kinds = [payload["type"] for payload in payloads]
    assert "step" in kinds
    assert kinds[-1] in ("result", "error")
    result = next((p["data"] for p in payloads if p["type"] == "result"), None)
    assert result and result["status"] in ("ok", "clarify")


def test_ask_stream_rejects_invalid_month(admin):
    response = admin.post("/api/ask/stream", json={"question": "2026年13月销售额"})
    assert response.status_code == 400


def test_llm_sql_gate():
    ok, _, reason = query_service.check_llm_sql(
        "SELECT SUM(amount) AS metric_value FROM sales_order WHERE enterprise_id = ? AND status = 'paid'"
    )
    assert ok, reason

    denied, _, _ = query_service.check_llm_sql("SELECT SUM(amount) AS metric_value FROM sales_order")
    assert not denied

    no_alias, _, _ = query_service.check_llm_sql(
        "SELECT SUM(amount) AS total FROM sales_order WHERE enterprise_id = ?"
    )
    assert not no_alias


# ---------------- 任务4：报告编辑与版本 ----------------
def test_report_edit_revision_and_permission(analyst, manager, admin):
    created = analyst.post("/api/reports", json={"title": "版本测试报告", "question": ""}).json()
    report_id = created["id"]
    try:
        # 作者可以改
        updated = analyst.put(f"/api/reports/{report_id}", json={"content_md": "# 标题\n\n改过的正文"})
        assert updated.status_code == 200
        assert "改过的正文" in updated.json()["content_md"]

        revisions = analyst.get(f"/api/reports/{report_id}/revisions").json()
        assert len(revisions) >= 1
        revision = analyst.get(f"/api/reports/{report_id}/revisions/{revisions[0]['id']}").json()
        assert revision["content_md"]

        # 同事只读
        assert manager.put(f"/api/reports/{report_id}", json={"title": "抢改"}).status_code == 403
        # 空正文拒绝
        assert analyst.put(f"/api/reports/{report_id}", json={"content_md": "   "}).status_code == 400
        # 非法状态拒绝
        assert analyst.put(f"/api/reports/{report_id}", json={"status": "archived"}).status_code == 400
        # 管理员可以改
        assert admin.put(f"/api/reports/{report_id}", json={"status": "published"}).status_code == 200
    finally:
        admin.delete(f"/api/reports/{report_id}")


# ---------------- 任务4：问数历史 ----------------
def test_history_scope_and_detail(admin, analyst):
    analyst.post("/api/ask", json={"question": "本月订单数"})
    mine = analyst.get("/api/history?page=1&size=5").json()
    assert mine["total"] >= 1
    assert all(item["id"] for item in mine["items"])

    item = mine["items"][0]
    detail = analyst.get(f"/api/history/{item['id']}").json()
    assert detail["question"]
    assert analyst.get("/api/history?scope=all").json()["scope"] == "all"

    # 普通账号不能读别人的记录：直接取一条其他用户的日志来试
    other = db.query_one(
        "SELECT ql.id FROM query_log ql JOIN user u ON u.id = ql.user_id WHERE u.username <> 'analyst' LIMIT 1"
    )
    if other:
        assert analyst.get(f"/api/history/{other['id']}").status_code == 404

    assert analyst.get("/api/history/99999999").status_code == 404


def test_history_pagination_bounds(admin):
    assert admin.get("/api/history?page=0").status_code == 422
    assert admin.get("/api/history?size=101").status_code == 422


# ---------------- 任务3：本地语音识别 ----------------
VOICE_WAV = Path(__file__).parent / "fixtures" / "voice_cn.wav"


def test_voice_status_requires_login():
    anonymous = TestClient(app)
    assert anonymous.get("/api/ask/voice/status").status_code == 401
    assert anonymous.post("/api/ask/voice", content=b"\x00" * 3200).status_code == 401


def test_voice_status_shape(admin):
    data = admin.get("/api/ask/voice/status").json()
    assert data["sample_rate"] == 16000
    assert data["max_seconds"] == 60
    assert isinstance(data["available"], bool)
    assert data["reason"]


def test_voice_rejects_bad_payload(admin):
    # 空录音
    assert admin.post("/api/ask/voice", content=b"").status_code == 400
    # 采样率不对，前端必须统一重采样到 16k
    assert admin.post("/api/ask/voice?sample_rate=8000", content=b"\x00" * 32000).status_code == 400
    # 超过 60 秒上限，直接 413，不白跑一次识别
    too_long = b"\x00" * (asr_service.MAX_BYTES + 2)
    assert admin.post("/api/ask/voice", content=too_long).status_code == 413


def test_voice_normalize_text():
    assert asr_service.normalize_text("二零二六 年 十一月 销售额 是多少") == "2026年11月销售额是多少"
    assert asr_service.normalize_text("上一个月 的 订单数") == "上个月的订单数"
    assert asr_service.normalize_text("") == ""


@pytest.mark.skipif(not asr_service.available()[0], reason="本机没有可用的 Vosk 模型")
def test_voice_recognizes_chinese_fixture(admin):
    with wave.open(str(VOICE_WAV)) as handle:
        assert handle.getframerate() == 16000
        assert handle.getnchannels() == 1
        pcm = handle.readframes(handle.getnframes())
    response = admin.post("/api/ask/voice", content=pcm,
                          headers={"Content-Type": "application/octet-stream"})
    assert response.status_code == 200, response.text
    text = response.json()["text"]
    assert "销售额" in text
    assert "11月" in text or "十一月" in text
