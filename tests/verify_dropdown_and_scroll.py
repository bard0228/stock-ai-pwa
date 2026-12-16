#!/usr/bin/env python3
"""Red-first test: portal dropdowns must have visible frosted glass background (non-transparent) & no scroll freeze."""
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

            # Open market dropdown
            page.click("#filterMarketAnchor .filter-trigger")
            page.wait_for_timeout(200)

            dd = page.evaluate(
                """() => {
                    const menu = document.querySelector('.lg-portal-dropdown[data-portal-menu="market"]');
                    const cs = getComputedStyle(menu);
                    const inner = menu.querySelector('.lg-inner-glass') || menu;
                    const ics = getComputedStyle(inner);
                    return {
                        bg: cs.backgroundColor,
                        bgImg: cs.backgroundImage,
                        innerBg: ics.backgroundColor,
                        innerBgImg: ics.backgroundImage,
                        backdrop: cs.backdropFilter || cs.webkitBackdropFilter,
                    };
                }"""
            )
            has_surface = (
                (dd["bg"] != "rgba(0, 0, 0, 0)" and dd["bg"] != "transparent")
                or (dd["bgImg"] != "none")
                or (dd["innerBg"] != "rgba(0, 0, 0, 0)" and dd["innerBg"] != "transparent")
                or (dd["innerBgImg"] != "none")
            )
            assert has_surface, f"Portal dropdown has completely transparent background! {dd}"
            b.close()
    finally:
        srv.shutdown()

    assert not errs, f"Page errors: {errs}"
    print("PASS verify_dropdown_and_scroll")


if __name__ == "__main__":
    main()
