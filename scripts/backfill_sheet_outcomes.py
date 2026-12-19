#!/usr/bin/env python3
"""
Google Sheet S～X 欄（5日 / 10日 / 20日後股價與命中判定）自動回填腳本。

支援兩種執行環境：
1. 本機 / VM：透過已登入的 `gsheets` CLI 讀寫。
2. GitHub Actions：透過環境變數 `GOOGLE_SERVICE_ACCOUNT_JSON` 呼叫 Sheets API v4。

用法：
  python scripts/backfill_sheet_outcomes.py --dry-run
  python scripts/backfill_sheet_outcomes.py --apply
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import subprocess
import sys
from zoneinfo import ZoneInfo

SHEET_ID = os.environ.get("STOCK_SHEET_ID", "1LoCqhhNAFQd-Yfq6_2zQVwXr-aNfmqi_VPr-ku9wffA")
TAIPEI_TZ = ZoneInfo("Asia/Taipei")
NY_TZ = ZoneInfo("America/New_York")

# 欄位索引 (0-based, A=0 .. X=23)
COL_TICKER = 0
COL_NAME = 1
COL_DATE = 2
COL_PRICE = 3
COL_T = 14
COL_K = 15
COL_Q = 16
HORIZONS = [
    ("5日", 18, 19, "S", "T"),
    ("10日", 20, 21, "U", "V"),
    ("20日", 22, 23, "W", "X"),
]


def _is_us_ticker(ticker: str) -> bool:
    t = ticker.strip().upper()
    return bool(re.fullmatch(r"[A-Z]{1,6}", t))


def _yf_candidates(ticker: str) -> list[str]:
    t = ticker.strip().upper()
    # 補齊台股 0050 等被 Sheet 吃掉前導零的代號 (如 "50" -> "0050")
    if re.fullmatch(r"\d{2,3}", t):
        t = t.zfill(4)
    if _is_us_ticker(t):
        return [t]
    return [f"{t}.TW", f"{t}.TWO"]


def _extract_dir(text: str) -> str:
    s = (text or "").strip()
    if "偏多" in s or "買進" in s or "Buy" in s:
        return "偏多"
    if "偏空" in s or "賣出" in s or "減碼" in s or "Sell" in s:
        return "偏空"
    return "中性"


def _judge_model(direction: str, pct: float) -> str:
    if direction == "中性":
        return "中性"
    if direction == "偏多":
        return "命中" if pct > 0 else "Miss"
    if direction == "偏空":
        return "命中" if pct < 0 else "Miss"
    return "中性"


def judge_row(t_text: str, k_text: str, q_text: str, base_price: float, target_price: float) -> str:
    pct = (target_price - base_price) / base_price if base_price else 0.0
    t_res = _judge_model(_extract_dir(t_text), pct)
    k_res = _judge_model(_extract_dir(k_text), pct)
    q_res = _judge_model(_extract_dir(q_text), pct)
    return f"T模型{t_res}、K模型{k_res}、Q模型{q_res}"


def _parse_pending_date(cell: str, analysis_date: dt.date) -> dt.date | None:
    s = (cell or "").strip()
    m = re.search(r"待\s*(\d{1,2})-(\d{1,2})", s)
    if not m:
        return None
    mm, dd = int(m.group(1)), int(m.group(2))
    yr = analysis_date.year
    # 跨年處理：若分析日在 11~12 月而目標日在 1~2 月，年份 +1
    if analysis_date.month >= 11 and mm <= 2:
        yr += 1
    try:
        return dt.date(yr, mm, dd)
    except ValueError:
        return None


def _fetch_close_on_or_after(ticker: str, target_date: dt.date) -> tuple[float | None, str | None]:
    import yfinance as yf

    start = (target_date - dt.timedelta(days=2)).isoformat()
    end = (target_date + dt.timedelta(days=10)).isoformat()
    for sym in _yf_candidates(ticker):
        try:
            df = yf.Ticker(sym).history(start=start, end=end, auto_adjust=True)
            if df is None or df.empty:
                continue
            for idx, row in df.iterrows():
                d = idx.date() if hasattr(idx, "date") else dt.date.fromisoformat(str(idx)[:10])
                if d >= target_date:
                    try:
                        close_val = float(row["Close"])
                    except (TypeError, ValueError):
                        return None, None
                    if not math.isfinite(close_val) or close_val <= 0:
                        return None, None
                    return round(close_val, 2), d.isoformat()
        except Exception:
            continue
    return None, None


def _read_sheet_rows_cli() -> tuple[str, list[list[str]]]:
    # 先查第一個分頁名稱
    info_raw = subprocess.check_output(
        ["gsheets", "readonly", "list-sheets", SHEET_ID, "--json"],
        text=True,
    )
    sheets = json.loads(info_raw)
    tab_name = sheets[0]["title"] if isinstance(sheets, list) and sheets else "工作表1"
    rows_raw = subprocess.check_output(
        ["gsheets", "readonly", "read", SHEET_ID, f"{tab_name}!A1:X200", "--json"],
        text=True,
    )
    return tab_name, json.loads(rows_raw)


def _write_cell_cli(tab_name: str, cell_a1: str, value: str) -> None:
    subprocess.check_call(
        ["gsheets", "mutate", "write", SHEET_ID, f"{tab_name}!{cell_a1}", value],
        stdout=subprocess.DEVNULL,
    )


def _get_sa_service():
    sa_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if not sa_json:
        return None
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    info = json.loads(sa_json)
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


def _read_sheet_rows(sa_svc) -> tuple[str, list[list[str]]]:
    if sa_svc is None:
        return _read_sheet_rows_cli()
    meta = sa_svc.spreadsheets().get(spreadsheetId=SHEET_ID).execute()
    tab_name = meta["sheets"][0]["properties"]["title"]
    res = (
        sa_svc.spreadsheets()
        .values()
        .get(spreadsheetId=SHEET_ID, range=f"{tab_name}!A1:X200")
        .execute()
    )
    return tab_name, res.get("values", [])


def _write_updates(sa_svc, tab_name: str, updates: list[tuple[str, str]]) -> None:
    if not updates:
        return
    if sa_svc is None:
        import tempfile
        ops = [{"op": "write", "range": f"{tab_name}!{a1}", "data": [[val]]} for a1, val in updates]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
            json.dump(ops, tf, ensure_ascii=False)
            tmp_path = tf.name
        try:
            subprocess.check_call(
                ["gsheets", "mutate", "batch", SHEET_ID, "-f", tmp_path],
                stdout=subprocess.DEVNULL,
            )
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        return
    data = [{"range": f"{tab_name}!{a1}", "values": [[val]]} for a1, val in updates]
    sa_svc.spreadsheets().values().batchUpdate(
        spreadsheetId=SHEET_ID,
        body={"valueInputOption": "USER_ENTERED", "data": data},
    ).execute()


def run_backfill(apply: bool = False) -> list[dict]:
    sa_svc = _get_sa_service()
    tab_name, rows = _read_sheet_rows(sa_svc)
    now_tw = dt.datetime.now(TAIPEI_TZ).date()
    now_us = dt.datetime.now(NY_TZ).date()

    pending_updates: list[tuple[str, str]] = []
    report: list[dict] = []

    for r_idx, row in enumerate(rows[1:], start=2):
        if len(row) <= COL_PRICE:
            continue
        ticker = str(row[COL_TICKER]).strip()
        name = str(row[COL_NAME]).strip()
        date_str = str(row[COL_DATE]).strip()
        try:
            analysis_date = dt.date.fromisoformat(date_str[:10])
            base_price = float(str(row[COL_PRICE]).replace(",", "").strip())
        except Exception:
            continue

        is_us = _is_us_ticker(ticker)
        market_today = now_us if is_us else now_tw

        t_text = row[COL_T] if len(row) > COL_T else ""
        k_text = row[COL_K] if len(row) > COL_K else ""
        q_text = row[COL_Q] if len(row) > COL_Q else ""

        for label, idx_price, idx_judge, col_p, col_j in HORIZONS:
            price_cell = row[idx_price] if len(row) > idx_price else ""
            target_date = _parse_pending_date(price_cell, analysis_date)
            if not target_date:
                continue
            if market_today <= target_date:
                # 尚未收盤或未到期
                continue

            close_val, actual_d = _fetch_close_on_or_after(ticker, target_date)
            if close_val is None or not math.isfinite(close_val) or close_val <= 0:
                continue

            verdict = judge_row(t_text, k_text, q_text, base_price, close_val)
            price_str = f"{close_val:g}"
            pending_updates.append((f"{col_p}{r_idx}", price_str))
            pending_updates.append((f"{col_j}{r_idx}", verdict))
            report.append({
                "row": r_idx,
                "ticker": ticker,
                "name": name,
                "horizon": label,
                "target_date": target_date.isoformat(),
                "actual_date": actual_d,
                "base_price": base_price,
                "close": close_val,
                "verdict": verdict,
            })

    if apply and pending_updates:
        _write_updates(sa_svc, tab_name, pending_updates)

    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="實際寫回 Google Sheet")
    ap.add_argument("--dry-run", action="store_true", help="僅預覽待回填項目")
    args = ap.parse_args()

    items = run_backfill(apply=args.apply)
    mode = "APPLY" if args.apply else "DRY-RUN"
    print(f"[{mode}] 命中待回填筆數: {len(items)}")
    for it in items:
        print(
            f"  Row {it['row']} {it['ticker']} {it['name']} ({it['horizon']} | 目標 {it['target_date']} -> 實際 {it['actual_date']}): "
            f"{it['base_price']} -> {it['close']} | {it['verdict']}"
        )


if __name__ == "__main__":
    main()
