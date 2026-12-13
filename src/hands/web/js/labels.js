// 中文標籤與對照表：只有常數，不碰 DOM（E61）。

export const KIND_ORDER = ["experience", "preference", "standard", "procedure"];

// label：全名；short：中欄四色數字用的短名；icon：icons.js 的名稱。
export const KINDS = {
  experience: { label: "經驗", short: "經驗", icon: "book-open" },
  preference: { label: "偏好與習慣", short: "偏好", icon: "sliders-knobs" },
  standard: { label: "規範與標準", short: "規範", icon: "shield-check" },
  procedure: { label: "流程", short: "流程", icon: "workflow" },
};

export const DOMAIN_ICONS = {
  engineering: "code-xml",
  research: "flask-conical",
  product: "box",
  market: "megaphone",
  business: "briefcase",
  management: "users",
  operations: "settings",
};
export const DOMAIN_FALLBACK_ICON = "tag";

// 「未指定」領域在畫面上的值；送 API 時換成 domain_unassigned=true（E61）。
export const UNASSIGNED = "__unassigned__";
export const UNASSIGNED_LABEL = "未指定";
export const UNASSIGNED_ICON = "circle-dashed";

export const BASIS = {
  observation: { label: "實際觀察", icon: "eye", tone: "observation" },
  user_directive: { label: "使用者要求", icon: "user", tone: "directive" },
  inference: { label: "AI 推論", icon: "sparkles", tone: "inference" },
};

export const VERIFICATION = {
  unverified: { label: "未驗證", icon: "circle-check", tone: "neutral", filled: false },
  verified: { label: "已驗證", icon: "circle-check", tone: "success", filled: true },
  disputed: { label: "有爭議", icon: "shield-exclamation-point", tone: "danger", filled: false },
};

export const STATUS = {
  active: { label: "啟用", icon: "circle-check", tone: "success", filled: true },
  disabled: { label: "停用", icon: "circle-pause", tone: "muted", filled: false },
};

// GET /v1/sync 的 state 與畫面顯示（frontendspec 5.2）。disabled、unavailable、unknown 不是 API 的 state。
export const SYNC_STATES = {
  synced: { label: "已同步", icon: "circle-check", tone: "success", filled: true },
  scheduled: { label: "同步中", icon: "refresh-cw", tone: "primary", spin: true },
  running: { label: "同步中", icon: "refresh-cw", tone: "primary", spin: true },
  pending_push: { label: "待推送", icon: "clock", tone: "warn" },
  behind: { label: "待同步", icon: "clock", tone: "warn" },
  snapshot_failed: { label: "同步失敗", icon: "triangle-exclamation-point", tone: "danger" },
  disabled: { label: "未啟用同步", icon: "cloud-off", tone: "muted" },
  unavailable: { label: "無法取得同步狀態", icon: "triangle-exclamation-point", tone: "muted" },
  unknown: { label: "同步狀態不明", icon: "info", tone: "muted" },
};

export const SYNC_ERRORS = {
  offline: "離線",
  auth: "認證失敗",
  remote_missing: "找不到遠端",
  remote_diverged: "遠端分歧",
  push_failed: "推送失敗",
  sync_failed: "快照或提交失敗",
};

export const FIELD_LABELS = {
  title: "標題",
  summary: "摘要",
  keywords: "關鍵字",
  kind: "類型",
  domain_id: "領域",
  content_md: "全文",
  applies_when: "適用情境",
  basis: "依據",
  verification_status: "驗證狀態",
  suggested_prompt: "建議 prompt",
  status: "狀態",
};

export const AGENT_TOOLS = { "claude-code": "Claude Code" };

// 這兩種類型一定顯示「建議 prompt」一列；其他類型只在有 prompt 時顯示（D2）。
export const PROMPT_KINDS = ["procedure", "experience"];

export function labelOf(map, value) {
  const entry = map[value];
  if (entry === undefined) return value || "";
  return typeof entry === "string" ? entry : entry.label;
}

// 已沉澱的對話（frontendspec 第 14 節）：狀態的文字、圖示與色調，以及沉澱的方式。
export const SESSION_STATUS_ORDER = ["new_messages", "no_new", "file_missing", "unknown"];

export const SESSION_STATUS = {
  new_messages: { label: "有新訊息", icon: "refresh-cw", tone: "warn" },
  no_new: { label: "沒有新訊息", icon: "circle-check", tone: "success", filled: true },
  file_missing: { label: "紀錄檔已不在", icon: "cloud-off", tone: "muted" },
  unknown: { label: "無法判斷", icon: "circle-question-mark", tone: "muted" },
};

export const SESSION_VIA = {
  batch: "批次沉澱",
  distill: "單次沉澱",
  source: "依成果來源推定",
};
