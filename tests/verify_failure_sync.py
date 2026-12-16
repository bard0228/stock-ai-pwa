#!/usr/bin/env python3
"""Red-first test: PWA must sync failed/complete status from GAS queue even when ./overview.json exists."""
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

            # Mock GAS endpoint returning failed status for job fail123
            page.route(
                "https://script.google.com/macros/**",
                lambda route: route.fulfill(
                    status=200,
                    content_type="application/json",
                    body='{"ok":true,"overview":{"records":[]},"queue":[{"id":"fail123","code":"2330","status":"failed","error":"pipeline exit 2"}]}',
                ),
            )

            page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")
            page.evaluate(
                """() => {
                    localStorage.setItem('stock_ai_gas_url', 'https://script.google.com/macros/s/dummy/exec');
                    localStorage.setItem('stock_ai_active_jobs', JSON.stringify([
                        { id: 'fail123', code: '2330', status: 'analyzing', delivered: 'dispatched', created_at: new Date().toISOString() }
                    ]));
                }"""
            )
            page.reload(wait_until="networkidle")
            page.wait_for_timeout(450)

            banner_txt = page.inner_text("#bgTaskBanner")
            assert "分析失敗" in banner_txt or "失敗" in banner_txt, (
                f"Expected failure status synced from GAS queue, got: {banner_txt}"
            )
            assert "背景分析中" not in banner_txt, (
                f"Banner still says 背景分析中 even though GAS reported failed: {banner_txt}"
            )
            b.close()
    finally:
        srv.shutdown()

    assert not errs, f"Page errors: {errs}"
    print("PASS verify_failure_sync")


if __name__ == "__main__":
    main()
