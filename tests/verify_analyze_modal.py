#!/usr/bin/env python3
"""Regression & layout verification for #analyzeModal on Pixel 10 Pro (412x915)."""
import functools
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
            page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")

            # Page-level overflow
            assert page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            ), "Page horizontal overflow on 412px"

            # Open analyze modal
            page.click("#btnOpenAnalyze")
            assert page.locator("#analyzeModal[open]").count() == 1, "analyzeModal did not open"

            # Modal body must NOT overflow horizontally and form groups must stack vertically
            layout = page.evaluate(
                """() => {
                    const body = document.querySelector('#analyzeModal .lg-modal-body');
                    const bodyRect = body.getBoundingClientRect();
                    const groups = Array.from(body.querySelectorAll('.analyze-form-group'));
                    const submit = document.getElementById('btnSubmitAnalyze');
                    const sRect = submit.getBoundingClientRect();
                    let prevTop = -1;
                    let stackedVertically = true;
                    let clipped = false;
                    for (const g of groups) {
                        const r = g.getBoundingClientRect();
                        if (r.top <= prevTop) stackedVertically = false;
                        prevTop = r.top;
                        if (r.left < bodyRect.left - 1 || r.right > bodyRect.right + 1) clipped = true;
                    }
                    if (sRect.left < bodyRect.left - 1 || sRect.right > bodyRect.right + 1) clipped = true;
                    return {
                        scrollW: body.scrollWidth,
                        clientW: body.clientWidth,
                        stackedVertically,
                        clipped,
                        submitHeight: sRect.height,
                    };
                }"""
            )
            assert layout["scrollW"] <= layout["clientW"], (
                f"Modal body horizontal overflow: scrollWidth={layout['scrollW']} > clientWidth={layout['clientW']}"
            )
            assert layout["stackedVertically"], "Form groups are NOT stacked vertically!"
            assert not layout["clipped"], "Form elements are clipped horizontally outside modal body!"
            assert layout["submitHeight"] >= 44, f"Submit button too small: {layout['submitHeight']}"

            # Interactive gate & background persistence checks
            page.fill("#analyzeStockInput", "2330")
            assert page.is_disabled("#btnSubmitAnalyze"), "Submit must stay disabled before Gemini probe"

            page.select_option("#analysisProviderSelect", "openrouter")
            assert page.input_value("#analysisModelInput") == "openrouter:free"
            assert not page.is_disabled("#btnSubmitAnalyze"), "Submit should enable when both OpenRouter :free"

            page.click("#btnSubmitAnalyze")
            assert page.locator("#bgTaskBanner:not(.hidden)").count() == 1, "bgTaskBanner not shown"
            page.reload(wait_until="networkidle")
            assert page.locator("#bgTaskBanner:not(.hidden)").count() == 1, "bgTaskBanner lost on reload"
            assert "2330" in page.inner_text("#bgTaskBannerText"), "2330 missing in bgTaskBanner"

            b.close()
    finally:
        srv.shutdown()

    assert not errs, f"Console/page errors: {errs}"
    print("PASS verify_analyze_modal")


if __name__ == "__main__":
    main()
