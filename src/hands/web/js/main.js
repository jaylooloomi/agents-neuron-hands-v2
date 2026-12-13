// hands 成果瀏覽：三欄工作台（docs/dev/specs/frontendspec.md，E59、E60、E61、E63、E64）。
// 唯讀：只呼叫 v1 讀取 API、GET /v1/sync 與 GET /v1/about；讀全文用維護讀取，不計任務使用次數。
// 兩種模式共用中欄與右欄：成果（預設）與已沉澱的對話（frontendspec 第 14 節）。網址的 # 決定模式與選取。
import { findMemories, getAbout, getMemory, getOverview, getRevisions, getSession, getSync, listSessions } from "./api.js";
import { renderDetail, renderDetailMessage } from "./detail.js";
import { el } from "./dom.js";
import { closeAccountMenu, initHeader, renderAccount, renderVersion, startSync } from "./header.js";
import { applyStatic, t } from "./i18n.js";
import { hydrateIcons } from "./icons.js";
import { KIND_ORDER, KINDS } from "./labels.js";
import { markSelected, renderCards, renderCount, renderEmpty, renderKindCounts } from "./list.js";
import { createPager } from "./pager.js";
import { initPanels, renderAbout } from "./panels.js";
import {
  markSessionSelected,
  renderSessionCards,
  renderSessionCount,
  renderSessionDetail,
  renderSessionEmpty,
  renderSessionFilter,
} from "./sessions.js";
import { domainOptions, initSidebarResize, renderSessionsNav, renderSidebar, revealSessionsNav } from "./sidebar.js";
import { parseRoute, sessionHash, sessionKey, sessionLabel } from "./text.js";

const $ = (id) => document.getElementById(id);
const WIDE = window.matchMedia("(min-width: 900px)");
const DRAWER = window.matchMedia("(max-width: 1199px)");
const SEARCH_DELAY = 300;

const state = {
  mode: "memories",
  q: "",
  kind: "",
  domain: "",
  includeDisabled: false,
  selected: "",
  tab: "content",
  overview: null,
  detailSeq: 0,
  aboutSeq: 0,
  firstList: true,
  fromList: false,
  clickedCard: "",
  // 窄版：兩種清單各自記住捲到哪裡
  scroll: { memories: 0, sessions: 0 },
  // 已沉澱的對話
  session: null,
  sessionStatus: "",
  sessionCount: null,
  sessionsLoaded: false,
  firstSessions: true,
};

function showBanner(message) {
  $("banner").textContent = message || "";
  $("banner").hidden = !message;
}

function selectedHash() {
  try {
    return decodeURIComponent(window.location.hash.slice(1));
  } catch (error) {
    return "";
  }
}

// ------------------------------------------------------------------ 篩選與側欄

function drawSessionsNav() {
  renderSessionsNav({ count: state.sessionCount, current: state.mode === "sessions", onClick: openSessions });
}

function drawFilters() {
  renderSidebar({ overview: state.overview, state, onKind: (kind) => setKind(kind, true), onDomain: (domain) => setDomain(domain, true) });
  drawSessionsNav();
  $("kind").value = state.kind;
  const domainSelect = $("domain");
  domainSelect.replaceChildren(
    el("option", { value: "", text: t("filter.all") }),
    ...domainOptions(state.overview, state.domain).map((option) => el("option", { value: option.value, text: option.label })),
  );
  domainSelect.value = state.domain;
}

function setKind(kind, fromSidebar = false) {
  leaveSessions();
  state.kind = kind;
  drawFilters();
  if (fromSidebar) setDrawer(false);
  loadList();
}

function setDomain(domain, fromSidebar = false) {
  leaveSessions();
  state.domain = domain;
  drawFilters();
  if (fromSidebar) setDrawer(false);
  loadList();
}

function setSearchBoxes(value, except = null) {
  for (const input of [$("global-q"), $("q")]) {
    if (input !== except) input.value = value;
  }
}

