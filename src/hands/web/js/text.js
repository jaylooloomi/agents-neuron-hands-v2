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
  // 推送到 GitHub 時才加上 GitHub（frontendspec 13.2）；推送關閉時資料只提交到本機的資料專案。
  if (sync.remote_host === "github.com" && sync.push_enabled !== false && result.key !== "unknown") {
    result.label = `GitHub ${result.label}`;
    if (result.key === "synced") {
      result.icon = "github";
      result.tone = "plain";
      result.filled = false;
    }
  }
  const parts = [];
  if (sync.last_push_ok_at) parts.push(`最後一次推送：${formatTime(sync.last_push_ok_at)}`);
  if (sync.push_enabled === false) parts.push("推送已關閉：只提交到本機的資料專案");
  if (sync.last_error_code && result.key !== "synced") {
    parts.push(`原因：${SYNC_ERRORS[sync.last_error_code] || sync.last_error_code}`);
  }
  result.detail = parts.join("；");
  return result;
}

const BYTE_UNITS = ["B", "KB", "MB", "GB", "TB"];

// 容量：1024 進位，到小數一位，例如 27.1 MB（frontendspec 13.3）；不是數字時回傳空字串。
export function formatBytes(bytes) {
  const value = Number(bytes);
  if (bytes === null || bytes === undefined || bytes === "" || !Number.isFinite(value) || value < 0) return "";
  let size = value;
  let unit = 0;
  while (size >= 1024 && unit < BYTE_UNITS.length - 1) {
    size /= 1024;
    unit += 1;
  }
  return unit === 0 ? `${Math.round(size)} B` : `${size.toFixed(1)} ${BYTE_UNITS[unit]}`;
}

// GET /v1/about 的 storage → 左下角「本機儲存」；讀不到時回傳 null。ratio 是所在磁碟已用的比例。
export function describeStorage(storage) {
  if (!storage || typeof storage !== "object") return null;
  const home = Number(storage.home_bytes);
  const total = Number(storage.disk_total_bytes);
  const free = Number(storage.disk_free_bytes);
  if (![home, total, free].every(Number.isFinite) || total <= 0 || home < 0 || free < 0) return null;
  const ratio = Math.min(1, Math.max(0, (total - free) / total));
  const percent = Math.round(ratio * 100);
  return {
    label: `${formatBytes(home)} · 可用 ${formatBytes(free)}`,
    ratio,
    percent,
    detail: `hands 的工作目錄 ${formatBytes(home)}（不含執行環境）；所在磁碟可用 ${formatBytes(free)}，已用 ${percent}%`,
  };
}

// GET /v1/about 的 data_repo → 右上角帳號（frontendspec 13.2）。
// kind：none 沒有資料專案（或讀取失敗）、no-remote 沒有遠端、local 遠端在這台電腦上、remote 有主機與帳號。
export function describeAccount(dataRepo) {
  const remote = dataRepo && typeof dataRepo === "object" ? dataRepo.remote : null;
  const owner = remote && remote.owner ? String(remote.owner) : "";
  const host = remote && remote.host ? String(remote.host) : "";
  let kind = "remote";
  if (!dataRepo || typeof dataRepo !== "object") kind = "none";
  else if (!remote) kind = "no-remote";
  else if (!host) kind = "local";
  return {
    kind,
    initial: kind === "remote" && owner ? [...owner][0].toUpperCase() : "",
    owner: kind === "remote" ? owner : "",
    host,
    name: remote && remote.name ? String(remote.name) : "",
    commitName: dataRepo && dataRepo.commit_name ? String(dataRepo.commit_name) : "",
  };
}

// 左下角的深淺色按鈕：顯示切換後的模式（frontendspec 13.3）。
export function themeToggleView(resolved) {
  return resolved === "dark"
    ? { icon: "sun", label: "淺色", action: "切換成淺色", next: "light" }
    : { icon: "moon", label: "深色", action: "切換成深色", next: "dark" };
}
