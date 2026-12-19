#!/usr/bin/env python3
"""Red-first test for +股票分析 label, 儲存設定 persistence, and detailed background progress banner."""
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
            page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")

            # 1. Button label must be "+ 股票分析"
            btn_txt = page.inner_text("#btnOpenAnalyze").strip()
            assert btn_txt == "+ 股票分析", f"Expected '+ 股票分析', got '{btn_txt}'"

            # 2. Save prefs button & persistence across reload
            page.click("#btnOpenAnalyze")
            page.select_option("#analysisProviderSelect", "openrouter")
            page.select_option("#translateProviderSelect", "gemini")
            page.fill("#translateModelInput", "gemini-2.5-flash")
            page.fill("#translateThinkingInput", "high")
            page.press("#translateThinkingInput", "Enter")
            assert page.locator("#profileSelect").count() == 0, "#profileSelect UI should be removed"
            assert page.locator("#btnSaveAnalyzePrefs").count() == 1, "Missing #btnSaveAnalyzePrefs button"
            page.click("#btnSaveAnalyzePrefs")

            page.reload(wait_until="networkidle")
            page.click("#btnOpenAnalyze")
            assert page.input_value("#analysisProviderSelect") == "openrouter", "analysisProvider not restored"
            assert page.input_value("#translateProviderSelect") == "gemini", "translateProvider not restored"
            assert page.input_value("#translateModelInput") == "gemini-2.5-flash", "translateModel not restored"
            assert page.input_value("#translateThinkingInput") == "high", "translateThinkingLevel not restored"

            # 3. Detailed progress banner (elapsed timer & delivery warning when no GAS URL)
            page.select_option("#translateProviderSelect", "openrouter")
            page.fill("#analyzeStockInput", "0050")
            page.click("#btnSubmitAnalyze")
            assert page.locator("#bgTaskBanner:not(.hidden)").count() == 1
            detail_txt = page.inner_text("#bgTaskBanner")
            assert "0050" in detail_txt and ("尚未設定 GAS" in detail_txt or "僅本機" in detail_txt), (
                f"Expected clear local-only/no-GAS warning in banner, got: {detail_txt}"
            )
            assert page.locator("#bgTaskList .bg-task-item").count() >= 1, "Missing #bgTaskList item progress"

            b.close()
    finally:
        srv.shutdown()

    assert not errs, f"Page errors: {errs}"
    print("PASS verify_analyze_prefs_and_progress")


if __name__ == "__main__":
    main()
