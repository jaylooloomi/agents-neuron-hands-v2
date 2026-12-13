// 文字處理：時間格式、適用情境切句、快捷鍵標示、同步狀態說明、已沉澱的對話（網址、狀態與 prompt）、API 的錯誤。
// 純函式，不碰 DOM；Node 測試直接載入（tests/web/text.test.mjs）。介面文字都來自 messages.js（0.3.4，E65）。
import { hasText, language, t } from "./i18n.js";
import { labelOf, SESSION_STATUS, SESSION_VIA, SYNC_ERRORS, SYNC_STATES } from "./labels.js";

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
    result.label = t("sync.github", { label: result.label });
    if (result.key === "synced") {
      result.icon = "github";
      result.tone = "plain";
      result.filled = false;
    }
  }
  const parts = [];
  if (sync.last_push_ok_at) parts.push(t("sync.lastPush", { time: formatTime(sync.last_push_ok_at) }));
  if (sync.push_enabled === false) parts.push(t("sync.pushOff"));
  if (sync.last_error_code && result.key !== "synced") {
    parts.push(t("sync.reason", { reason: labelOf(SYNC_ERRORS, sync.last_error_code) }));
  }
  result.detail = parts.join(t("sep.clause"));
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
    label: t("storage.label", { home: formatBytes(home), free: formatBytes(free) }),
    ratio,
    percent,
    detail: t("storage.detail", { home: formatBytes(home), free: formatBytes(free), percent }),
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
    ? { icon: "sun", label: t("theme.light"), action: t("theme.toLight"), next: "light" }
    : { icon: "moon", label: t("theme.dark"), action: t("theme.toDark"), next: "dark" };
}

// ------------------------------------------------------------------ 已沉澱的對話（frontendspec 第 14 節）

// 一段對話的識別：agent_tool 不含「/」，所以「agent_tool/session_id」不會混淆。
export function sessionKey(session) {
  return session && session.agent_tool && session.session_id ? `${session.agent_tool}/${session.session_id}` : "";
}

// 網址：#sessions 是對話清單，#sessions/<agent_tool>/<session_id> 是選了一段對話，其他是成果的 ID。
// 解碼失敗時當成成果模式、不選任何一筆。
export function parseRoute(hash) {
  const raw = String(hash ?? "").replace(/^#/, "");
  if (raw === "sessions" || raw.startsWith("sessions/")) {
    const parts = raw === "sessions" ? [] : raw.slice("sessions/".length).split("/");
    if (parts.length !== 2 || !parts[0] || !parts[1]) return { mode: "sessions", session: null };
    try {
      return { mode: "sessions", session: { agent_tool: decodeURIComponent(parts[0]), session_id: decodeURIComponent(parts[1]) } };
    } catch (error) {
      return { mode: "memories", id: "" };
    }
  }
  try {
    return { mode: "memories", id: decodeURIComponent(raw) };
  } catch (error) {
    return { mode: "memories", id: "" };
  }
}

export function sessionHash(session) {
  if (!sessionKey(session)) return "#sessions";
  return `#sessions/${encodeURIComponent(session.agent_tool)}/${encodeURIComponent(session.session_id)}`;
}

// 卡片與詳情的標題：沒有標題時用 session ID 的前 8 碼。
export function sessionLabel(session) {
  const title = String(session?.title ?? "").trim();
  if (title) return title;
  const id = String(session?.session_id ?? "");
  return id ? `session ${id.slice(0, 8)}` : t("session.untitled");
}

export function describeSessionStatus(session) {
  const key = SESSION_STATUS[session?.status] ? session.status : "unknown";
  const entry = SESSION_STATUS[key];
  const count = Number(session?.new_messages);
  const label = key === "new_messages" && Number.isFinite(count) && count > 0 ? t("session.newCount", { count }) : entry.label;
  return { key, label, icon: entry.icon, tone: entry.tone, filled: Boolean(entry.filled) };
}

// 沉澱的方式；批次沉澱附上工作標題（short 時不附）。
export function describeVia(session, { short = false } = {}) {
  const label = labelOf(SESSION_VIA, session?.via);
  const job = !short && session?.via === "batch" && session.job && session.job.title ? t("paren", { text: session.job.title }) : "";
  return label + job;
}

// 處理結果：「新增 2、更新 1」，有略過或未解衝突時加上；沒有結果時回傳空字串。
export function describeResult(result) {
  if (!result || typeof result !== "object") return "";
  const parts = [];
  if (Number.isFinite(result.created)) parts.push(t("result.created", { count: result.created }));
  if (Number.isFinite(result.updated)) parts.push(t("result.updated", { count: result.updated }));
  if (result.skipped) parts.push(t("result.skipped", { count: result.skipped }));
  if (result.conflicts) parts.push(t("result.conflicts", { count: result.conflicts }));
  return parts.join(t("sep.list"));
}

// 詳情的狀態說明。
// 依成果來源推定的對話（via 是 source）沒有沉澱點：成果的新版本會沿用原有的來源，推定的時間可能晚於實際沉澱，
// 不能當成起點，所以建議整段重新沉澱（PR #17 審查後）。
export function sessionNote(session) {
  const status = describeSessionStatus(session).key;
  if (status === "new_messages") {
    const count = Number(session.new_messages);
    const last = session.last_message_at ? t("session.note.last", { time: formatTime(session.last_message_at) }) : "";
    const first = Number.isFinite(count) && count > 0 ? t("session.note.newCount", { count, last }) : t("session.note.newSome", { last });
    const second = t(session.via === "source" ? "session.note.sourceAdvice" : "session.note.batchAdvice");
    return t("session.note.join", { first, second });
  }
  if (status === "no_new") return t("session.note.noNew");
  if (status === "file_missing") return t("session.note.fileMissing");
  if (session?.agent_tool && session.agent_tool !== "claude-code") return t("session.note.otherTool");
  return t("session.note.unknown");
}

// 有新訊息時給一段可以複製的 prompt：交給 hands 批次沉澱，只處理上次沉澱之後的新內容；
// 依成果來源推定的對話改成整段重新沉澱。其他狀態回傳 null。prompt 跟著介面語言（設計 6.6）。
export function sessionPrompt(session) {
  if (!session || describeSessionStatus(session).key !== "new_messages" || !session.session_id) return null;
  const title = String(session.title ?? "").trim();
  const key = session.via === "source" ? "session.prompt.source" : "session.prompt.batch";
  return t(key, { id: session.session_id, title: title ? t("paren", { text: title }) : "" });
}

// ------------------------------------------------------------------ API 的錯誤（0.3.4，設計 6.5）

// error 是 { code, message, status }；null 表示連不上服務。繁體中文照舊顯示服務的訊息（比較具體），
// 其他語言依 code 對應，不認得的代碼附上代碼與 HTTP 狀態。
export function apiErrorMessage(error) {
  if (!error) return t("error.offline");
  const { code, message, status } = error;
  if (language() === "zh-Hant" && message) return message;
  if (code && hasText(`error.code.${code}`)) return t(`error.code.${code}`);
  if (code) return t("error.unknown", { code, status });
  return t("error.http", { status });
}
