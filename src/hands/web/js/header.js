// 頂部：logo、快捷鍵提示與同步狀態（frontendspec 5.2）。
import { el } from "./dom.js";
import { icon, logo } from "./icons.js";
import { describeSync, shortcutLabel } from "./text.js";

const SYNC_INTERVAL = 60_000;

export function initHeader({ onShortcut }) {
  document.getElementById("brand-logo").replaceChildren(logo(32));
  document.getElementById("shortcut").textContent = shortcutLabel(navigator);
  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === "k") {
      event.preventDefault();
      onShortcut();
    }
  });
}

let shown = "";

export function renderSync(view) {
  const key = JSON.stringify(view);
  if (key === shown) return;
  shown = key;
  const box = document.getElementById("sync");
  box.dataset.tone = view.tone;
  box.setAttribute("aria-label", view.detail ? `${view.label}。${view.detail}` : view.label);
  box.replaceChildren(
    icon(view.icon, { size: 20, filled: view.filled, className: view.spin ? "spin" : "" }),
    el("span", { className: "sync-label", text: view.label }),
    view.detail ? el("span", { className: "tip", role: "tooltip", text: view.detail }) : null,
  );
}

// 載入時、頁面在前景時每 60 秒、切回這個分頁時各讀一次。
export function startSync(load) {
  let busy = false;
  const refresh = async () => {
    if (busy) return;
    busy = true;
    try {
      renderSync(describeSync(await load()));
    } catch (error) {
      renderSync(describeSync(null));
    } finally {
      busy = false;
    }
  };
  refresh();
  window.setInterval(() => {
    if (document.visibilityState === "visible") refresh();
  }, SYNC_INTERVAL);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") refresh();
  });
}
