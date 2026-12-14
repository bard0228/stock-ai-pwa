#!/usr/bin/env python3
"""Liquid Glass UI 2.0 strict audit: Snell optical filter, droplet press, segmented controls, single-layer modal, 412px."""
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
            page.wait_for_timeout(450)

            # 1. Snell's Law optical refraction active on top-level .lg-optical[data-og]
            og_count = page.evaluate(
                """() => {
                    const els = Array.from(document.querySelectorAll('.lg-optical[data-og]'));
                    return els.filter(el => {
                        const bf = el.style.backdropFilter || el.style.webkitBackdropFilter || '';
                        return /url\(["']?#lg-og-/.test(bf);
                    }).length;
                }"""
            )
            assert og_count >= 2, f"Expected >=2 active Snell optical glass elements, got {og_count}"

            # 2. Droplet press attached on key buttons + >= 48px touch target
            btn_audit = page.evaluate(
                """() => {
                    const btn = document.getElementById('btnOpenAnalyze');
                    if (!btn) return { ok: false, reason: 'missing btnOpenAnalyze' };
                    const r = btn.getBoundingClientRect();
                    return {
                        ok: btn.hasAttribute('data-lg-press') && r.height >= 48,
                        hasPress: btn.hasAttribute('data-lg-press'),
                        height: r.height,
                    };
                }"""
            )
            assert btn_audit["ok"], f"btnOpenAnalyze failed Liquid Glass 2.0 touch/press audit: {btn_audit}"

            # 3. Open #analyzeModal -> single-layer glass (no .lg-ice-frame), .lg-pop-enter, no visible native <select>, has .lg-seg-wrap
            page.click("#btnOpenAnalyze")
            page.wait_for_timeout(250)
            modal_audit = page.evaluate(
                """() => {
                    const m = document.getElementById('analyzeModal');
                    const hasIceFrame = m.querySelectorAll('.lg-ice-frame').length > 0;
                    const visibleSelects = Array.from(m.querySelectorAll('select')).filter(s => {
                        const cs = getComputedStyle(s);
                        return cs.display !== 'none' && cs.visibility !== 'hidden' && s.getBoundingClientRect().height > 2;
                    }).length;
                    const segWraps = m.querySelectorAll('.lg-seg-wrap').length;
                    const submitBg = getComputedStyle(document.getElementById('btnSubmitAnalyze')).backgroundColor;
                    const hasPop = m.querySelector('.lg-pop-enter') !== null || m.classList.contains('lg-pop-enter');
                    return { hasIceFrame, visibleSelects, segWraps, submitBg, hasPop };
                }"""
            )
            assert not modal_audit["hasIceFrame"], "analyzeModal still uses nested .lg-ice-frame (violates single-layer rule)"
            assert modal_audit["visibleSelects"] == 0, f"analyzeModal still shows {modal_audit['visibleSelects']} native <select> elements"
            assert modal_audit["segWraps"] >= 3, f"Expected >=3 Liquid Segmented controls in analyzeModal, got {modal_audit['segWraps']}"
            assert modal_audit["submitBg"] != "rgb(30, 41, 59)", "btnSubmitAnalyze still uses flat solid black #1e293b"
            assert modal_audit["hasPop"], "analyzeModal missing .lg-pop-enter bounce animation"

            # 4. 412px zero horizontal overflow
            assert page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            ), "Horizontal overflow on 412px"

            b.close()
    finally:
        srv.shutdown()

    assert not errs, f"Console/page errors: {errs}"
    print("PASS verify_liquid_glass_v2")


if __name__ == "__main__":
    main()