function clearFilters() {
  leaveSessions();
  state.q = "";
  state.kind = "";
  state.domain = "";
  setSearchBoxes("");
  drawFilters();
  setDrawer(false);
  loadList();
}

async function loadOverview() {
  const first = !state.overview;
  try {
    state.overview = await getOverview(state.includeDisabled);
    showBanner("");
  } catch (error) {
    showBanner(error.message);
  }
  drawFilters();
  // 領域要等概覽回來才列出來，「已沉澱的對話」可能被擠到側欄下面，再露出一次。
  if (first && state.overview && state.mode === "sessions") revealSessionsNav();
}

// ------------------------------------------------------------------ 模式

// 兩種清單各自保留（分頁、捲動與選取都不互相蓋掉），切換時只換顯示的那一個。
function setMode(mode) {
  if (state.mode === mode) return;
  state.mode = mode;
  const sessions = mode === "sessions";
  $("app").dataset.mode = mode;
  $("memory-view").hidden = sessions;
  $("session-view").hidden = !sessions;
  $("pane-title").textContent = t(sessions ? "nav.sessions" : "list.title");
  $("list-pane").setAttribute("aria-label", t(sessions ? "nav.sessions" : "list.pane"));
  $("detail-pane").setAttribute("aria-label", t(sessions ? "session.detailPane" : "detail.pane"));
  drawFilters();
  if (sessions) revealSessionsNav();
}

// 網址：#sessions 是對話清單，#sessions/<agent_tool>/<session_id> 是選了對話，其他是成果的 ID。
function route() {
  const target = parseRoute(window.location.hash);
  if (target.mode === "sessions") {
    setMode("sessions");
    if (!state.sessionsLoaded) loadSessions();
    showSession(target.session);
    return;
  }
  setMode("memories");
  showDetail(target.id);
}

// 換網址並新增一筆瀏覽紀錄（上一頁可以回來），再照新網址顯示；網址沒變時只重新顯示。
function go(hash) {
  if (hash !== window.location.hash) window.history.pushState(null, "", hash || window.location.pathname + window.location.search);
  route();
}

// 點側欄的「已沉澱的對話」：寬版回到上次選的那一段，窄版回到清單；每次都重新讀清單，狀態才是最新的。
function openSessions() {
  setDrawer(false);
  state.sessionsLoaded = false;
  go(sessionHash(WIDE.matches ? state.session : null));
}

// 點成果庫、類型、領域，或在搜尋框打字：回到成果。寬版回到上次選的那一筆，窄版回到清單。
function leaveSessions() {
  if (state.mode !== "sessions") return;
  go(WIDE.matches && state.selected ? `#${encodeURIComponent(state.selected)}` : "");
}

// ------------------------------------------------------------------ 成果清單

function listError(message) {
  $("list-error").textContent = message || "";
  $("list-error").hidden = !message;
}

const memoryPager = createPager({
  end: $("list-end"),
  more: $("more"),
  fetchPage: (offset) => findMemories({ q: state.q, kind: state.kind, domain: state.domain, includeDisabled: state.includeDisabled, offset }),
  onStart: () => {
    renderCount(t("app.loading"));
    listError("");
  },
  onPage: (result, append) => {
    renderCount(t("list.count", { count: result.total }));
    renderKindCounts(result.kind_counts, state.kind, (kind) => setKind(state.kind === kind ? "" : kind));
    if (!append && result.no_match) renderEmpty(clearFilters);
    else renderCards(result.items, { append, selected: state.selected });
    if (!append && state.firstList) {
      state.firstList = false;
      autoSelect(result.items);
    }
  },
  onError: (error) => {
    renderCount("");
    renderKindCounts(null);
    $("list").replaceChildren();
    listError(error.message);
  },
});

function loadList() {
  memoryPager.load();
}

