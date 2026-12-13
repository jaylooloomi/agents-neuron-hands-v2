// 已沉澱的對話（frontendspec 第 14 節）：中欄的對話卡片、狀態下拉與數量，右欄的詳情。
// 所有資料都用 textContent 或文字節點顯示；畫面只讀，只提供複製。
import { infoRow, pill } from "./detail.js";
import { copyButton, copyText, el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { AGENT_TOOLS, SESSION_STATUS, SESSION_STATUS_ORDER, labelOf } from "./labels.js";
import { kindBadge } from "./list.js";
import {
  describeResult,
  describeSessionStatus,
  describeVia,
  formatBytes,
  formatTime,
  sessionHash,
  sessionKey,
  sessionLabel,
  sessionNote,
  sessionPrompt,
} from "./text.js";

const join = (parts) => parts.filter(Boolean).join(t("sep.meta"));

function statusPill(session) {
  const view = describeSessionStatus(session);
  return pill(view.tone, view.icon, view.label, { filled: view.filled });
}

// ------------------------------------------------------------------ 中欄

function card(session, selected) {
  const key = sessionKey(session);
  const label = sessionLabel(session);
  return el(
    "li",
    null,
    el(
      "a",
      { className: "card session-card", href: sessionHash(session), dataset: { key }, "aria-current": key === selected ? "true" : null },
      el("span", { className: "card-title", title: label, text: label }),
      el("span", { className: "session-meta", text: join([session.project, formatTime(session.processed_at), describeVia(session, { short: true })]) }),
      el("span", { className: "session-state" }, statusPill(session)),
      icon("chevron-right", { size: 20, className: "card-chevron" }),
    ),
  );
}

export function renderSessionCards(items, { append = false, selected = "" } = {}) {
  const list = document.getElementById("session-list");
  const nodes = items.map((item) => card(item, selected));
  if (append) list.append(...nodes);
  else list.replaceChildren(...nodes);
}

export function markSessionSelected(key) {
  for (const link of document.querySelectorAll("#session-list a.card")) {
    if (link.dataset.key === key) link.setAttribute("aria-current", "true");
    else link.removeAttribute("aria-current");
  }
}

export function renderSessionCount(text) {
  document.getElementById("session-count").textContent = text;
}

// 狀態下拉：全部與 4 種狀態，附上數量；還沒讀到數量時只列名稱。
export function renderSessionFilter(counts, status) {
  const select = document.getElementById("session-status");
  const count = (key) => (counts ? t("paren", { text: counts[key] || 0 }) : "");
  select.replaceChildren(
    el("option", { value: "", text: `${t("filter.all")}${count("all")}` }),
    ...SESSION_STATUS_ORDER.map((key) => el("option", { value: key, text: `${SESSION_STATUS[key].label}${count(key)}` })),
  );
  select.value = status;
}

export function renderSessionEmpty({ filtered, onClear }) {
  document.getElementById("session-list").replaceChildren(
    el(
      "li",
      { className: "empty" },
      filtered
        ? [el("p", { text: t("session.emptyFiltered") }), el("button", { type: "button", className: "link-button", text: t("list.clear"), onClick: onClear })]
        : [el("p", { text: t("session.empty") }), el("p", { className: "empty-hint", text: t("session.emptyHint") })],
    ),
  );
}

// ------------------------------------------------------------------ 右欄

function fileText(session) {
  if (session.file) return join([t("session.fileModified", { time: formatTime(session.file.modified_at) }), formatBytes(session.file.size_bytes)]);
  return t(session.status === "file_missing" ? "session.fileGone" : "session.fileUnreadable");
}

function promptRow(text) {
  const body = el("pre", { className: "prompt-text", text });
  const hint = el("span", { className: "copy-hint", role: "status" });
  const button = copyButton(t("session.copyPrompt"));
  button.addEventListener("click", () => copyText(text, { button, selectNode: body, hint }));
  return infoRow(t("detail.prompt"), el("div", { className: "prompt-box" }, body, button), el("div", { className: "prompt-actions" }, hint));
}

// 成果連結：點了回到成果，打開那一筆；停用的標「停用」。
function memoryList(memories) {
  if (!memories.length) return el("p", { className: "muted", text: t("session.noMemories") });
  return el(
    "ul",
    { className: "session-memory-list" },
    memories.map((memory) =>
      el(
        "li",
        null,
        el(
          "a",
          { className: "session-memory", href: `#${encodeURIComponent(memory.id)}` },
          kindBadge(memory.kind),
          el("span", { className: "session-memory-title", text: memory.title }),
          memory.status === "disabled" ? el("span", { className: "badge badge-off", text: t("status.disabled") }) : null,
          icon("chevron-right", { size: 18, className: "session-memory-chevron" }),
        ),
      ),
    ),
  );
}

export function renderSessionDetail(session) {
  const idCode = el("code", { text: session.session_id });
  const idHint = el("span", { className: "copy-hint", role: "status" });
  const idCopy = copyButton(t("session.copyId"), { size: 14 });
  idCopy.addEventListener("click", () => copyText(session.session_id, { button: idCopy, selectNode: idCode, hint: idHint }));
  const head = el(
    "div",
    { className: "detail-head" },
    el(
      "div",
      { className: "head-main" },
      el("p", { className: "badges" }, el("span", { className: "badge badge-domain", text: labelOf(AGENT_TOOLS, session.agent_tool) })),
      el("h2", { className: "detail-title", id: "detail-title", text: sessionLabel(session) }),
      el("p", { className: "pills" }, statusPill(session)),
      el("p", { className: "ids session-ids" }, "session ID", idCode, idCopy, idHint),
    ),
  );
  const result = session.result || {};
  const outcome = describeResult(result);
  const rows = [
    infoRow(
      t("session.project"),
      el("p", { className: session.project ? "info-text data-text" : "info-text", text: session.project || t("session.unknownProject") }),
      session.project_dir ? el("p", { className: "info-sub info-path", text: session.project_dir }) : null,
    ),
    infoRow(t("session.lastDistilled"), el("p", { className: "info-text", text: join([formatTime(session.processed_at), describeVia(session)]) })),
  ];
  if (result.coverage) rows.push(infoRow(t("session.coverage"), el("p", { className: "info-text data-text", text: result.coverage })));
  if (outcome || result.note) {
    rows.push(
      infoRow(
        t("session.result"),
        outcome ? el("p", { className: "info-text", text: outcome }) : null,
        result.note ? el("p", { className: "info-sub", text: result.note }) : null,
      ),
    );
  }
  rows.push(infoRow(t("session.file"), el("p", { className: "info-text", text: fileText(session) })));
  rows.push(infoRow(t("detail.status"), el("p", { className: "info-text", text: sessionNote(session) })));
  const prompt = sessionPrompt(session);
  if (prompt) rows.push(promptRow(prompt));
  const memories = session.memory_list || [];
  return [
    head,
    el("section", { className: "info-card", "aria-label": t("nav.log") }, rows),
    el(
      "section",
      { className: "session-memories", "aria-labelledby": "session-memories-title" },
      el("h3", { className: "panel-heading", id: "session-memories-title", text: t("session.memories", { count: memories.length }) }),
      memoryList(memories),
    ),
  ];
}
