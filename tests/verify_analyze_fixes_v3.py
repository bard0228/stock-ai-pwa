#!/usr/bin/env python3
"""Red-first test for: 1) individual stop button, 2) in-modal save notice, 3) persisted Gemini probe state."""
import http.server
import socketserver
import threading
from playwright.sync_api import sync_playwright


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory="/home/antigravity/bard0228/stock-ai-pwa", **kw)

    def log_message(self, *a):
        pass


def main():
    srv = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    errs = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(
                executable_path="/usr/bin/google-chrome",
                headless=True,
                args=["--no-sandbox"],
            )
            page = b.new_page(viewport={"width": 412, "height": 915})
            page.on("pageerror", lambda e: errs.append(str(e)))

            # Mock Gemini probe endpoint -> 200 OK
            page.route(
                "https://generativelanguage.googleapis.com/**",
                lambda route: route.fulfill(status=200, content_type="application/json", body='{"candidates":[]}'),
            )

            page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")

            # 1. Test Gemini probe persistence across save + reload
            page.click("#btnOpenAnalyze")
            page.select_option("#analysisProviderSelect", "gemini")
            page.fill("#analysisModelInput", "gemini-3.8-flash")
            page.fill("#geminiKeyProbeInput", "AIzaDummyTestKey123456")
            page.click("#btnTestAnalysisConn")
            page.wait_for_timeout(150)
            assert "連線成功" in page.inner_text("#analysisConnStatus"), "Probe did not succeed"

            # 2. Save prefs -> must show visible notice INSIDE open #analyzeModal
            page.click("#btnSaveAnalyzePrefs")
            notice = page.locator("#analyzePrefsNotice")
            assert notice.count() == 1 and notice.is_visible(), "In-modal save notice not visible inside dialog"
            assert "已儲存" in notice.inner_text(), f"Unexpected notice text: {notice.inner_text()}"

            # Reload & reopen -> Gemini must stay verified (not reset to 尚未測試連線)
            page.reload(wait_until="networkidle")
            page.click("#btnOpenAnalyze")
            st_txt = page.inner_text("#analysisConnStatus")
            assert "連線成功" in st_txt or "已驗證" in st_txt, f"Expected persisted verified status, got: {st_txt}"
            page.fill("#analyzeStockInput", "0050, 2330")
            assert not page.is_disabled("#btnSubmitAnalyze"), "Submit should be enabled with persisted Gemini probe"

            # 3. Submit 2 stocks -> individual Stop button per task
            page.click("#btnSubmitAnalyze")
            items = page.locator("#bgTaskList .bg-task-item")
            assert items.count() == 2, f"Expected 2 items, got {items.count()}"
            stop_btns = page.locator("#bgTaskList .btn-stop-task")
            assert stop_btns.count() == 2, f"Expected 2 stop buttons, got {stop_btns.count()}"

            # Stop only first task (0050) -> 2330 stays
            stop_btns.first.click()
            assert page.locator("#bgTaskList .bg-task-item").count() == 1, "Expected 1 remaining item after stopping 0050"
            assert "2330" in page.inner_text("#bgTaskList"), "2330 should remain after stopping 0050"

            b.close()
    finally:
        srv.shutdown()

    assert not errs, f"Page errors: {errs}"
    print("PASS verify_analyze_fixes_v3")


if __name__ == "__main__":
    main()
