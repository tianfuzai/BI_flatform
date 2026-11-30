"""页面级端到端测试：真实起一个服务，用 Chrome 走登录、看板、问数、报告、后台。

跑之前确认本机装了 Chrome；没有浏览器时整组跳过，不影响接口测试。
"""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

pw = pytest.importorskip("playwright.sync_api")
sync_playwright = pw.sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def live_server(tmp_path_factory):
    db_path = tmp_path_factory.mktemp("e2e") / "e2e.db"
    port = _free_port()
    env = os.environ.copy()
    env["BI_DB_URL"] = f"sqlite:///{db_path.as_posix()}"
    env["BI_SECRET_KEY"] = "e2e-test-secret"
    env["BI_ENABLE_DOCS"] = "0"
    subprocess.run([sys.executable, "-m", "backend.scripts.init_db", "--reset"],
                   cwd=ROOT, env=env, check=True, capture_output=True, text=True)
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:app",
         "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            if httpx.get(base + "/api/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.3)
    else:
        proc.terminate()
        pytest.fail("E2E 服务未能启动")
    yield base
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="chrome", headless=True)
        except Exception as exc:  # 没装 Chrome 时跳过
            pytest.skip(f"Chrome 不可用：{exc}")
        yield browser
        browser.close()


def _login(browser, base, username="admin", password="123456"):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    errors = []
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.goto(base + "/login", wait_until="networkidle")
    page.fill("#username", username)
    page.fill("#password", password)
    page.click("#loginForm button[type=submit]")
    page.wait_for_url(base + "/", timeout=15000)
    page.wait_for_selector("#cards .card", timeout=15000)
    return context, page, errors


def test_login_and_dashboard(live_server, browser):
    context, page, errors = _login(browser, live_server)
    assert page.locator("#cards .card").count() == 7
    assert "2026年11月" in page.locator("#periodLabel").inner_text()
    assert not errors
    context.close()


def test_analyst_cannot_open_admin(live_server, browser):
    context, page, errors = _login(browser, live_server, "analyst")
    page.goto(live_server + "/admin", wait_until="networkidle")
    assert page.url.rstrip("/") == live_server
    assert not errors
    context.close()


def test_ask_page_renders_chart_and_trace(live_server, browser):
    context, page, errors = _login(browser, live_server)
    page.goto(live_server + "/ask", wait_until="networkidle")
    page.fill("#question", "近6个月销售额趋势如何")
    page.click("#askBtn")
    page.wait_for_selector("#result .answer", timeout=20000)
    page.wait_for_timeout(1500)
    text = page.locator("#result").inner_text()
    assert "销售额" in text
    assert page.locator("#result svg").count() >= 1
    assert page.locator("#result table tbody tr").count() == 6
    assert "rag_retrieve" in text and "sql_query" in text
    assert not errors
    context.close()


def test_dashboard_filter_linkage(live_server, browser):
    context, page, errors = _login(browser, live_server)
    page.select_option("#regionSelect", "华东")
    page.wait_for_selector("#activeFilters .chip", timeout=15000)
    page.wait_for_timeout(800)
    assert "区域：华东" in page.locator("#activeFilters").inner_text()
    # 带筛选时目标完成率不参与计算，卡片从 7 张变成 6 张
    assert page.locator("#cards .card").count() == 6

    page.click("#activeFilters .chip")
    page.wait_for_timeout(800)
    assert page.locator("#cards .card").count() == 7
    assert not errors
    context.close()


def test_history_page_and_report_edit(live_server, browser):
    context, page, errors = _login(browser, live_server)

    page.goto(live_server + "/history", wait_until="networkidle")
    page.wait_for_selector("#historyList table, #historyList .empty", timeout=15000)
    assert "问数历史" in page.locator(".page-head").inner_text()

    page.goto(live_server + "/reports", wait_until="networkidle")
    page.fill("#title", "E2E 可编辑报告")
    page.click("#reportForm button[type=submit]")
    page.wait_for_selector("#reportList table", timeout=20000)
    page.wait_for_timeout(800)
    page.locator('#reportList button', has_text="编辑").first.click()
    page.wait_for_selector("#editorPanel", state="visible", timeout=15000)
    page.fill("#editorContent", "# E2E 可编辑报告\n\n这是端到端测试改过的正文。")
    page.locator('#editorPanel button', has_text="保存").first.click()
    page.wait_for_timeout(1200)
    page.wait_for_selector("#previewBody", timeout=15000)
    assert "端到端测试改过的正文" in page.locator("#previewBody").inner_text()

    page.locator('#previewPanel button', has_text="历史版本").first.click()
    page.wait_for_selector("#revisionModal.show", timeout=15000)
    assert page.locator("#revisionBody table tbody tr").count() >= 1
    page.click("#revisionModal .modal-close")
    assert not errors
    context.close()


def test_report_generate_and_export(live_server, browser):
    context, page, errors = _login(browser, live_server)
    page.goto(live_server + "/reports", wait_until="networkidle")
    page.fill("#title", "E2E 月度报告")
    page.click("#reportForm button[type=submit]")
    page.wait_for_selector("#reportList table", timeout=20000)
    page.wait_for_timeout(800)
    assert "E2E 月度报告" in page.locator("#reportList").inner_text()
    with page.expect_download(timeout=20000) as download_info:
        page.locator('#reportList a', has_text="导出").first.click()
    download = download_info.value
    assert download.suggested_filename.endswith(".docx")
    assert not errors
    context.close()


def test_admin_audit_tab_readonly(live_server, browser):
    context, page, errors = _login(browser, live_server)
    page.goto(live_server + "/admin", wait_until="networkidle")
    page.click('#resourceTabs button[data-key="audits"]')
    page.wait_for_timeout(800)
    assert page.locator('#resourceTabs button[data-key="audits"]').get_attribute("class") == "active"
    assert "登录" in page.locator("#listTable").inner_text()
    assert page.locator("#createBtn").is_hidden()
    assert not errors
    context.close()
