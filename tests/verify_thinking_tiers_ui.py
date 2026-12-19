#!/usr/bin/env python3
"""E2E UI verification for independent analysis/translate thinkingLevel controls on 412x915."""
import http.server
import json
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
    captured_bodies = []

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

            def handle_gemini(route):
                try:
                    captured_bodies.append(json.loads(route.request.post_data or "{}"))
                except Exception:
                    captured_bodies.append({})
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body='{"candidates":[{"content":{"parts":[{"text":"ok"}]}}]}',
                )

            page.route("https://generativelanguage.googleapis.com/**", handle_gemini)

            page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")
            page.click("#btnOpenAnalyze")

            # 1. helium + minimal -> minimal
            page.fill("#analysisModelInput", "gemini-helium")
            page.fill("#analysisThinkingInput", "minimal")
            page.press("#analysisThinkingInput", "Enter")
            assert page.input_value("#analysisThinkingInput") == "minimal"
            assert page.locator("#analysisThinkingHintRow.hidden").count() == 1

            # 2. Switch to "  GEMINI-3.8-FLASH  " (blur) -> clamps minimal -> low, keeps desiredTier minimal
            page.fill("#analysisModelInput", "  GEMINI-3.8-FLASH  ")
            page.eval_on_selector("#analysisModelInput", "el => el.blur()")
            assert page.input_value("#analysisThinkingInput") == "low"
            hint = page.inner_text("#analysisThinkingHint")
            assert "gemini-3.8-flash 不支援 minimal，已自動調整為 low" in hint, f"Unexpected hint: {hint}"
            st = page.evaluate("window.__thinkingTiers.getState()")
            assert st["desired"]["analysis"] == "minimal"

            # 3. Probe sends thinkingConfig.thinkingLevel = "low" and NOT thinking_budget
            page.fill("#geminiKeyProbeInput", "AIzaTestKey123456")
            page.click("#btnTestAnalysisConn")
            page.wait_for_timeout(300)
            assert len(captured_bodies) == 1
            gen_cfg = captured_bodies[0].get("generationConfig", {})
            assert gen_cfg.get("thinkingConfig", {}).get("thinkingLevel") == "low", gen_cfg
            assert "thinking_budget" not in json.dumps(captured_bodies[0])

            # 4. Switch back to gemini-helium -> restores minimal automatically!
            page.fill("#analysisModelInput", "gemini-helium")
            page.press("#analysisModelInput", "Enter")
            assert page.input_value("#analysisThinkingInput") == "minimal"

            # 5. Translate model is independent: gemini-3.8-flash + xhigh -> high
            page.select_option("#translateProviderSelect", "gemini")
            page.fill("#translateModelInput", "gemini-3.8-flash")
            page.fill("#translateThinkingInput", "xhigh")
            page.press("#translateThinkingInput", "Enter")
            assert page.input_value("#translateThinkingInput") == "high"
            assert page.input_value("#analysisThinkingInput") == "minimal"
            t_hint = page.inner_text("#translateThinkingHint")
            assert "gemini-3.8-flash 不支援 xhigh，已自動調整為 high" in t_hint, f"Unexpected t_hint: {t_hint}"

            # 6. Unknown model fallback warning
            page.fill("#analysisModelInput", "gemini-99-custom")
            page.press("#analysisModelInput", "Enter")
            assert page.input_value("#analysisThinkingInput") == "minimal"
            assert "未收錄此模型檔位表，將以伺服器驗證為準" in page.inner_text("#analysisThinkingHint")

            # 7. Check no horizontal overflow on 412x915
            overflow = page.evaluate(
                "document.querySelector('#analyzeModal .lg-modal-body').scrollWidth > document.querySelector('#analyzeModal .lg-modal-body').clientWidth"
            )
            assert not overflow, "Modal body overflowed horizontally on 412px!"

            b.close()
    finally:
        srv.shutdown()

    assert not errs, f"Console/page errors: {errs}"
    print("PASS verify_thinking_tiers_ui")


if __name__ == "__main__":
    main()
