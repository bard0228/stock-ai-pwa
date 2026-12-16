#!/usr/bin/env python3
"""Red-first test: newly published 0050_2026-12-16 card must populate full fields & Kronos preview."""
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
            page.wait_for_timeout(300)

            first_card = page.locator("#overviewCardsContainer article.stock-card").first
            txt = first_card.inner_text()
            assert "0050" in txt, f"Expected first card to be 0050, got: {txt[:120]}"
            assert "86.5" in txt, f"Missing close price 86.5 on 0050 card: {txt[:200]}"
            assert "+16.0%" in txt or "+16%" in txt, f"Missing Kronos 20d +16.0% on 0050 card: {txt[:240]}"
            assert first_card.locator(".kronos-preview-trigger img").count() == 1, (
                "Missing Kronos chart preview image (kronos_png_url) on 0050 card"
            )
            b.close()
    finally:
        srv.shutdown()

    assert not errs, f"Page errors: {errs}"
    print("PASS verify_card_fields")


if __name__ == "__main__":
    main()
