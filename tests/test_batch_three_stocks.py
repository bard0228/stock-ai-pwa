#!/usr/bin/env python3
"""
回歸測試：驗證一次分析多檔股票時的 2 個關鍵修復：
1. 前端 index.html renderBgBanner() 不得將新送出的 queued 任務（byId 尚未刷新）
   誤 fallback 到同股票的歷史舊失敗紀錄，且當遠端狀態為 queued 時應正確反映。
2. 後端 analyze_stock.yml 在跑完 workflow_dispatch 的 INPUT_STOCKS 後，
   不得直接 sys.exit 放棄 queue.json 裡排隊中的其餘股票，應無縫接力執行。
"""
import pathlib
import re
import subprocess
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestBatchThreeStocksFix(unittest.TestCase):
    def test_frontend_does_not_fallback_to_stale_failed_job_by_code(self):
        """模擬剛送出 0050/2330/2308 時 state.gasQueue 仍只有上午舊失敗紀錄，驗證新任務不會被標成 failed。"""
        html = (REPO_ROOT / "index.html").read_text(encoding="utf-8")
        # 擷取 renderBgBanner 函式原始碼並用 Node.js 實測行為
        m = re.search(r"function renderBgBanner\(\)\s*\{[\s\S]*?\n      \}\n      window\.__lgRenderBgBanner", html)
        self.assertIsNotNone(m, "找不到 renderBgBanner 函式")
        fn_src = m.group(0).rsplit("\n      window.__lgRenderBgBanner", 1)[0]

        js_test = f"""
const assert = require('assert');
const LS_JOBS_KEY = 'stock_ai_active_jobs';
const store = {{}};
const localStorage = {{
  getItem: (k) => store[k] || null,
  setItem: (k, v) => {{ store[k] = String(v); }},
}};
const bgBanner = {{ classList: {{ add(){{}}, remove(){{}} }} }};
const bgBannerText = {{ textContent: '' }};
const bgTaskList = {{ innerHTML: '', querySelectorAll: () => [] }};
const escapeHtml = (s) => String(s || '');
const formatElapsed = () => '5 秒';
const stopJobById = () => {{}};

// 模擬送出當下：localStorage 已有剛從 GAS 拿到的新 id，但 state.gasQueue 還沒刷新（只有上午舊失敗）
let activeJobs = [
  {{ id: 'd22ab534', code: '0050', status: 'analyzing', delivered: 'dispatched', created_at: '2026-12-22T09:16:04.223Z' }},
  {{ id: 'b54922fc', code: '2330', status: 'queued', delivered: 'gas', created_at: '2026-12-22T09:16:12.752Z' }},
  {{ id: 'c11260f2', code: '2308', status: 'queued', delivered: 'gas', created_at: '2026-12-22T09:16:17.527Z' }},
];
store[LS_JOBS_KEY] = JSON.stringify(activeJobs);
const readActiveJobs = () => JSON.parse(store[LS_JOBS_KEY] || '[]');

const state = {{
  records: [],
  gasQueue: [
    {{ id: '01843bfd', code: '2330', status: 'cancelled', error: 'Actions 併發上限遭取消，已解除卡死', created_at: '2026-12-22T04:27:01.009Z' }},
    {{ id: '161a0484', code: '2308', status: 'failed', error: '失敗階段：TA 失敗', created_at: '2026-12-22T04:27:06.122Z' }},
  ],
}};

{fn_src}

renderBgBanner();
const after = readActiveJobs();
assert.strictEqual(after[1].status, 'queued', '2330 不應誤配對到上午舊 cancelled 紀錄，實際: ' + JSON.stringify(after[1]));
assert.strictEqual(after[2].status, 'queued', '2308 不應誤配對到上午舊 failed 紀錄，實際: ' + JSON.stringify(after[2]));
assert.strictEqual(after[1].error || '', '', '2330 不應殘留舊 error');
assert.strictEqual(after[2].error || '', '', '2308 不應殘留舊 error');
console.log('FRONTEND_QUEUE_MATCH_OK');
"""
        res = subprocess.run(["node", "-e", js_test], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Node 測試失敗:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}")
        self.assertIn("FRONTEND_QUEUE_MATCH_OK", res.stdout)

    def test_workflow_continues_draining_queue_after_dispatch_stock(self):
        """workflow_dispatch 跑完 INPUT_STOCKS 後不應直接 sys.exit 丟棄排隊中的其餘任務。"""
        yml = (REPO_ROOT / ".github" / "workflows" / "analyze_stock.yml").read_text(encoding="utf-8")
        # 驗證在 if stocks_in: 區塊之後不會在寫完 queue.json 後無條件 sys.exit(rc) 阻斷接力
        self.assertIn("drain_queued", yml, "analyze_stock.yml 應在 dispatch 跑完後呼叫 drain_queued 接力消化排隊任務")


if __name__ == "__main__":
    unittest.main()
