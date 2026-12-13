// 右欄：抬頭（徽章、標題、標籤膠囊、ID 與時間、資訊框）、資訊卡（含建議 prompt）、分頁（全文、來源、歷史）。
// frontendspec 5.5；所有資料都用 textContent 或文字節點顯示。
import { copyButton, copyText, el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { AGENT_TOOLS, BASIS, FIELD_LABELS, PROMPT_KINDS, STATUS, VERIFICATION, labelOf } from "./labels.js";
import { domainBadge, kindBadge } from "./list.js";
import { parse, render } from "./markdown.js";
import { formatTime, splitSentences } from "./text.js";

// 分頁的名稱與字典的鍵。
export const TABS = [
  ["content", "detail.tab.content"],
  ["sources", "detail.tab.sources"],
  ["history", "detail.tab.history"],
];

const fallback = (value) => ({ label: value || "", icon: "info", tone: "muted", filled: false });

export function renderDetailMessage(text, { error = false } = {}) {
  return el("p", { className: error ? "placeholder error" : "placeholder", text });
}

export function pill(tone, iconName, text, { filled = false } = {}) {
  return el("span", { className: "pill", dataset: { tone } }, iconName ? icon(iconName, { size: 16, filled }) : null, text);
}

function renderHead(memory) {
  const status = STATUS[memory.status] || fallback(memory.status);
  const verification = VERIFICATION[memory.verification_status] || fallback(memory.verification_status);
  const basis = BASIS[memory.basis] || fallback(memory.basis);
  const idCode = el("code", { text: memory.id });
  const idHint = el("span", { className: "copy-hint", role: "status" });
  const idCopy = copyButton(t("detail.copyId"), { size: 14 });
  idCopy.addEventListener("click", () => copyText(memory.id, { button: idCopy, selectNode: idCode, hint: idHint }));
  const main = el(
    "div",
    { className: "head-main" },
    el("p", { className: "badges" }, kindBadge(memory.kind), domainBadge(memory.domain)),
    el("h2", { className: "detail-title", id: "detail-title", text: memory.title }),
    el(
      "p",
      { className: "pills" },
      pill("version", null, t("detail.version", { n: memory.current_revision })),
      pill(status.tone, status.icon, status.label, { filled: status.filled }),
      pill(verification.tone, verification.icon, verification.label, { filled: verification.filled }),
      pill(basis.tone, basis.icon, basis.label),
      el("span", { className: "pill pill-plain" }, icon("chart-no-axes-column", { size: 16 }), t("detail.useCount", { count: memory.use_count })),
    ),
    el(
      "p",
      { className: "ids" },
      "ID",
      idCode,
      idCopy,
      idHint,
      el("span", { "aria-hidden": "true", text: t("sep.meta") }),
      t("detail.created", { time: formatTime(memory.created_at) }),
      el("span", { "aria-hidden": "true", text: t("sep.meta") }),
      t("detail.updated", { time: formatTime(memory.updated_at) }),
    ),
  );
  // 設計圖的「來源」其實是依據，改標「依據」，避免和「來源」分頁同名（D4）。
  const meta = el(
    "dl",
    { className: "meta-box", "aria-label": t("detail.meta") },
    el("dt", { text: t("detail.status") }),
    el("dd", { text: status.label }),
    el("dt", { text: t("detail.verification") }),
    el("dd", { text: verification.label }),
    el("dt", { text: t("detail.basis") }),
    el("dd", { text: basis.label }),
    el("dt", { text: t("detail.versionLabel") }),
    el("dd", { text: t("detail.version", { n: memory.current_revision }) }),
    el("dt", { text: t("detail.uses") }),
    el("dd", { text: t("detail.usesValue", { count: memory.use_count }) }),
  );
  return el("div", { className: "detail-head" }, main, meta);
}

export function infoRow(label, ...content) {
  return el(
    "div",
    { className: "info-row" },
    el("div", { className: "info-label", text: label }),
    el("div", { className: "info-value" }, ...content),
  );
}

// 建議 prompt（D2）：先顯示 4 行，較長時可以展開；右上角是複製按鈕。
function renderPrompt(memory) {
  const text = memory.suggested_prompt;
  if (!text) {
    if (!PROMPT_KINDS.includes(memory.kind)) return null;
    return infoRow(t("detail.prompt"), el("p", { className: "info-text muted", text: t("detail.noPrompt") }));
  }
  const body = el("pre", { className: "prompt-text data-text", text });
  const hint = el("span", { className: "copy-hint", role: "status" });
  const button = copyButton(t("detail.copyPrompt"));
  button.addEventListener("click", () => copyText(text, { button, selectNode: body, hint }));
  const box = el("div", { className: "prompt-box", dataset: { collapsed: "true" } }, body, button);
  const toggle = el("button", { type: "button", className: "link-button prompt-toggle", hidden: true, "aria-expanded": "false", text: t("detail.expand") });
  toggle.addEventListener("click", () => {
    const expand = box.dataset.collapsed === "true";
    box.dataset.collapsed = expand ? "false" : "true";
    toggle.textContent = expand ? t("detail.collapse") : t("detail.expand");
    toggle.setAttribute("aria-expanded", expand ? "true" : "false");
  });
  // 放進畫面後才量得到高度；視窗寬度改變時重新判斷是否超過 4 行。
  const measure = () => {
    if (box.dataset.collapsed === "true") toggle.hidden = body.scrollHeight <= body.clientHeight + 2;
  };
  new ResizeObserver(measure).observe(body);
  return infoRow(t("detail.prompt"), box, el("div", { className: "prompt-actions" }, toggle, hint));
}

function renderInfo(memory) {
  const rows = [infoRow(t("detail.summary"), el("p", { className: "info-text data-text", text: memory.summary }))];
  const sentences = splitSentences(memory.applies_when);
  if (sentences.length) {
    rows.push(infoRow(t("detail.appliesWhen"), el("ul", { className: "info-bullets" }, sentences.map((sentence) => el("li", { text: sentence })))));
  }
  if (memory.keywords && memory.keywords.length) {
    rows.push(infoRow(t("detail.keywords"), el("div", { className: "keywords" }, memory.keywords.map((word) => el("span", { className: "keyword", text: word })))));
  }
  const prompt = renderPrompt(memory);
  if (prompt) rows.push(prompt);
  return el("section", { className: "info-card", "aria-label": t("detail.info") }, rows);
}

function memoryLinks(ids) {
  const out = [];
  ids.forEach((id, index) => {
    if (index > 0) out.push(t("sep.list"));
    out.push(el("a", { className: "ref", href: `#${encodeURIComponent(id)}`, text: id }));
  });
  return out;
}

function renderSources(memory) {
  const sources = memory.sources || [];
  const parts = [];
  if (!sources.length) {
    parts.push(el("p", { className: "muted", text: t("detail.noSources") }));
  } else {
    parts.push(
      el(
        "ul",
        { className: "source-list" },
        sources.map((source) =>
          el(
            "li",
            { className: "source-card" },
            el("span", { className: "source-title", text: source.session_title || source.session_id }),
            el("span", {
              className: "source-meta",
              text: [
                AGENT_TOOLS[source.agent_tool] || source.agent_tool,
                source.session_title ? source.session_id : null,
                source.locator,
              ]
                .filter(Boolean)
                .join(t("sep.source")),
            }),
          ),
        ),
      ),
    );
  }
  const outgoing = (memory.relations && memory.relations.outgoing) || [];
  const incoming = (memory.relations && memory.relations.incoming) || [];
  const derived = outgoing.filter((relation) => relation.type === "derived_from").map((relation) => relation.to);
  const merged = incoming.filter((relation) => relation.type === "derived_from").map((relation) => relation.from);
  if (derived.length || merged.length) {
    parts.push(
      el("h3", { className: "panel-heading", text: t("detail.related") }),
      el(
        "div",
        { className: "relations" },
        derived.length ? el("p", null, t("detail.mergedFrom"), memoryLinks(derived)) : null,
        merged.length ? el("p", null, t("detail.mergedInto"), memoryLinks(merged)) : null,
      ),
    );
  }
  return parts;
}

function renderHistory(revisions) {
  const items = [...((revisions && revisions.items) || [])].reverse();
  if (!items.length) return el("p", { className: "muted", text: t("detail.noHistory") });
  return el(
    "ol",
    { className: "timeline" },
    items.map((item) => {
      const changed = (item.changed_fields || []).map((name) => labelOf(FIELD_LABELS, name));
      return el(
        "li",
        null,
        el(
          "div",
          { className: "rev-head" },
          el("span", { className: "pill", dataset: { tone: "version" }, text: t("detail.version", { n: item.revision }) }),
          el("span", { text: formatTime(item.created_at) }),
          el("span", { text: labelOf(STATUS, item.status) }),
        ),
        el("p", { className: item.change_reason ? "rev-reason data-text" : "rev-reason", text: item.change_reason || t("detail.noReason") }),
        changed.length ? el("p", { className: "rev-fields", text: t("detail.changed", { fields: changed.join(t("sep.list")) }) }) : null,
      );
    }),
  );
}

// 分頁照 ARIA tabs：←、→ 切換，Home、End 跳到第一個或最後一個。
function renderTabs(memory, revisions, current, onTab) {
  const panel = el("div", { className: "tab-panel", id: "tab-panel", role: "tabpanel", tabindex: "0" });
  const buttons = TABS.map(([name, label]) =>
    el("button", { type: "button", role: "tab", className: "tab", id: `tab-${name}`, "aria-controls": "tab-panel", dataset: { tab: name }, text: t(label) }),
  );
  const show = (name, focus) => {
    for (const button of buttons) {
      const selected = button.dataset.tab === name;
      button.setAttribute("aria-selected", selected ? "true" : "false");
      button.tabIndex = selected ? 0 : -1;
      if (selected && focus) button.focus();
    }
    panel.setAttribute("aria-labelledby", `tab-${name}`);
    if (name === "sources") panel.replaceChildren(...renderSources(memory));
    else if (name === "history") panel.replaceChildren(renderHistory(revisions));
    else panel.replaceChildren(el("div", { className: "md" }, render(parse(memory.content_md))));
    onTab(name);
  };
  const list = el("div", { className: "tabs", role: "tablist", "aria-label": t("detail.pane") }, buttons);
  list.addEventListener("click", (event) => {
    const button = event.target.closest("[role=tab]");
    if (button) show(button.dataset.tab, false);
  });
  list.addEventListener("keydown", (event) => {
    const index = buttons.indexOf(document.activeElement);
    if (index < 0) return;
    const last = buttons.length - 1;
    const next = { ArrowRight: index === last ? 0 : index + 1, ArrowLeft: index === 0 ? last : index - 1, Home: 0, End: last }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    show(buttons[next].dataset.tab, true);
  });
  show(TABS.some(([name]) => name === current) ? current : "content", false);
  return [list, panel];
}

export function renderDetail(memory, revisions, { tab = "content", onTab = () => {} } = {}) {
  return [renderHead(memory), renderInfo(memory), ...renderTabs(memory, revisions, tab, onTab)];
}
