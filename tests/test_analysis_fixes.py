#!/usr/bin/env python3
"""
回歸測試：驗證 3 檔股票分析失敗的修復：
1. Kronos 資料前處理過濾 NaN / inf / <=0，避免 Input DataFrame contains NaN 崩潰。
2. net_guard 區分 429 RESOURCE_EXHAUSTED（含月支出上限早退）與地區封鎖，不再誤報 GEMINI_LOCATION_IP_BLOCK。
3. analyze_stock.yml 支援在無併發執行時自動回收卡死於 analyzing 的孤兒任務。
"""
import datetime as dt
import pathlib
import sys
import unittest

import numpy as np
import pandas as pd

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
KIT_ROOT = pathlib.Path("/tmp/kit_inspect/stock_ai_kit")


class TestKronosNaNCleaning(unittest.TestCase):
    def test_kronos_section_cleans_nan_before_predict(self):
        src = (KIT_ROOT / "kronos" / "kronos_section.py").read_text(encoding="utf-8")
        self.assertIn("dropna", src, "kronos_section.py 必須清理 OHLCV 中的 NaN")
        self.assertIn("to_numeric", src, "kronos_section.py 應先將 OHLCV 轉為數值並 coerce 無效值")


class TestNetGuardErrorClassification(unittest.TestCase):
    def setUp(self):
        ta_dir = str(KIT_ROOT / "tradingagents")
        if ta_dir not in sys.path:
            sys.path.insert(0, ta_dir)
        # 強制重新載入以反映最新修改
        for mod in list(sys.modules):
            if mod.startswith("tradingagents.llm_clients.net_guard"):
                del sys.modules[mod]
        import tradingagents.llm_clients.net_guard as ng
        self.ng = ng

    def test_429_monthly_spending_limit_not_labeled_location_block(self):
        class FakeRateLimitError(RuntimeError):
            status_code = 429

        calls = {"n": 0}

        def boom():
            calls["n"] += 1
            raise FakeRateLimitError(
                "429 RESOURCE_EXHAUSTED: Your project is temporarily rate-limited to prevent exceeding its monthly spending limit"
            )

        class DummyLLM:
            def validate_environment(self):
                pass

        orig_sleep = self.ng._sleep
        self.ng._sleep = lambda _s: None
        try:
            with self.assertRaises(self.ng.GeminiLocationBlocked) as ctx:
                self.ng.guarded_call(DummyLLM(), boom, "Gemini")
        finally:
            self.ng._sleep = orig_sleep

        msg = str(ctx.exception)
        self.assertIn("GEMINI_RATE_LIMIT_429", msg, f"429 不應被誤標為 IP 封鎖，實際訊息: {msg}")
        self.assertNotIn("GEMINI_LOCATION_IP_BLOCK", msg)
        self.assertEqual(calls["n"], 1, "月度支出上限觸發時應立即早退，不應浪費 5 次重試")

    def test_location_block_keeps_location_error_code(self):
        class FakeLocError(RuntimeError):
            status_code = 400

        def boom():
            raise FakeLocError("User location is not supported for the API use.")

        class DummyLLM:
            def validate_environment(self):
                pass

        orig_sleep = self.ng._sleep
        self.ng._sleep = lambda _s: None
        try:
            with self.assertRaises(self.ng.GeminiLocationBlocked) as ctx:
                self.ng.guarded_call(DummyLLM(), boom, "Gemini")
        finally:
            self.ng._sleep = orig_sleep

        self.assertIn("GEMINI_LOCATION_IP_BLOCK", str(ctx.exception))


class TestAnalyzeWorkflowOrphanRecovery(unittest.TestCase):
    def test_workflow_recovers_orphan_analyzing_tasks(self):
        yml = (REPO_ROOT / ".github" / "workflows" / "analyze_stock.yml").read_text(encoding="utf-8")
        self.assertIn("recover_orphans", yml, "analyze_stock.yml 應具備回收卡死 analyzing 任務的機制")


if __name__ == "__main__":
    unittest.main()