// 第一次載入、網址沒有 #ID、而且是寬版時，自動選第一筆，不新增瀏覽紀錄。
function autoSelect(items) {
  if (selectedHash() || !WIDE.matches || !items.length) return;
  window.history.replaceState(null, "", `#${encodeURIComponent(items[0].id)}`);
  showDetail(items[0].id);
}

// 上、下鍵在卡片之間移動（兩種清單都用）。
function moveCardFocus(event) {
  if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
  const cards = [...event.currentTarget.querySelectorAll("a.card")];
  const index = cards.indexOf(document.activeElement);
  if (index < 0) return;
  event.preventDefault();
  const next = index + (event.key === "ArrowDown" ? 1 : -1);
  cards[Math.max(0, Math.min(cards.length - 1, next))].focus();
}

// ------------------------------------------------------------------ 已沉澱的對話的清單

function sessionError(message) {
  $("session-error").textContent = message || "";
  $("session-error").hidden = !message;
}

function setSessionCount(count) {
  state.sessionCount = Number.isFinite(count) ? count : null;
  drawSessionsNav();
}

const sessionPager = createPager({
  end: $("session-end"),
  more: $("session-more"),
  fetchPage: (offset) => listSessions({ status: state.sessionStatus, offset }),
  onStart: () => {
    renderSessionCount(t("app.loading"));
    sessionError("");
  },
  onPage: (result, append) => {
    setSessionCount(result.counts && result.counts.all);
    renderSessionFilter(result.counts, state.sessionStatus);
    renderSessionCount(t("session.count", { count: result.total }));
    if (!append && !result.items.length) renderSessionEmpty({ filtered: Boolean(state.sessionStatus), onClear: () => setSessionStatus("") });
    else renderSessionCards(result.items, { append, selected: sessionKey(state.session) });
    if (!append && state.firstSessions) {
      state.firstSessions = false;
      autoSelectSession(result.items);
    }
  },
  onError: (error) => {
    renderSessionCount("");
    $("session-list").replaceChildren();
    sessionError(error.message);
  },
});

function loadSessions() {
  state.sessionsLoaded = true;
  sessionPager.load();
}

function setSessionStatus(status) {
  state.sessionStatus = status;
  $("session-status").value = status;
  loadSessions();
}

// 第一次讀到對話清單、網址沒有選對話、而且是寬版時，自動選第一段，不新增瀏覽紀錄。
function autoSelectSession(items) {
  if (state.mode !== "sessions" || state.session || !WIDE.matches || !items.length) return;
  window.history.replaceState(null, "", sessionHash(items[0]));
  showSession(items[0]);
}

// 側欄的數字：啟動時讀一次（只要 1 筆，數字在 counts）；之後讀清單時一起更新。讀不到時不顯示數字。
async function loadSessionCount() {
  try {
    const result = await listSessions({ limit: 1 });
    if (!state.sessionsLoaded) setSessionCount(result.counts && result.counts.all);
  } catch (error) {
    // 進到清單時會顯示錯誤。
  }
}

// ------------------------------------------------------------------ 右欄

function setView(view) {
  $("app").dataset.view = view;
}

// 沒有選取：右欄顯示提示。窄版（一欄）回到清單，捲回原本的位置，並把焦點放回剛才那張卡片。
function showList({ list, match, placeholder, title, narrow }) {
  setView("list");
  document.title = title;
  $("detail").replaceChildren(renderDetailMessage(placeholder));
  if (!narrow) return;
  window.scrollTo(0, state.scroll[state.mode]);
  const card = [...list.querySelectorAll("a.card")].find(match);
  if (card) card.focus({ preventScroll: true });
}

