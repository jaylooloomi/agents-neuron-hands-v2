// 頂部：logo、快捷鍵提示、同步狀態、設定與帳號（frontendspec 5.2、13.2）。
import { el, fill } from "./dom.js";
import { icon, logo } from "./icons.js";
import { describeAccount, describeSync, shortcutLabel } from "./text.js";

const SYNC_INTERVAL = 60_000;
const $ = (id) => document.getElementById(id);

export function initHeader({ onShortcut, onSettings }) {
  $("brand-logo").replaceChildren(logo(32));
  $("shortcut").textContent = shortcutLabel(navigator);
  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === "k") {
      event.preventDefault();
      onShortcut();
    }
  });
  $("settings-top").addEventListener("click", () => {
    closeAccountMenu();
    onSettings();
  });
  $("account-button").addEventListener("click", () => setAccountMenu($("account-menu").hidden));
  // 點帳號面板以外的地方就收起。
  document.addEventListener("click", (event) => {
    if (!$("account-menu").hidden && !$("account").contains(event.target)) closeAccountMenu();
  });
  renderAccount(undefined);
}

let shown = "";

export function renderSync(view) {
  const key = JSON.stringify(view);
  if (key === shown) return;
  shown = key;
  const box = $("sync");
  box.dataset.tone = view.tone;
  box.setAttribute("aria-label", view.detail ? `${view.label}。${view.detail}` : view.label);
  fill(
    box,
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

// ------------------------------------------------------------------ 帳號（只能看，hands 沒有登入）

function setAccountMenu(open) {
  $("account-menu").hidden = !open;
  $("account-button").setAttribute("aria-expanded", open ? "true" : "false");
}

// 收起帳號面板；原本是打開的就回傳 true（Esc 用：先收面板，再關抽屜）。
export function closeAccountMenu({ focus = false } = {}) {
  if ($("account-menu").hidden) return false;
  setAccountMenu(false);
  if (focus) $("account-button").focus();
  return true;
}

function avatar(account, size) {
  const node = el("span", { className: size === "large" ? "avatar avatar-large" : "avatar", "aria-hidden": "true" });
  if (account.initial) node.textContent = account.initial;
  else node.append(icon("user", { size: size === "large" ? 22 : 18 }));
  return node;
}

const HEADS = {
  local: ["本機遠端", "資料專案的遠端在這台電腦上"],
  "no-remote": ["沒有遠端", "資料專案沒有設定 origin，快照只提交到這台電腦"],
  none: ["沒有資料專案", "沒有設定資料專案，成果只存在這台電腦"],
};

// GET /v1/about 的結果 → 頭像與帳號面板。undefined 是還在讀取，null 是讀取失敗。
export function renderAccount(about) {
  const account = describeAccount(about ? about.data_repo : null);
  const slot = $("avatar");
  slot.className = account.initial ? "avatar" : "avatar avatar-empty";
  slot.replaceChildren(...avatar(account, "small").childNodes);
  let title;
  let subtitle;
  if (about === undefined) [title, subtitle] = ["讀取中…", ""];
  else if (about === null) [title, subtitle] = ["無法取得帳號資訊", "hands 服務沒有回應"];
  else if (account.kind === "remote") [title, subtitle] = [account.owner || account.host, `${account.host} 的帳號`];
  else [title, subtitle] = HEADS[account.kind];
  const rows = [];
  if (about && account.name) rows.push(["資料專案", account.name]);
  if (about && account.commitName) rows.push(["快照提交者", account.commitName]);
  fill(
    $("account-menu"),
    el(
      "div",
      { className: "account-head" },
      avatar(account, "large"),
      el("div", { className: "account-who" }, el("strong", { text: title }), subtitle ? el("span", { text: subtitle }) : null),
    ),
    rows.length
      ? el(
          "dl",
          { className: "account-list" },
          rows.map(([label, value]) => el("div", { className: "account-row" }, el("dt", { text: label }), el("dd", { text: value }))),
        )
      : null,
    el("p", { className: "account-note", text: "hands 沒有登入；這裡顯示資料專案同步到哪裡。" }),
  );
}
