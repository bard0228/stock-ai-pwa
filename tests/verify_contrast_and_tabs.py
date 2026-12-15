#!/usr/bin/env python3
"""Red-first test: dark OS prefers-color-scheme contrast safety + Liquid Segmented tabs & directional slide."""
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
            # Emulate Android Dark Mode (exact user phone condition)
            ctx = b.new_context(viewport={"width": 412, "height": 915}, color_scheme="dark")
            page = ctx.new_page()
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")
            page.wait_for_timeout(300)

            # 1. Contrast check under OS dark mode: text must remain dark ink (#1e293b = rgb(30, 41, 59)), NEVER white
            colors = page.evaluate(
                """() => {
                    const pick = (sel) => {
                        const el = document.querySelector(sel);
                        return el ? getComputedStyle(el).color : null;
                    };
                    return {
                        htmlTheme: document.documentElement.getAttribute('data-theme'),
                        title: pick('.brand-title'),
                        btnAnalyze: pick('#btnOpenAnalyze'),
                        kpiCount: pick('#kpiTotalCount'),
                        tabResults: pick('#tabBtnResults'),
                    };
                }"""
            )
            assert colors["htmlTheme"] == "light", f"Expected data-theme='light', got {colors['htmlTheme']}"
            for k in ("title", "btnAnalyze", "kpiCount", "tabResults"):
                assert colors[k] == "rgb(30, 41, 59)", f"Low-contrast text on {k}: {colors[k]}"

            # 2. Main tab & leaderboard market switch must be Liquid Segmented (.lg-seg-wrap + .lg-seg-lens)
            seg_info = page.evaluate(
                """() => ({
                    mainSeg: document.querySelectorAll('#segMainTab.lg-seg-wrap .lg-seg-lens').length,
                    lbSeg: document.querySelectorAll('#segLbMarket.lg-seg-wrap .lg-seg-lens').length,
                })"""
            )
            assert seg_info["mainSeg"] == 1, f"Main tab not upgraded to Liquid Segmented: {seg_info}"
            assert seg_info["lbSeg"] == 1, f"Leaderboard market switch not upgraded to Liquid Segmented: {seg_info}"

            # 3. Clicking leaderboard tab must trigger directional slide class on #leaderboardContainer
            page.click("#tabBtnLeaderboard")
            page.wait_for_timeout(100)
            has_slide = page.evaluate(
                """() => {
                    const el = document.getElementById('leaderboardContainer');
                    return el && (el.classList.contains('is-enter-right') || el.classList.contains('is-enter-left'));
                }"""
            )
            assert has_slide, "Switching to leaderboard did not trigger directional slide animation"

            ctx.close()
            b.close()
    finally:
        srv.shutdown()

    assert not errs, f"Page errors: {errs}"
    print("PASS verify_contrast_and_tabs")


if __name__ == "__main__":
    main()
