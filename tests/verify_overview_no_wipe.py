#!/usr/bin/env python3
"""Red-first test: GAS stale overview must NOT overwrite fresher ./overview.json records."""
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

            # Mock GAS returning OLD overview (without 2330 2026-12-15)
            page.route(
                "https://script.google.com/macros/**",
                lambda route: route.fulfill(
                    status=200,
                    content_type="application/json",
                    headers={"Access-Control-Allow-Origin": "*"},
                    body='{"ok":true,"overview":{"records":[{"id":"old1","code":"0050","name":"元大台灣50","market":"TW","trade_date":"2026-12-02","status":"done","rating":"持有"}]},"queue":[]}',
                ),
            )

            page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")
            page.evaluate("() => localStorage.setItem('stock_ai_gas_url', 'https://script.google.com/macros/s/dummy/exec')")
            page.reload(wait_until="networkidle")
            page.wait_for_timeout(500)

            cards_txt = page.inner_text("#overviewCardsContainer")
            assert "2330" in cards_txt and "台積電" in cards_txt, (
                f"Latest 2330 card was overwritten/wiped by stale GAS overview! Got: {cards_txt[:200]}"
            )
            b.close()
    finally:
        srv.shutdown()

    assert not errs, f"Page errors: {errs}"
    print("PASS verify_overview_no_wipe")


if __name__ == "__main__":
    main()
