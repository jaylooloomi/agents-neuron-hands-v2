// 文字處理：時間格式、適用情境切句、快捷鍵標示、同步狀態說明。
// 純函式，不碰 DOM；Node 測試直接載入（tests/web/text.test.mjs）。
import { SYNC_ERRORS, SYNC_STATES } from "./labels.js";

const pad = (value) => String(value).padStart(2, "0");

// 以本機時間顯示到分鐘，例如 2026-12-13 00:41；無法解析時照原文。
export function formatTime(iso) {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return String(iso);
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

const PAIRS = { "（": "）", "(": ")", "「": "」", "『": "』", "[": "]", "【": "】", "“": "”", "‘": "’" };
const BREAKS = new Set(["。", "；", ";"]);
const LIST_MARK = /^(?:[-*+•]\s+|\d+[.)]\s+|\d+、\s*)/;

// 適用情境切成條列（frontendspec 5.5）：
// 有換行時照行切並去掉清單符號；否則在「。」「；」後面切開，括號與引號裡的不切。
export function splitSentences(text) {
  const source = String(text ?? "").trim();
  if (!source) return [];
  if (source.includes("\n")) {
    return source
      .split("\n")
      .map((line) => line.trim().replace(LIST_MARK, "").trim())
      .filter(Boolean);
  }
  const out = [];
  const closers = [];
  let current = "";
  for (const ch of source) {
    current += ch;
    if (PAIRS[ch]) closers.push(PAIRS[ch]);
    else if (closers.length && ch === closers[closers.length - 1]) closers.pop();
    else if (!closers.length && BREAKS.has(ch)) {
      out.push(current.trim());
      current = "";
    }
  }
  if (current.trim()) out.push(current.trim());
  return out.filter(Boolean);
}

// 頂部搜尋框的快捷鍵提示：Mac 與 iPad 是 ⌘ K，其他系統是 Ctrl K。
export function shortcutLabel(nav) {
  const platform = String(nav?.userAgentData?.platform || nav?.platform || "");
  return /mac|iphone|ipad|ipod/i.test(platform) ? "⌘ K" : "Ctrl K";
}

const API_STATES = new Set(["synced", "scheduled", "running", "pending_push", "behind", "snapshot_failed"]);

// GET /v1/sync 回應裡的 sync 物件 → 頂部顯示（frontendspec 5.2）；sync 為 null 表示請求失敗。
export function describeSync(sync) {
  const view = (key) => {
    const entry = SYNC_STATES[key];
    return {
      key,
      label: entry.label,
      icon: entry.icon,
      tone: entry.tone,
      spin: Boolean(entry.spin),
      filled: Boolean(entry.filled),
      detail: "",
    };
  };
  if (!sync || typeof sync !== "object") return view("unavailable");
  if (sync.enabled === false) return view("disabled");
  const result = view(API_STATES.has(sync.state) ? sync.state : "unknown");
  const parts = [];
  if (sync.last_push_ok_at) parts.push(`最後一次推送：${formatTime(sync.last_push_ok_at)}`);
  if (sync.push_enabled === false) parts.push("推送已關閉：只提交到本機的資料專案");
  if (sync.last_error_code && result.key !== "synced") {
    parts.push(`原因：${SYNC_ERRORS[sync.last_error_code] || sync.last_error_code}`);
  }
  result.detail = parts.join("；");
  return result;
}
