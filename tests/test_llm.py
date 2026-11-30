"""大模型客户端测试：用本地假 OpenAI 服务覆盖成功、失败、超时和冷却。"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from backend.app import config
from backend.app.llm.client import llm
from backend.app.services import query_service


class _Handler(BaseHTTPRequestHandler):
    mode = "ok"

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("content-length") or 0)
        self.rfile.read(length)
        if self.mode == "slow":
            time.sleep(1.0)
        if self.mode == "fail":
            body = b'{"error": "mock failure"}'
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.mode == "empty_choices":
            body = b'{"choices": []}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.mode == "html":
            body = b"<html>proxy error</html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        body = json.dumps({
            "choices": [{"message": {"content": "模型结论：本月销售额保持增长。"}}]
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture()
def fake_llm(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setattr(config, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(config, "LLM_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setattr(config, "LLM_TIMEOUT", 0.3)
    llm.calls = 0
    llm.failures = 0
    llm.consecutive_failures = 0
    llm.last_failure_at = 0.0
    _Handler.mode = "ok"
    yield server
    server.shutdown()
    server.server_close()


def test_llm_success_and_status(fake_llm):
    _Handler.mode = "ok"
    assert llm.chat("system", "user") == "模型结论：本月销售额保持增长。"
    assert llm.calls == 1
    assert llm.failures == 0
    status = llm.status()
    assert status["configured"] is True
    assert status["mode"] == "大模型增强"


def test_llm_http_error_falls_back(fake_llm):
    _Handler.mode = "fail"
    assert llm.chat("system", "user") is None
    assert llm.failures == 1
    assert llm.consecutive_failures == 1


def test_llm_timeout_falls_back(fake_llm, monkeypatch):
    _Handler.mode = "slow"
    monkeypatch.setattr(config, "LLM_TIMEOUT", 0.1)
    started = time.time()
    assert llm.chat("system", "user") is None
    assert time.time() - started < 0.8
    assert llm.failures == 1


def test_llm_malformed_200_falls_back(fake_llm):
    for mode in ("empty_choices", "html"):
        _Handler.mode = mode
        assert llm.chat("system", "user") is None
    assert llm.failures == 2


def test_llm_cooldown_skips_calls(fake_llm):
    _Handler.mode = "fail"
    for _ in range(3):
        assert llm.chat("system", "user") is None
    assert llm.consecutive_failures == 3
    assert llm.cooling is True
    count = llm.calls
    assert llm.chat("system", "user") is None
    assert llm.calls == count  # 冷却期间不再发请求


def test_llm_recovers_after_cooldown(fake_llm):
    _Handler.mode = "ok"
    llm.consecutive_failures = 3
    llm.last_failure_at = time.time() - config.LLM_COOLDOWN_SECONDS - 1
    assert llm.cooling is False
    assert llm.chat("system", "user")
    assert llm.consecutive_failures == 0


def test_explain_uses_llm_and_falls_back(fake_llm):
    metric = query_service.get_metric("gmv")
    intent = query_service.Intent(question="本月销售额", metric_code="gmv", metric=metric,
                                  start="2026-11-01", end="2026-11-30", period_label="2026年11月",
                                  dimension=None)
    result = query_service.run_query("gmv", "2026-11-01", "2026-11-30")
    text, used = query_service.explain(intent, result)
    assert used is True
    assert text == "模型结论：本月销售额保持增长。"

    _Handler.mode = "fail"
    llm.consecutive_failures = 0
    text, used = query_service.explain(intent, result)
    assert used is False
    assert "销售额" in text
