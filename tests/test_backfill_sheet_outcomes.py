#!/usr/bin/env python3
"""
單元測試：驗證 backfill_sheet_outcomes.py 正確攔截 yfinance 回傳的 NaN / 無效收盤價，
避免將字串 "nan" 寫入 Google Sheet 並導致 T/K/Q 命中判定全數誤判為 Miss。
"""
import datetime as dt
import math
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import backfill_sheet_outcomes as bso


class _FakeTicker:
    def __init__(self, df: pd.DataFrame):
        self._df = df

    def history(self, start=None, end=None, auto_adjust=True):
        return self._df


class TestBackfillNaNGuard(unittest.TestCase):
    def test_fetch_close_rejects_nan_row_without_skipping_to_next_day(self):
        """目標日 Close 為 NaN 時必須回傳 (None, None)，不得回傳 nan 也不得錯拿隔日價格。"""
        idx = pd.to_datetime(["2026-12-15", "2026-12-16"])
        df = pd.DataFrame({"Close": [float("nan"), 159.15]}, index=idx)

        with patch("yfinance.Ticker", return_value=_FakeTicker(df)):
            val, actual_d = bso._fetch_close_on_or_after("MRVL", dt.date(2026, 12, 15))

        self.assertIsNone(val, f"預期回傳 None，實際回傳 {val!r}")
        self.assertIsNone(actual_d)

    def test_fetch_close_rejects_non_positive_price(self):
        """收盤價 <= 0 應視為無效資料回傳 (None, None)。"""
        idx = pd.to_datetime(["2026-12-16"])
        df = pd.DataFrame({"Close": [0.0]}, index=idx)

        with patch("yfinance.Ticker", return_value=_FakeTicker(df)):
            val, actual_d = bso._fetch_close_on_or_after("50", dt.date(2026, 12, 16))

        self.assertIsNone(val)
        self.assertIsNone(actual_d)

    def test_fetch_close_accepts_valid_price_on_or_after(self):
        """正常收盤價應正確四捨五入至小數第 2 位並回傳日期。"""
        idx = pd.to_datetime(["2026-12-14", "2026-12-15"])
        df = pd.DataFrame({"Close": [147.5099, 149.160004]}, index=idx)

        with patch("yfinance.Ticker", return_value=_FakeTicker(df)):
            val, actual_d = bso._fetch_close_on_or_after("MRVL", dt.date(2026, 12, 15))

        self.assertEqual(val, 149.16)
        self.assertEqual(actual_d, "2026-12-15")

    def test_run_backfill_skips_nan_and_preserves_pending_cell(self):
        """run_backfill 遇到 _fetch_close_on_or_after 回傳 nan 時不得產生寫入更新。"""
        fake_rows = [
            ["股票代號", "股票名稱", "分析日期", "分析日股價"] + [""] * 20,
            [
                "MRVL", "邁威爾", "2026-11-17", "148.74",
                "", "", "", "", "", "", "", "", "", "",
                "偏空", "偏多", "偏空", "",
                "131.57", "T模型命中、K模型Miss、Q模型命中",
                "153.67", "T模型Miss、K模型命中、Q模型Miss",
                "— (待 12-15)", "—",
            ],
        ]
        with patch.object(bso, "_get_sa_service", return_value=None), \
             patch.object(bso, "_read_sheet_rows", return_value=("工作表1", fake_rows)), \
             patch.object(bso, "_fetch_close_on_or_after", return_value=(float("nan"), "2026-12-15")), \
             patch.object(bso, "_write_updates") as mock_write:
            report = bso.run_backfill(apply=True)

        self.assertEqual(report, [])
        mock_write.assert_not_called()

    def test_judge_row_handles_valid_prices(self):
        verdict = bso.judge_row("偏空", "偏多", "偏空", 148.74, 149.16)
        self.assertEqual(verdict, "T模型Miss、K模型命中、Q模型Miss")


if __name__ == "__main__":
    unittest.main()
