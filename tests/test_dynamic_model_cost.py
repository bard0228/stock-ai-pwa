#!/usr/bin/env python3
"""
回歸測試：驗證 cost_report.py 依據 usage.json / --model 的實際模型計算費用與顯示模型單價，
不再鎖死使用 gemini-3.8-flash 估算。
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

KIT_ROOT = pathlib.Path("/tmp/kit_inspect/stock_ai_kit")
COST_PY = KIT_ROOT / "tradingagents" / "cost_report.py"


class TestDynamicModelCost(unittest.TestCase):
    def _run_cost(self, usage_dict, trade_date="2026-12-22", extra_args=None):
        with tempfile.TemporaryDirectory() as td:
            u_path = pathlib.Path(td) / "usage.json"
            u_path.write_text(json.dumps(usage_dict), encoding="utf-8")
            env = os.environ.copy()
            env["COST_LEDGER_PATH"] = str(pathlib.Path(td) / "ledger.csv")
            cmd = [sys.executable, str(COST_PY), str(u_path), trade_date, "--ticker", "0050", "--no-ledger"]
            if extra_args:
                cmd.extend(extra_args)
            return subprocess.run(cmd, capture_output=True, text=True, env=env)

    def test_helium_uses_helium_rate_from_usage_json(self):
        """未傳 --model 時，應自動讀取 usage.json 的 gemini-helium 並以 US$1.50 / US$7.50 估算。"""
        res = self._run_cost({
            "ticker": "0050",
            "trade_date": "2026-12-22",
            "model": "gemini-helium",
            "calls": 10,
            "input_tokens": 1_000_000,
            "output_tokens": 100_000,
        })
        self.assertEqual(res.returncode, 0, res.stderr)
        out = res.stdout
        self.assertIn("gemini-helium", out)
        self.assertNotIn("gemini-3.8-flash", out)
        # 1M * 1.50 + 0.1M * 7.50 = US$2.2500
        self.assertIn("US$2.2500", out)
        self.assertIn("輸入 US$1.50、輸出 US$7.50", out)

    def test_unknown_future_model_never_pretends_to_be_3_8_flash(self):
        """遇到價目表未收錄的新模型時，不得報錯崩潰也不得假冒成 gemini-3.8-flash。"""
        res = self._run_cost({
            "ticker": "2330",
            "trade_date": "2026-12-22",
            "model": "gemini-9-future",
            "calls": 5,
            "input_tokens": 50_000,
            "output_tokens": 10_000,
        })
        self.assertEqual(res.returncode, 0, res.stderr)
        out = res.stdout
        self.assertIn("gemini-9-future", out)
        self.assertNotIn("gemini-3.8-flash", out)

    def test_3_8_flash_doubles_on_2027_01_01(self):
        """gemini-3.8-flash 在 2026-12-31 前為 $0.75/$3.75，2027-01-01 起自動切換為 $1.50/$7.50。"""
        res_2026 = self._run_cost({
            "ticker": "2330", "model": "gemini-3.8-flash",
            "calls": 1, "input_tokens": 1_000_000, "output_tokens": 0,
        }, trade_date="2026-12-22")
        self.assertEqual(res_2026.returncode, 0, res_2026.stderr)
        self.assertIn("US$0.7500", res_2026.stdout)

        res_2027 = self._run_cost({
            "ticker": "2330", "model": "gemini-3.8-flash",
            "calls": 1, "input_tokens": 1_000_000, "output_tokens": 0,
        }, trade_date="2027-01-05")
        self.assertEqual(res_2027.returncode, 0, res_2027.stderr)
        self.assertIn("US$1.5000", res_2027.stdout)


if __name__ == "__main__":
    unittest.main()
