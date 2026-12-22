/**
 * Stock AI 決策中樞 — Google Apps Script 雲端橋接器 (Code.gs)
 * -------------------------------------------------------------
 * 綁定您的 Google Drive「千層蛋糕/tasks/」資料夾內檔案：
 * - queue.json    (File ID: 15iZqp24b1BtGcyyxrOEjXyvHEId1sc0d)
 * - overview.json (File ID: 1Lf1iGi_tuxyRpUHNDZsb_FbKLQ1982yf)
 *
 * 部署步驟（僅需 1 分鐘）：
 * 1. 前往 https://script.google.com 建立新專案，貼上本檔案內容。
 * 2. 點擊右上角「部署」->「新增部署作業」-> 類型選擇「網頁應用程式 (Web App)」。
 * 3. 「執行身分」選擇「我 (Me)」，「誰可以存取」選擇「所有人 (Anyone)」。
 * 4. 複製產生的「網頁應用程式網址 (https://script.google.com/macros/s/.../exec)」，
 *    貼入 Stock AI 網頁 App 右上角的「雲端橋接設定」即可從手機隨時隨地派發任務與讀取跨股總覽！
 */

const QUEUE_FILE_ID = '15iZqp24b1BtGcyyxrOEjXyvHEId1sc0d';
const OVERVIEW_FILE_ID = '1Lf1iGi_tuxyRpUHNDZsb_FbKLQ1982yf';

function _readJsonFile(fileId, fallback) {
  try {
    const file = DriveApp.getFileById(fileId);
    const content = file.getBlob().getDataAsString('UTF-8');
    return JSON.parse(content);
  } catch (e) {
    return fallback;
  }
}

function _writeJsonFile(fileId, data) {
  const file = DriveApp.getFileById(fileId);
  file.setContent(JSON.stringify(data, null, 2));
}

function _jsonResponse(payload) {
  return ContentService.createTextOutput(JSON.stringify(payload))
    .setMimeType(ContentService.MimeType.JSON);
}

function doGet(e) {
  const action = (e && e.parameter && e.parameter.action) || 'overview';
  if (action === 'overview') {
    const ov = _readJsonFile(OVERVIEW_FILE_ID, { updated_at: new Date().toISOString(), records: [] });
    const q = _readJsonFile(QUEUE_FILE_ID, { updated_at: new Date().toISOString(), queue: [] });
    return _jsonResponse({
      ok: true,
      overview: ov,
      queue: (q.queue || []).slice(-30)
    });
  }
  if (action === 'enqueue' && e.parameter.stock) {
    return _enqueueTask(e.parameter.stock, e.parameter.force_rebuild === 'true');
  }
  if (action === 'cancel' && e.parameter.id) {
    return _cancelTask(e.parameter.id);
  }
  return _jsonResponse({ ok: false, error: 'Unknown action' });
}

function _cancelTask(taskId) {
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const qData = _readJsonFile(QUEUE_FILE_ID, { updated_at: new Date().toISOString(), queue: [] });
    const list = Array.isArray(qData.queue) ? qData.queue : [];
    let found = false;
    for (let i = 0; i < list.length; i++) {
      if (String(list[i].id) === String(taskId) && (list[i].status === 'queued' || list[i].status === 'analyzing')) {
        list[i].status = 'cancelled';
        found = true;
      }
    }
    qData.queue = list;
    qData.updated_at = new Date().toISOString();
    _writeJsonFile(QUEUE_FILE_ID, qData);
    return _jsonResponse({ ok: true, cancelled: found, id: taskId });
  } finally {
    lock.releaseLock();
  }
}

function doPost(e) {
  try {
    const body = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    const stock = String(body.stock || '').trim();
    const forceRebuild = Boolean(body.force_rebuild);
    if (!stock) {
      return _jsonResponse({ ok: false, error: 'Missing stock parameter' });
    }
    return _enqueueTask(stock, forceRebuild, {
      analysis_provider: body.analysis_provider || 'gemini',
      analysis_model: body.analysis_model || '',
      analysis_thinking_level: body.analysis_thinking_level || '',
      translate_provider: body.translate_provider || 'openrouter',
      translate_model: body.translate_model || '',
      translate_thinking_level: body.translate_thinking_level || '',
      profile: body.profile || 'balanced',
      max_ntd: Number(body.max_ntd || 30),
    });
  } catch (err) {
    return _jsonResponse({ ok: false, error: String(err) });
  }
}

