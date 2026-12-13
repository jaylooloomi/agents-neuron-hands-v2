// 頂部：logo、快捷鍵提示、同步狀態、設定與帳號（frontendspec 5.2、13.2）。
import { el, fill } from "./dom.js";
import { t } from "./i18n.js";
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
  // 視窗寬度改變時重新檢查頂部放不放得下（第一次 observe 也會呼叫一次）。
  new ResizeObserver(fitTopbar).observe(document.querySelector(".topbar"));
}

// 頂部放不下時（語言的文字比較長，或同步狀態的文字比較長），同步狀態只留圖示，和窄畫面一樣；
// 狀態文字改放在提示框的第一行（0.3.4）。先拿掉 data-compact 量一次，放不下才加回去。
// 工具版本（0.3.4）：名稱旁顯示 GET /v1/about 的版本，滑鼠移上去說明是工具版本；讀不到時不顯示。
export function renderVersion(about) {
  const box = $("brand-version");
  const version = about && about.version ? String(about.version) : "";
  box.textContent = version;
  box.hidden = !version;
  if (version) box.title = t("top.version", { version });
  else box.removeAttribute("title");
  fitTopbar();
}

export function fitTopbar() {
  const bar = document.querySelector(".topbar");
  delete bar.dataset.compact;
  const label = bar.querySelector(".sync-label");
  if (!label) return;
  if (getComputedStyle(label).display === "none" || overflows(bar)) bar.dataset.compact = "true";
}

function overflows(bar) {
  const box = bar.getBoundingClientRect();
  const style = getComputedStyle(bar);
  const right = box.right - parseFloat(style.paddingRight);
  const left = box.left + parseFloat(style.paddingLeft);
  return [...bar.children].some((child) => {
    const rect = child.getBoundingClientRect();
    if (!rect.width) return false;
    return rect.top < box.top - 0.5 || rect.bottom > box.bottom + 0.5 || rect.left < left - 0.5 || rect.right > right + 0.5;
  });
}

let shown = "";

export function renderSync(view) {
  const key = JSON.stringify(view);
  if (key === shown) return;
  shown = key;
  const box = $("sync");
  box.dataset.tone = view.tone;
  box.dataset.detail = view.detail ? "yes" : "no";
  box.setAttribute("aria-label", view.detail ? t("sync.aria", { label: view.label, detail: view.detail }) : view.label);
  // 提示框的狀態文字（tip-label）只在同步狀態只剩圖示時顯示；沒有詳情時，提示框也只在那時才出現（app.css）。
  fill(
    box,
    icon(view.icon, { size: 20, filled: view.filled, className: view.spin ? "spin" : "" }),
    el("span", { className: "sync-label", text: view.label }),
    el(
      "span",
      { className: "tip", role: "tooltip" },
      el("span", { className: "tip-label", text: view.label }),
      view.detail ? el("span", { text: view.detail }) : null,
    ),
  );
  fitTopbar();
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

// 帳號面板的標題與說明（字典的鍵）。
const HEADS = {
  local: ["account.local", "account.localNote"],
  "no-remote": ["account.noRemote", "account.noRemoteNote"],
  none: ["account.none", "account.noneNote"],
};

// GET /v1/about 的結果 → 頭像與帳號面板。undefined 是還在讀取，null 是讀取失敗。
export function renderAccount(about) {
  const account = describeAccount(about ? about.data_repo : null);
  const slot = $("avatar");
  slot.className = account.initial ? "avatar" : "avatar avatar-empty";
  slot.replaceChildren(...avatar(account, "small").childNodes);
  let title;
  let subtitle;
  if (about === undefined) [title, subtitle] = [t("app.loading"), ""];
  else if (about === null) [title, subtitle] = [t("account.unavailable"), t("account.noService")];
  else if (account.kind === "remote") [title, subtitle] = [account.owner || account.host, t("account.on", { host: account.host })];
  else [title, subtitle] = HEADS[account.kind].map((key) => t(key));
  const rows = [];
  if (about && account.name) rows.push([t("about.dataRepo"), account.name]);
  if (about && account.commitName) rows.push([t("about.committer"), account.commitName]);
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
    el("p", { className: "account-note", text: t("account.note") }),
  );
}
