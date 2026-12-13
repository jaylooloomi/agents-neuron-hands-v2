// 標籤與對照表：只有常數與純函式，不碰 DOM（E61）。
// 文字都在 messages.js（0.3.4，E65）：這裡只記鍵名，label、short 是 getter，讀取時照目前的語言找文字，
// 呼叫的地方照舊寫 KINDS[kind].label、labelOf(STATUS, value)。
import { baseText, t } from "./i18n.js";

// 物件加上會翻譯的屬性：labelled({ icon: "eye" }, { label: "basis.observation" }).label 是目前語言的文字。
function labelled(props, keys) {
  const entry = { ...props };
  for (const [name, key] of Object.entries(keys)) Object.defineProperty(entry, name, { get: () => t(key), enumerable: true });
  return entry;
}

export const KIND_ORDER = ["experience", "preference", "standard", "procedure"];

// label：全名；short：中欄四色數字用的短名；icon：icons.js 的名稱。
export const KINDS = {
  experience: labelled({ icon: "book-open" }, { label: "kind.experience", short: "kind.experience.short" }),
  preference: labelled({ icon: "sliders-knobs" }, { label: "kind.preference", short: "kind.preference.short" }),
  standard: labelled({ icon: "shield-check" }, { label: "kind.standard", short: "kind.standard.short" }),
  procedure: labelled({ icon: "workflow" }, { label: "kind.procedure", short: "kind.procedure.short" }),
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
export const UNASSIGNED_ICON = "circle-dashed";

export function unassignedLabel() {
  return t("domain.unassigned");
}

// 內建領域（schema.INITIAL_DOMAINS）。名稱還是預設的中文名稱時照目前的語言翻譯；
// 使用者改過名稱或自己建立的領域，照存的名稱顯示（設計 6.4）。domain 是 null 時是「未指定」。
const BUILTIN_DOMAINS = ["engineering", "research", "product", "market", "business", "management", "operations"];

export function domainLabel(domain) {
  if (!domain) return unassignedLabel();
  const name = domain.name || domain.code || "";
  if (!BUILTIN_DOMAINS.includes(domain.code)) return name;
  const key = `domain.${domain.code}`;
  return domain.name === baseText(key) ? t(key) : name;
}

export const BASIS = {
  observation: labelled({ icon: "eye", tone: "observation" }, { label: "basis.observation" }),
  user_directive: labelled({ icon: "user", tone: "directive" }, { label: "basis.user_directive" }),
  inference: labelled({ icon: "sparkles", tone: "inference" }, { label: "basis.inference" }),
};

export const VERIFICATION = {
  unverified: labelled({ icon: "circle-check", tone: "neutral", filled: false }, { label: "verification.unverified" }),
  verified: labelled({ icon: "circle-check", tone: "success", filled: true }, { label: "verification.verified" }),
  disputed: labelled({ icon: "shield-exclamation-point", tone: "danger", filled: false }, { label: "verification.disputed" }),
};

export const STATUS = {
  active: labelled({ icon: "circle-check", tone: "success", filled: true }, { label: "status.active" }),
  disabled: labelled({ icon: "circle-pause", tone: "muted", filled: false }, { label: "status.disabled" }),
};

// GET /v1/sync 的 state 與畫面顯示（frontendspec 5.2）。disabled、unavailable、unknown 不是 API 的 state。
export const SYNC_STATES = {
  synced: labelled({ icon: "circle-check", tone: "success", filled: true }, { label: "sync.synced" }),
  scheduled: labelled({ icon: "refresh-cw", tone: "primary", spin: true }, { label: "sync.syncing" }),
  running: labelled({ icon: "refresh-cw", tone: "primary", spin: true }, { label: "sync.syncing" }),
  pending_push: labelled({ icon: "clock", tone: "warn" }, { label: "sync.pendingPush" }),
  behind: labelled({ icon: "clock", tone: "warn" }, { label: "sync.behind" }),
  snapshot_failed: labelled({ icon: "triangle-exclamation-point", tone: "danger" }, { label: "sync.failed" }),
  disabled: labelled({ icon: "cloud-off", tone: "muted" }, { label: "sync.disabled" }),
  unavailable: labelled({ icon: "triangle-exclamation-point", tone: "muted" }, { label: "sync.unavailable" }),
  unknown: labelled({ icon: "info", tone: "muted" }, { label: "sync.unknown" }),
};

export const SYNC_ERRORS = labelled(
  {},
  {
    offline: "sync.error.offline",
    auth: "sync.error.auth",
    remote_missing: "sync.error.remoteMissing",
    remote_diverged: "sync.error.remoteDiverged",
    push_failed: "sync.error.pushFailed",
    sync_failed: "sync.error.syncFailed",
  },
);

export const FIELD_LABELS = labelled(
  {},
  {
    title: "field.title",
    summary: "detail.summary",
    keywords: "detail.keywords",
    kind: "field.kind",
    domain_id: "field.domain",
    content_md: "detail.tab.content",
    applies_when: "detail.appliesWhen",
    basis: "detail.basis",
    verification_status: "field.verification",
    suggested_prompt: "detail.prompt",
    status: "detail.status",
  },
);

export const AGENT_TOOLS = { "claude-code": "Claude Code" };

// 這兩種類型一定顯示「建議 prompt」一列；其他類型只在有 prompt 時顯示（D2）。
export const PROMPT_KINDS = ["procedure", "experience"];

// 對照表裡沒有的值照原樣顯示；只看對照表自己的鍵，不會讀到 toString 之類繼承來的屬性。
export function labelOf(map, value) {
  if (value === undefined || value === null || !Object.hasOwn(map, value)) return value || "";
  const entry = map[value];
  return typeof entry === "string" ? entry : entry.label;
}

// 已沉澱的對話（frontendspec 第 14 節）：狀態的文字、圖示與色調，以及沉澱的方式。
export const SESSION_STATUS_ORDER = ["new_messages", "no_new", "file_missing", "unknown"];

export const SESSION_STATUS = {
  new_messages: labelled({ icon: "refresh-cw", tone: "warn" }, { label: "session.status.new_messages" }),
  no_new: labelled({ icon: "circle-check", tone: "success", filled: true }, { label: "session.status.no_new" }),
  file_missing: labelled({ icon: "cloud-off", tone: "muted" }, { label: "session.status.file_missing" }),
  unknown: labelled({ icon: "circle-question-mark", tone: "muted" }, { label: "session.status.unknown" }),
};

export const SESSION_VIA = labelled(
  {},
  {
    batch: "session.via.batch",
    distill: "session.via.distill",
    source: "session.via.source",
  },
);
