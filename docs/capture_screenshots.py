"""重拍演示截图：先启动 8000 端口服务，再执行本脚本。

用法：.venv\\Scripts\\python.exe docs\\capture_screenshots.py
输出：docs/screenshots/*.png（会覆盖同名旧图）
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
OUT = Path(__file__).resolve().parent / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)


def shot(page, name, wait=700):
    page.wait_for_timeout(wait)
    page.screenshot(path=str(OUT / name), full_page=True)
    print("[saved]", name)


def new_page(browser):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    # 整页截图时把侧栏从 fixed/sticky 改成普通流，否则长图里侧栏会飘到中间
    context.add_init_script(
        """
        document.addEventListener('DOMContentLoaded', () => {
          const style = document.createElement('style');
          style.textContent = '.sidebar{position:static !important;height:auto !important;min-height:100vh;}';
          document.head.appendChild(style);
        });
        """
    )
    return context, context.new_page()


def login(page, username="admin", password="123456"):
    page.goto(BASE + "/login", wait_until="networkidle")
    page.fill("#username", username)
    page.fill("#password", password)
    page.click("#loginForm button[type=submit]")
    page.wait_for_url(BASE + "/", timeout=20000)
    page.wait_for_selector("#cards .card", timeout=20000)


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)

        # 登录页
        context, page = new_page(browser)
        page.goto(BASE + "/login", wait_until="networkidle")
        shot(page, "login.png")
        context.close()

        # 管理员主流程
        context, page = new_page(browser)
        login(page)
        shot(page, "dashboard.png")

        page.select_option("#periodSelect", "last_month")
        page.wait_for_timeout(1200)
        shot(page, "dashboard_filter.png")

        page.goto(BASE + "/ask", wait_until="networkidle")
        page.fill("#question", "近6个月销售额趋势")
        page.locator("#askForm").evaluate("form => form.requestSubmit()")
        page.wait_for_selector("#result .answer", timeout=30000)
        page.wait_for_selector("#result table tbody tr", timeout=30000)
        shot(page, "ask.png", wait=1500)

        page.goto(BASE + "/history", wait_until="networkidle")
        page.wait_for_selector("#historyList table, #historyList .empty", timeout=20000)
        shot(page, "history.png")

        page.goto(BASE + "/reports", wait_until="networkidle")
        page.wait_for_selector("#reportList table", timeout=20000)
        shot(page, "reports.png")

        page.locator("#reportList button", has_text="编辑").first.click()
        page.wait_for_selector("#editorPanel", state="visible", timeout=20000)
        shot(page, "report_editor.png")

        page.goto(BASE + "/admin", wait_until="networkidle")
        page.wait_for_selector("#statCards .card", timeout=20000)
        shot(page, "admin.png")

        for key, name in (
            ("users", "admin_users.png"),
            ("metrics", "admin_metrics.png"),
            ("datasources", "admin_datasources.png"),
            ("dictionary", "admin_dictionary.png"),
            ("faqs", "admin_faqs.png"),
            ("audits", "admin_audits.png"),
        ):
            page.click(f'#resourceTabs button[data-key="{key}"]')
            page.wait_for_timeout(1000)
            shot(page, name)
        context.close()

        # 普通账号视角
        context, page = new_page(browser)
        login(page, "analyst")
        shot(page, "dashboard_analyst.png")
        context.close()

        browser.close()
        print("[done] 截图输出目录:", OUT)


if __name__ == "__main__":
    main()
