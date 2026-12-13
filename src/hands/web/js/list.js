// 中欄：結果數、四色的類型數字、卡片（frontendspec 5.4）。
import { el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { domainLabel, KIND_ORDER, KINDS } from "./labels.js";

export function kindBadge(kind) {
  const info = KINDS[kind] || { label: kind, icon: "tag" };
  return el("span", { className: "badge badge-kind", dataset: { kind } }, icon(info.icon, { size: 16 }), info.label);
}

export function domainBadge(domain) {
  return el("span", { className: domain ? "badge badge-domain" : "badge badge-domain badge-unassigned", text: domainLabel(domain) });
}

export function renderCount(text) {
  document.getElementById("result-count").textContent = text;
}

// 數字來自 find 的 kind_counts：同樣的搜尋條件，但不套用類型（E61）。
export function renderKindCounts(counts, selectedKind, onKind) {
  const box = document.getElementById("kind-counts");
  if (!counts) {
    box.replaceChildren();
    return;
  }
  box.replaceChildren(
    ...KIND_ORDER.map((kind) => {
      const count = counts[kind] || 0;
      return el(
        "button",
        {
          type: "button",
          className: "kind-count",
          dataset: count ? { kind } : { kind, empty: "true" },
          "aria-pressed": selectedKind === kind ? "true" : "false",
          "aria-label": t("list.kindCount", { kind: KINDS[kind].label, count }),
          onClick: () => onKind(kind),
        },
        `${KINDS[kind].short} `,
        el("b", { text: count }),
      );
    }),
  );
}

function card(item, selectedId) {
  return el(
    "li",
    null,
    el(
      "a",
      {
        className: "card",
        href: `#${encodeURIComponent(item.id)}`,
        dataset: { id: item.id },
        "aria-current": item.id === selectedId ? "true" : null,
      },
      el(
        "span",
        { className: "badges" },
        kindBadge(item.kind),
        domainBadge(item.domain),
        item.status === "disabled" ? el("span", { className: "badge badge-off", text: t("status.disabled") }) : null,
      ),
      el("span", { className: "card-title", title: item.title, text: item.title }),
      el("span", { className: "card-summary", text: item.summary }),
      icon("chevron-right", { size: 20, className: "card-chevron" }),
    ),
  );
}

export function renderCards(items, { append = false, selected = "" } = {}) {
  const list = document.getElementById("list");
  const nodes = items.map((item) => card(item, selected));
  if (append) list.append(...nodes);
  else list.replaceChildren(...nodes);
}

export function markSelected(id) {
  for (const link of document.querySelectorAll("#list a.card")) {
    if (link.dataset.id === id) link.setAttribute("aria-current", "true");
    else link.removeAttribute("aria-current");
  }
}

export function renderEmpty(onClear) {
  document.getElementById("list").replaceChildren(
    el(
      "li",
      { className: "empty" },
      el("p", { text: t("list.empty") }),
      el("button", { type: "button", className: "link-button", text: t("list.clear"), onClick: onClear }),
    ),
  );
}
