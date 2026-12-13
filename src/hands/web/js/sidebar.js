// 左側欄：成果庫、已沉澱的對話（第 14 節；0.3.4 起在成果庫下面），以及依類型與依領域瀏覽（frontendspec 5.3）。數字來自 overview，不隨搜尋改變。
import { el } from "./dom.js";
import { icon } from "./icons.js";
import { t } from "./i18n.js";
import { DOMAIN_FALLBACK_ICON, DOMAIN_ICONS, domainLabel, KIND_ORDER, KINDS, UNASSIGNED, UNASSIGNED_ICON, unassignedLabel } from "./labels.js";

// 側欄與領域下拉共用的領域清單：啟用中的領域都列；停用的領域與「未指定」只在有成果（或正被選取）時列出。
export function domainOptions(overview, selected = "") {
  const options = [];
  for (const domain of (overview && overview.by_domain) || []) {
    if (domain.code === null) {
      if (domain.count > 0 || selected === UNASSIGNED) {
        options.push({ value: UNASSIGNED, label: unassignedLabel(), icon: UNASSIGNED_ICON, count: domain.count });
      }
      continue;
    }
    const disabled = Boolean(domain.status) && domain.status !== "active";
    if (disabled && !domain.count && selected !== domain.code) continue;
    const name = domainLabel(domain);
    options.push({
      value: domain.code,
      label: disabled ? t("domain.disabled", { name }) : name,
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
      el("span", { className: "nav-label", title: label, text: label }),
      count === null || count === undefined ? null : el("span", { className: "nav-count", text: count }),
    ),
  );
}

// 看已沉澱的對話時，成果的項目都不標成目前所在；點了就回到成果（再點一次同一項才取消篩選）。
export function renderSidebar({ overview, state, onKind, onDomain }) {
  const memories = state.mode !== "sessions";
  const home = document.getElementById("nav-home");
  if (memories && !state.kind && !state.domain) home.setAttribute("aria-current", "true");
  else home.removeAttribute("aria-current");
  document.getElementById("nav-kinds").replaceChildren(
    ...KIND_ORDER.map((kind) =>
      navItem({
        iconName: KINDS[kind].icon,
        label: KINDS[kind].label,
        count: (overview && overview.by_kind && overview.by_kind[kind]) || 0,
        current: memories && state.kind === kind,
        kind,
        onClick: () => onKind(memories && state.kind === kind ? "" : kind),
      }),
    ),
  );
  document.getElementById("nav-domains").replaceChildren(
    ...domainOptions(overview, state.domain).map((option) =>
      navItem({
        iconName: option.icon,
        label: option.label,
        count: option.count,
        current: memories && state.domain === option.value,
        onClick: () => onDomain(memories && state.domain === option.value ? "" : option.value),
      }),
    ),
  );
}

// 「已沉澱的對話」在「成果庫」下面（0.3.4，使用者要求：原本在側欄最下面，容易漏看）；
// 清單的名稱是「沉澱紀錄」（aria-label）。數字是處理過的對話數（counts.all），還沒讀到時不顯示。
export function renderSessionsNav({ count, current, onClick }) {
  document
    .getElementById("nav-sessions")
    .replaceChildren(navItem({ iconName: "clock", label: t("nav.sessions"), count, current, onClick }));
}

// 側欄寬度（0.3.4，frontendspec 15.5）：拖拉側欄右邊的線調整；按兩下回到預設寬度；聚焦時用左右鍵
// （按住 Shift 一次 40px）、Home（最窄，也就是預設寬度）、End（最寬）。寬度由 layout.js 套用並記住（window.handsLayout），只用在寬版的三欄；
// 抽屜沒有這條線（app.css）。
const RESIZE_STEP = 10;
const RESIZE_BIG_STEP = 40;

export function initSidebarResize() {
  const layout = window.handsLayout;
  const handle = document.getElementById("sidebar-resizer");
  if (!layout) {
    handle.hidden = true;
    return;
  }
  handle.setAttribute("aria-valuemin", String(layout.min));
  handle.setAttribute("aria-valuemax", String(layout.max));
  const show = () => handle.setAttribute("aria-valuenow", String(layout.width()));
  document.addEventListener("hands:layout", show);
  show();

  let drag = null;
  const stop = () => {
    if (!drag) return;
    drag = null;
    delete handle.dataset.dragging;
    delete document.documentElement.dataset.resizing;
    layout.set(layout.width());
  };
  handle.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    event.preventDefault();
    drag = { x: event.clientX, width: layout.width() };
    handle.setPointerCapture(event.pointerId);
    handle.dataset.dragging = "true";
    document.documentElement.dataset.resizing = "true";
  });
  handle.addEventListener("pointermove", (event) => {
    if (drag) layout.set(drag.width + event.clientX - drag.x, { save: false });
  });
  handle.addEventListener("pointerup", stop);
  handle.addEventListener("pointercancel", stop);
  handle.addEventListener("lostpointercapture", stop);
  handle.addEventListener("dblclick", () => layout.reset());
  handle.addEventListener("keydown", (event) => {
    const step = event.shiftKey ? RESIZE_BIG_STEP : RESIZE_STEP;
    const targets = { ArrowLeft: layout.width() - step, ArrowRight: layout.width() + step, Home: layout.min, End: layout.max };
    if (!Object.hasOwn(targets, event.key)) return;
    event.preventDefault();
    layout.set(targets[event.key]);
  });
}

const REVEAL_MARGIN = 12;

// 「已沉澱的對話」在側欄最下面，矮一點的視窗要捲才看得到。進到這一頁（包括重新整理、直接開網址）
// 或打開收起的側欄時，只捲側欄自己的捲動區，讓這一項剛好露出來；不用 scrollIntoView，免得連頁面一起捲。
export function revealSessionsNav() {
  const item = document.querySelector("#nav-sessions .nav-item");
  const sidebar = item && item.closest(".sidebar");
  if (!sidebar) return;
  for (let box = item.parentElement; box && sidebar.contains(box); box = box.parentElement) {
    const overflow = window.getComputedStyle(box).overflowY;
    if ((overflow !== "auto" && overflow !== "scroll") || box.scrollHeight <= box.clientHeight) continue;
    const view = box.getBoundingClientRect();
    const rect = item.getBoundingClientRect();
    if (rect.bottom > view.bottom) box.scrollTop += rect.bottom - view.bottom + REVEAL_MARGIN;
    else if (rect.top < view.top) box.scrollTop -= view.top - rect.top + REVEAL_MARGIN;
    return;
  }
}
