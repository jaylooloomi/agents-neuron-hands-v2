// 左下角（介面語言、深淺色、設定、說明、本機儲存）與設定、說明視窗（frontendspec 13.3–13.5）。
// 深淺色的選擇由 theme.js（<head> 裡的一般 script）放在 window.handsTheme，這裡只讀寫它；只能看，不呼叫任何寫入。
import { el } from "./dom.js";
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
  return { openSettings };
}

function renderStorage(about) {
  const view = describeStorage(about ? about.storage : null);
  const meter = $("storage-meter");
  $("storage-value").textContent = view ? view.label : "無法取得";
  $("storage-tip").textContent = view ? view.detail : "無法取得工作目錄與磁碟的容量。";
  meter.value = view ? view.ratio : 0;
  meter.hidden = !view;
  if (view) meter.setAttribute("aria-valuetext", `磁碟已用 ${view.percent}%`);
}

function remoteText(dataRepo) {
  const account = describeAccount(dataRepo);
  if (account.kind === "none") return "沒有設定資料專案";
  if (account.kind === "no-remote") return "沒有設定遠端";
  if (account.kind === "local") return `這台電腦上的 ${account.name || "遠端"}`;
  return [account.host, account.owner, account.name].filter(Boolean).join("/");
}

function aboutRows(about) {
  const repo = about.data_repo;
  const storage = describeStorage(about.storage);
  return [
    ["工具版本", about.version],
    ["資料版本", about.data_version],
    ["服務網址", window.location.origin],
    ["工作目錄", about.home || "無法取得"],
    ["資料專案", repo ? repo.path : "沒有設定"],
    ["遠端", remoteText(repo)],
    ["分支", repo ? repo.branch : ""],
    ["快照提交者", repo && repo.commit_name ? repo.commit_name : ""],
    ["本機儲存", storage ? `${formatBytes(about.storage.home_bytes)}（不含執行環境）；磁碟可用 ${formatBytes(about.storage.disk_free_bytes)}，已用 ${storage.percent}%` : "無法取得"],
  ].filter(([, value]) => value !== "" && value !== null && value !== undefined);
}

// GET /v1/about 的結果（失敗時是 null）→ 左下角本機儲存與設定視窗的資訊。
export function renderAbout(about) {
  renderStorage(about);
  const list = $("about-list");
  if (!about) {
    list.replaceChildren(el("div", { className: "about-row" }, el("dt", { text: "狀態" }), el("dd", { text: "無法取得：hands 服務沒有回應。" })));
    return;
  }
  list.replaceChildren(
    ...aboutRows(about).map(([label, value]) =>
      el("div", { className: "about-row" }, el("dt", { text: label }), el("dd", { text: String(value) })),
    ),
  );
}