// 進詳情：窄版先記住清單捲到哪裡，再捲到頂端。分頁標題先換回這一頁的名稱，讀不到時才不會留著上一筆的標題。
function enterDetail(narrow) {
  if (narrow && $("app").dataset.view === "list") state.scroll[state.mode] = window.scrollY;
  setView("detail");
  document.title = state.mode === "sessions" ? t("app.titleWith", { title: t("nav.sessions") }) : t("app.title");
  if (narrow) window.scrollTo(0, 0);
  $("detail").replaceChildren(renderDetailMessage(t("app.loading")));
}

function detailReady(title) {
  document.title = t("app.titleWith", { title });
  $("detail-pane").scrollTop = 0;
  if (!WIDE.matches) window.scrollTo(0, 0);
}

async function showDetail(id) {
  const seq = ++state.detailSeq;
  const detail = $("detail");
  const previous = state.selected;
  const narrow = !WIDE.matches;
  state.selected = id;
  // 「返回清單」只在這一筆是從清單卡片點進來時用 history.back()；
  // 從相關成果的連結或網址進來的，改成直接回清單，免得退回上一筆詳情。
  state.fromList = Boolean(id) && state.clickedCard === id;
  state.clickedCard = "";
  markSelected(id);
  if (!id) {
    showList({ list: $("list"), match: (card) => card.dataset.id === previous, placeholder: t("detail.placeholder"), title: t("app.title"), narrow });
    return;
  }
  enterDetail(narrow);
  try {
    const [memory, revisions] = await Promise.all([getMemory(id), getRevisions(id)]);
    if (seq !== state.detailSeq) return;
    if (!memory) {
      detail.replaceChildren(renderDetailMessage(t("detail.notFound", { id }), { error: true }));
      return;
    }
    detail.replaceChildren(...renderDetail(memory, revisions, { tab: state.tab, onTab: (tab) => (state.tab = tab) }));
    detailReady(memory.title);
  } catch (error) {
    if (seq !== state.detailSeq) return;
    detail.replaceChildren(renderDetailMessage(error.message, { error: true }));
  }
}

async function showSession(session) {
  const seq = ++state.detailSeq;
  const detail = $("detail");
  const key = sessionKey(session);
  const previous = sessionKey(state.session);
  const narrow = !WIDE.matches;
  state.session = key ? { agent_tool: session.agent_tool, session_id: session.session_id } : null;
  state.fromList = Boolean(key) && state.clickedCard === key;
  state.clickedCard = "";
  markSessionSelected(key);
  if (!key) {
    showList({
      list: $("session-list"),
      match: (card) => card.dataset.key === previous,
      placeholder: t("session.placeholder"),
      title: t("app.titleWith", { title: t("nav.sessions") }),
      narrow,
    });
    return;
  }
  enterDetail(narrow);
  try {
    const found = await getSession(session.agent_tool, session.session_id);
    if (seq !== state.detailSeq) return;
    if (!found || !found.distilled) {
      detail.replaceChildren(renderDetailMessage(t("session.noRecord"), { error: true }));
      return;
    }
    detail.replaceChildren(...renderSessionDetail(found));
    detailReady(sessionLabel(found));
  } catch (error) {
    if (seq !== state.detailSeq) return;
    detail.replaceChildren(renderDetailMessage(error.message, { error: true }));
  }
}

function backToList() {
  if (state.fromList) {
    window.history.back();
    return;
  }
  if (state.mode === "sessions") {
    window.history.replaceState(null, "", "#sessions");
    showSession(null);
    return;
  }
  window.history.replaceState(null, "", window.location.pathname + window.location.search);
  showDetail("");
}

// ------------------------------------------------------------------ 抽屜（寬度未滿 1200px 時的左側欄）

function drawerOpen() {
  return $("app").dataset.drawer === "open";
}

