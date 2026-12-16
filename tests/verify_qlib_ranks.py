#!/usr/bin/env python3
"""Verify qlib_ranks JSON files and end-to-end qlib_section.py execution."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PWA_ROOT = Path(__file__).resolve().parent.parent
QLIB_DIR = PWA_ROOT / "qlib_ranks"
QLIB_SCRIPT = Path("/home/antigravity/stock_ai_kit/tradingagents/qlib_section.py")
PY_BIN = "/home/antigravity/stock_ai_kit/tradingagents/.venv/bin/python"


def main():
    tw_file = QLIB_DIR / "tw_quant_ranks.json"
    us_file = QLIB_DIR / "us_quant_ranks.json"
    assert tw_file.is_file(), f"Missing {tw_file}"
    assert us_file.is_file(), f"Missing {us_file}"

    tw_data = json.loads(tw_file.read_text(encoding="utf-8"))
    us_data = json.loads(us_file.read_text(encoding="utf-8"))
    assert len(tw_data) >= 20, f"TW ranks too small: {len(tw_data)}"
    assert len(us_data) >= 20, f"US ranks too small: {len(us_data)}"

    # Pick 2330.TW / 2308.TW (fallback to first TW key if needed) and NVDA / AAPL (fallback to first US key)
    tw_ticker = "2330.TW" if "2330.TW" in tw_data else ("2308.TW" if "2308.TW" in tw_data else next(iter(tw_data)))
    us_ticker = "NVDA" if "NVDA" in us_data else ("AAPL" if "AAPL" in us_data else next(iter(us_data)))

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        qroot = tmp_path / "qlib-tw"
        (qroot / "output").mkdir(parents=True)
        shutil.copy2(tw_file, qroot / "output" / "tw_quant_ranks.json")
        shutil.copy2(us_file, qroot / "output" / "us_quant_ranks.json")

        env = os.environ.copy()
        env["PIPELINE_QLIB"] = str(qroot)

        for ticker, rating in [(tw_ticker, "買進"), (us_ticker, "持有")]:
            out_dir = tmp_path / f"out_{ticker}"
            res = subprocess.run(
                [PY_BIN, str(QLIB_SCRIPT), ticker, rating, str(out_dir)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            assert res.returncode == 0, f"qlib_section failed for {ticker}: {res.stderr}"
            summ = (out_dir / "qlib_summary.md").read_text(encoding="utf-8")
            full = (out_dir / "qlib_full.md").read_text(encoding="utf-8")
            assert "資料缺漏" not in summ, f"Missing data in summary for {ticker}: {summ}"
            assert "量化預測百分位" in summ, f"Percentile missing in summary for {ticker}: {summ}"
            assert "全市場排名" in summ, f"Market rank missing in summary for {ticker}: {summ}"
            assert "前 3 大因子" in summ, f"Top factors missing in summary for {ticker}: {summ}"
            assert "| Alpha 分數 |" in full, f"Alpha score table missing in full for {ticker}"
            print(f"[PASS] {ticker}: {summ.splitlines()[2]}")

    print(f"ALL_PASS (TW={len(tw_data)}, US={len(us_data)})")


if __name__ == "__main__":
    main()