function _triggerGitHubAnalysis(task) {
  const token = PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  if (!token) {
    return { dispatched: false, reason: 'missing_github_token' };
  }
  const url = 'https://api.github.com/repos/bard0228/stock-ai-pwa/actions/workflows/analyze_stock.yml/dispatches';
  const payload = {
    ref: 'main',
    inputs: {
      stocks: String(task.stock || task.code || ''),
      analysis_provider: String(task.analysis_provider || 'gemini'),
      analysis_model: String(task.analysis_model || 'gemini-3.8-flash'),
      analysis_thinking_level: String(task.analysis_thinking_level || ''),
      translate_provider: String(task.translate_provider || 'openrouter'),
      translate_model: String(task.translate_model || 'openrouter:free'),
      translate_thinking_level: String(task.translate_thinking_level || ''),
      profile: String(task.profile || 'balanced'),
      max_ntd: String(task.max_ntd || 30),
    }
  };
  try {
    const resp = UrlFetchApp.fetch(url, {
      method: 'post',
      contentType: 'application/json',
      muteHttpExceptions: true,
      headers: {
        Authorization: 'Bearer ' + token,
        Accept: 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28'
      },
      payload: JSON.stringify(payload)
    });
    const code = resp.getResponseCode();
    if (code === 204 || (code >= 200 && code < 300)) {
      return { dispatched: true };
    }
    return { dispatched: false, reason: 'http_' + code, detail: resp.getContentText().slice(0, 120) };
  } catch (e) {
    return { dispatched: false, reason: String(e).slice(0, 120) };
  }
}

function _enqueueTask(stockRaw, forceRebuild, opts) {
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const qData = _readJsonFile(QUEUE_FILE_ID, { updated_at: new Date().toISOString(), queue: [] });
    const nowIso = new Date().toISOString();
    const taskId = Math.random().toString(16).substring(2, 10);
    const cfg = opts || {};
    const ap = cfg.analysis_provider === 'openrouter' ? 'openrouter' : 'gemini';
    const tp = cfg.translate_provider === 'gemini' ? 'gemini' : 'openrouter';
    const task = {
      id: taskId,
      stock: stockRaw,
      code: stockRaw.toUpperCase(),
      name: stockRaw,
      force_rebuild: Boolean(forceRebuild),
      analysis_provider: ap,
      analysis_model: ap === 'openrouter' ? 'openrouter:free' : String(cfg.analysis_model || 'gemini-3.8-flash'),
      analysis_thinking_level: String(cfg.analysis_thinking_level || '').trim().toLowerCase(),
      translate_provider: tp,
      translate_model: tp === 'openrouter' ? 'openrouter:free' : String(cfg.translate_model || 'gemini-3.8-flash'),
      translate_thinking_level: String(cfg.translate_thinking_level || '').trim().toLowerCase(),
      profile: String(cfg.profile || 'balanced'),
      max_ntd: Number(cfg.max_ntd || 30),
      source: 'gas_pwa',
      status: 'queued',
      created_at: nowIso
    };
    const list = Array.isArray(qData.queue) ? qData.queue : [];
    const hasActive = list.some(function (t) { return t && t.status === 'analyzing'; });
    let dispatchRes = { dispatched: false, reason: 'queued_behind_active' };
    if (!hasActive) {
      dispatchRes = _triggerGitHubAnalysis(task);
      if (dispatchRes.dispatched) {
        task.status = 'analyzing';
      }
    }
    list.push(task);
    qData.queue = list.slice(-100);
    qData.updated_at = nowIso;
    _writeJsonFile(QUEUE_FILE_ID, qData);
    return _jsonResponse({
      ok: true,
      task: task,
      dispatched: dispatchRes.dispatched,
      dispatch_reason: dispatchRes.reason || ''
    });
  } finally {
    lock.releaseLock();
  }
}