function setDrawer(open) {
  const wasOpen = drawerOpen();
  if (open === wasOpen) return;
  if (open) $("app").dataset.drawer = "open";
  else delete $("app").dataset.drawer;
  $("drawer-toggle").setAttribute("aria-expanded", open ? "true" : "false");
  $("scrim").hidden = !open;
  $("list-pane").inert = open;
  $("detail-pane").inert = open;
  if (open && state.mode === "sessions") {
    // 看已沉澱的對話時，焦點放在目前這一項；側欄正在滑出，不讓瀏覽器自己捲，只捲側欄。
    document.querySelector("#nav-sessions .nav-item").focus({ preventScroll: true });
    revealSessionsNav();
  } else if (open) $("nav-home").focus();
  else if (DRAWER.matches) $("drawer-toggle").focus();
}

// ------------------------------------------------------------------ 這台電腦的 hands（左下角、設定視窗、帳號）

// 啟動時讀一次，打開設定視窗時再讀一次；晚回來的舊結果不蓋掉新的。
async function loadAbout() {
  const seq = ++state.aboutSeq;
  let about = null;
  try {
    about = await getAbout();
  } catch (error) {
    about = null;
  }
  if (seq !== state.aboutSeq) return;
  renderAbout(about);
  renderAccount(about);
  renderVersion(about);
}

// ------------------------------------------------------------------ 事件與啟動

function bindEvents() {
  let timer = 0;
  for (const input of [$("global-q"), $("q")]) {
    input.addEventListener("input", () => {
      leaveSessions();
      setSearchBoxes(input.value, input);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        const q = input.value.trim();
        if (q === state.q) return;
        state.q = q;
        loadList();
      }, SEARCH_DELAY);
    });
    input.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || !input.value) return;
      event.preventDefault();
      event.stopPropagation();
      window.clearTimeout(timer);
      setSearchBoxes("");
      if (state.q) {
        state.q = "";
        loadList();
      }
    });
  }
  $("kind").addEventListener("change", () => setKind($("kind").value));
  $("domain").addEventListener("change", () => setDomain($("domain").value));
  $("nav-home").addEventListener("click", clearFilters);
  $("include-disabled").addEventListener("change", () => {
    state.includeDisabled = $("include-disabled").checked;
    loadOverview();
    loadList();
  });
  $("session-status").addEventListener("change", () => setSessionStatus($("session-status").value));
  for (const list of [$("list"), $("session-list")]) {
    list.addEventListener("keydown", moveCardFocus);
    list.addEventListener("click", (event) => {
      const card = event.target.closest("a.card");
      if (card) state.clickedCard = card.dataset.id || card.dataset.key;
    });
  }
  $("back").addEventListener("click", backToList);
  $("drawer-toggle").addEventListener("click", () => setDrawer(!drawerOpen()));
  $("scrim").addEventListener("click", () => setDrawer(false));
  // Esc：視窗自己會關（<dialog>）；沒有視窗時先收帳號面板，再關抽屜。
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
    if (closeAccountMenu({ focus: true })) return;
    if (drawerOpen()) setDrawer(false);
  });
  DRAWER.addEventListener("change", () => {
    if (!DRAWER.matches) setDrawer(false);
  });
  window.addEventListener("hashchange", route);
}

function start() {
  // 頁面上寫死的是繁體中文，先換成目前的語言（frontendspec 第 15 節）。
  applyStatic(document);
  hydrateIcons(document.body);
  const panels = initPanels({ onOpenSettings: loadAbout });
  initHeader({
    onShortcut: () => {
      setDrawer(false);
      $("global-q").focus();
      $("global-q").select();
    },
    onSettings: panels.openSettings,
  });
  $("kind").append(...KIND_ORDER.map((kind) => el("option", { value: kind, text: KINDS[kind].label })));
  initSidebarResize();
  bindEvents();
  drawFilters();
  loadOverview();
  loadList();
  startSync(getSync);
  loadAbout();
  route();
  if (!state.sessionsLoaded) loadSessionCount();
  // 文字都換好了才顯示頁面（lang.js 在不是繁體中文時先藏起來）。
  document.documentElement.removeAttribute("data-i18n-pending");
}

start();
