// 左側欄：成果庫、依類型與依領域瀏覽（frontendspec 5.3）。數字來自 overview，不隨搜尋改變。
import { el } from "./dom.js";
import { icon } from "./icons.js";
import { DOMAIN_FALLBACK_ICON, DOMAIN_ICONS, KIND_ORDER, KINDS, UNASSIGNED, UNASSIGNED_ICON, UNASSIGNED_LABEL } from "./labels.js";

// 側欄與領域下拉共用的領域清單：啟用中的領域都列；停用的領域與「未指定」只在有成果（或正被選取）時列出。
export function domainOptions(overview, selected = "") {
  const options = [];
  for (const domain of (overview && overview.by_domain) || []) {
    if (domain.code === null) {
      if (domain.count > 0 || selected === UNASSIGNED) {
        options.push({ value: UNASSIGNED, label: UNASSIGNED_LABEL, icon: UNASSIGNED_ICON, count: domain.count });
      }
      continue;
    }
    const disabled = Boolean(domain.status) && domain.status !== "active";
    if (disabled && !domain.count && selected !== domain.code) continue;
    const name = domain.name || domain.code;
    options.push({
      value: domain.code,
      label: disabled ? `${name}（已停用）` : name,
      icon: DOMAIN_ICONS[domain.code] || DOMAIN_FALLBACK_ICON,
      count: domain.count,
    });
  }
  return options;
}

function navItem({ iconName, label, count, current, kind, onClick }) {
  return el(
    "li",
    null,
    el(
      "button",
      { type: "button", className: "nav-item", "aria-current": current ? "true" : null, dataset: kind ? { kind } : undefined, onClick },
      icon(iconName, { size: 22, className: "nav-icon" }),
      el("span", { className: "nav-label", text: label }),
      el("span", { className: "nav-count", text: count }),
    ),
  );
}

export function renderSidebar({ overview, state, onKind, onDomain }) {
  const home = document.getElementById("nav-home");
  if (!state.kind && !state.domain) home.setAttribute("aria-current", "true");
  else home.removeAttribute("aria-current");
  document.getElementById("nav-kinds").replaceChildren(
    ...KIND_ORDER.map((kind) =>
      navItem({
        iconName: KINDS[kind].icon,
        label: KINDS[kind].label,
        count: (overview && overview.by_kind && overview.by_kind[kind]) || 0,
        current: state.kind === kind,
        kind,
        onClick: () => onKind(state.kind === kind ? "" : kind),
      }),
    ),
  );
  document.getElementById("nav-domains").replaceChildren(
    ...domainOptions(overview, state.domain).map((option) =>
      navItem({
        iconName: option.icon,
        label: option.label,
        count: option.count,
        current: state.domain === option.value,
        onClick: () => onDomain(state.domain === option.value ? "" : option.value),
      }),
    ),
  );
}
