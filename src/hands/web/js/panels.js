// 左下角（介面語言、深淺色、設定、說明、本機儲存）與設定、說明視窗（frontendspec 13.3–13.5、第 15 節）。
// 深淺色的選擇由 theme.js（<head> 裡的一般 script）放在 window.handsTheme，介面語言由 lang.js 放在 window.handsLang，
// 這裡只讀寫它們；只能看，不呼叫任何寫入。
import { el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { describeAccount, describeStorage, formatBytes, themeToggleView } from "./text.js";

const $ = (id) => document.getElementById(id);

// theme.js 沒有載入時的退路：直接改 <html> 的 data-theme，只在這一頁有效。
const fallbackTheme = {
  choice: () => "system",
  resolved: () => (document.documentElement.dataset.theme === "dark" ? "dark" : "light"),
  set: (next) => {
    document.documentElement.dataset.theme = next === "dark" ? "dark" : "light";
    document.dispatchEvent(new CustomEvent("hands:theme"));
  },
};
const theme = () => window.handsTheme || fallbackTheme;

function renderTheme() {
  const view = themeToggleView(theme().resolved());
  const button = $("theme-toggle");
  $("theme-icon").replaceChildren(icon(view.icon, { size: 18 }));
  $("theme-label").textContent = view.label;
  button.setAttribute("aria-label", view.action);
  button.title = view.action;
  for (const radio of document.querySelectorAll('input[name="theme-choice"]')) {
    radio.checked = radio.value === theme().choice();
  }
}

function bindDialog(dialog) {
  for (const button of dialog.querySelectorAll("[data-close]")) button.addEventListener("click", () => dialog.close());
  // 點視窗外面（背景）就關閉：視窗內容都在 .dialog-body 裡，點到 <dialog> 本身就是點在外面。
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
}

function openDialog(dialog) {
  if (!dialog.open) dialog.showModal();
}

// 介面語言：兩個選單都顯示目前的語言；改了就記住，重新載入這一頁（網址的 # 不變，選取還在）。
// 從設定視窗改的，載入後再打開設定視窗。lang.js 沒有載入時選單停用。
const REOPEN = "hands.reopen";

function session(action) {
  try {
    return action(window.sessionStorage);
  } catch (error) {
    return null;
  }
}

function initLanguage(openSettings) {
  const lang = window.handsLang;
  for (const id of ["ui-lang", "settings-lang"]) {
    const select = $(id);
    if (!lang) {
      select.disabled = true;
      continue;
    }
    select.value = lang.resolved();
    select.addEventListener("change", () => {
      if (select.value === lang.resolved()) return;
      lang.set(select.value);
      if (id === "settings-lang") session((storage) => storage.setItem(REOPEN, "settings"));
      window.location.reload();
    });
  }
  const reopen = session((storage) => {
    const value = storage.getItem(REOPEN);
    storage.removeItem(REOPEN);
    return value;
  });
  if (reopen === "settings") openSettings();
}

export function initPanels({ onOpenSettings }) {
  const settings = $("settings-dialog");
  const help = $("help-dialog");
  bindDialog(settings);
  bindDialog(help);

  $("theme-toggle").addEventListener("click", () => theme().set(themeToggleView(theme().resolved()).next));
  for (const radio of document.querySelectorAll('input[name="theme-choice"]')) {
    radio.addEventListener("change", () => {
      if (radio.checked) theme().set(radio.value);
    });
  }
  document.addEventListener("hands:theme", renderTheme);
  renderTheme();

  const openSettings = () => {
    renderTheme();
    openDialog(settings);
    onOpenSettings();
  };
  $("settings-side").addEventListener("click", openSettings);
  $("help-side").addEventListener("click", () => openDialog(help));
  initLanguage(openSettings);
  return { openSettings };
}

function renderStorage(about) {
  const view = describeStorage(about ? about.storage : null);
  const meter = $("storage-meter");
  $("storage-value").textContent = view ? view.label : t("storage.unavailable");
  $("storage-tip").textContent = view ? view.detail : t("storage.unavailableTip");
  meter.value = view ? view.ratio : 0;
  meter.hidden = !view;
  if (view) meter.setAttribute("aria-valuetext", t("storage.meterText", { percent: view.percent }));
}

function remoteText(dataRepo) {
  const account = describeAccount(dataRepo);
  if (account.kind === "none") return t("about.noDataRepo");
  if (account.kind === "no-remote") return t("about.noRemote");
  if (account.kind === "local") return t("about.localRemote", { name: account.name || t("about.remote") });
  return [account.host, account.owner, account.name].filter(Boolean).join("/");
}

function aboutRows(about) {
  const repo = about.data_repo;
  const storage = describeStorage(about.storage);
  return [
    [t("about.version"), about.version],
    [t("about.dataVersion"), about.data_version],
    [t("about.url"), window.location.origin],
    [t("about.home"), about.home || t("storage.unavailable")],
    [t("about.dataRepo"), repo ? repo.path : t("about.notSet")],
    [t("about.remote"), remoteText(repo)],
    [t("about.branch"), repo ? repo.branch : ""],
    [t("about.committer"), repo && repo.commit_name ? repo.commit_name : ""],
    [
      t("storage.title"),
      storage
        ? t("about.storageValue", {
            home: formatBytes(about.storage.home_bytes),
            free: formatBytes(about.storage.disk_free_bytes),
            percent: storage.percent,
          })
        : t("storage.unavailable"),
    ],
  ].filter(([, value]) => value !== "" && value !== null && value !== undefined);
}

// GET /v1/about 的結果（失敗時是 null）→ 左下角本機儲存與設定視窗的資訊。
export function renderAbout(about) {
  renderStorage(about);
  const list = $("about-list");
  if (!about) {
    list.replaceChildren(el("div", { className: "about-row" }, el("dt", { text: t("detail.status") }), el("dd", { text: t("about.noService") })));
    return;
  }
  list.replaceChildren(
    ...aboutRows(about).map(([label, value]) =>
      el("div", { className: "about-row" }, el("dt", { text: label }), el("dd", { text: String(value) })),
    ),
  );
}
