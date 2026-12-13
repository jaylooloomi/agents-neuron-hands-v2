// hands 成果瀏覽：三欄工作台（docs/dev/specs/frontendspec.md，E59、E60、E61、E63）。
// 唯讀：只呼叫 v1 讀取 API、GET /v1/sync 與 GET /v1/about；讀全文用維護讀取，不計任務使用次數。
import { findMemories, getAbout, getMemory, getOverview, getRevisions, getSync } from "./api.js";
import { renderDetail, renderDetailMessage } from "./detail.js";
import { el } from "./dom.js";
import { closeAccountMenu, initHeader, renderAccount, startSync } from "./header.js";
import { hydrateIcons } from "./icons.js";
import { KIND_ORDER, KINDS } from "./labels.js";
import { markSelected, renderCards, renderCount, renderEmpty, renderKindCounts } from "./list.js";
import { initPanels, renderAbout } from "./panels.js";
import { domainOptions, renderSidebar } from "./sidebar.js";

const $ = (id) => document.getElementById(id);
const WIDE = window.matchMedia("(min-width: 900px)");
const DRAWER = window.matchMedia("(max-width: 1199px)");
const PLACEHOLDER = "點一筆成果，查看全文、來源與版本歷史。";
const TITLE = "hands 成果瀏覽";
const SEARCH_DELAY = 300;

const state = {
  q: "",
  kind: "",
  domain: "",
  includeDisabled: false,
  selected: "",
  tab: "content",
  overview: null,
  next: null,
  listSeq: 0,
  detailSeq: 0,
  aboutSeq: 0,
  loadingMore: false,
  firstList: true,
  fromList: false,
  clickedCard: "",
  listScroll: 0,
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

// ------------------------------------------------------------------ 篩選

function drawFilters() {
  renderSidebar({ overview: state.overview, state, onKind: (kind) => setKind(kind, true), onDomain: (domain) => setDomain(domain, true) });
  $("kind").value = state.kind;
  const domainSelect = $("domain");
  domainSelect.replaceChildren(
    el("option", { value: "", text: "全部" }),
    ...domainOptions(state.overview, state.domain).map((option) => el("option", { value: option.value, text: option.label })),
  );
  domainSelect.value = state.domain;
}

function setKind(kind, fromSidebar = false) {
  state.kind = kind;
  drawFilters();
  if (fromSidebar) setDrawer(false);
  loadList();
}

function setDomain(domain, fromSidebar = false) {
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
  state.q = "";
  state.kind = "";
  state.domain = "";
  setSearchBoxes("");
  drawFilters();
  setDrawer(false);
  loadList();
}

async function loadOverview() {
  try {
    state.overview = await getOverview(state.includeDisabled);
    showBanner("");
  } catch (error) {
    showBanner(error.message);
  }
  drawFilters();
}

// ------------------------------------------------------------------ 清單

const listEnd = $("list-end");
const endObserver = new IntersectionObserver((entries) => {
  if (entries.some((entry) => entry.isIntersecting)) loadList(true);
}, { rootMargin: "240px" });

function watchListEnd() {
  // 重新觀察會立刻回報一次目前的狀態：清單很短、底部仍在畫面內時，會接著載入下一頁。
  endObserver.unobserve(listEnd);
  if (state.next !== null) endObserver.observe(listEnd);
}

function listError(message) {
  $("list-error").textContent = message || "";
  $("list-error").hidden = !message;
}

async function loadList(append = false) {
  if (append && (state.next === null || state.loadingMore)) return;
  if (!append) {
    // 換條件時先停掉自動載入：舊清單的下一頁位置不能用在新條件上，等新的第一頁回來再接著看底部。
    // 舊條件還在路上的下一頁會因為序號不同被丟掉，不能讓它擋住新條件的載入。
    endObserver.unobserve(listEnd);
    state.next = null;
    state.loadingMore = false;
  }
  const seq = append ? state.listSeq : ++state.listSeq;
  const offset = append ? state.next : 0;
  $("more").hidden = true;
  if (append) {
    state.loadingMore = true;
  } else {
    renderCount("讀取中…");
    listError("");
  }
  try {
    const result = await findMemories({ q: state.q, kind: state.kind, domain: state.domain, includeDisabled: state.includeDisabled, offset });
    if (seq !== state.listSeq) return;
    state.next = result.next_offset ?? null;
    renderCount(`共 ${result.total} 筆結果`);
    renderKindCounts(result.kind_counts, state.kind, (kind) => setKind(state.kind === kind ? "" : kind));
    if (!append && result.no_match) renderEmpty(clearFilters);
    else renderCards(result.items, { append, selected: state.selected });
    if (!append && state.firstList) {
      state.firstList = false;
      autoSelect(result.items);
    }
  } catch (error) {
    if (seq !== state.listSeq) return;
    if (append) {
      // 載入下一頁失敗：停掉自動載入，改由「載入更多」重試；不然底部還在畫面內時會不停重送。
      endObserver.unobserve(listEnd);
      $("more").hidden = false;
      return;
    }
    state.next = null;
    renderCount("");
    renderKindCounts(null);
    $("list").replaceChildren();
    listError(error.message);
  } finally {
    // 舊條件的下一頁晚回來時，不能清掉新條件正在載入的標記，否則同一頁會被要兩次。
    if (append && seq === state.listSeq) state.loadingMore = false;
  }
  if (seq === state.listSeq) watchListEnd();
}

// 第一次載入、網址沒有 #ID、而且是寬版時，自動選第一筆，不新增瀏覽紀錄。
function autoSelect(items) {
  if (selectedHash() || !WIDE.matches || !items.length) return;
  window.history.replaceState(null, "", `#${encodeURIComponent(items[0].id)}`);
  showDetail(items[0].id);
}

function moveCardFocus(event) {
  if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
  const cards = [...$("list").querySelectorAll("a.card")];
  const index = cards.indexOf(document.activeElement);
  if (index < 0) return;
  event.preventDefault();
  const next = index + (event.key === "ArrowDown" ? 1 : -1);
  cards[Math.max(0, Math.min(cards.length - 1, next))].focus();
}

// ------------------------------------------------------------------ 詳情

function setView(view) {
  $("app").dataset.view = view;
}

// 窄版（一欄）：進詳情前記住清單捲到哪裡，返回時捲回去，並把焦點放回剛才那張卡片。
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
    setView("list");
    document.title = TITLE;
    detail.replaceChildren(renderDetailMessage(PLACEHOLDER));
    if (narrow) {
      window.scrollTo(0, state.listScroll);
      const card = [...$("list").querySelectorAll("a.card")].find((link) => link.dataset.id === previous);
      if (card) card.focus({ preventScroll: true });
    }
    return;
  }
  if (narrow && $("app").dataset.view === "list") state.listScroll = window.scrollY;
  setView("detail");
  if (narrow) window.scrollTo(0, 0);
  detail.replaceChildren(renderDetailMessage("讀取中…"));
  try {
    const [memory, revisions] = await Promise.all([getMemory(id), getRevisions(id)]);
    if (seq !== state.detailSeq) return;
    if (!memory) {
      detail.replaceChildren(renderDetailMessage(`找不到成果 ${id}。`, { error: true }));
      return;
    }
    detail.replaceChildren(...renderDetail(memory, revisions, { tab: state.tab, onTab: (tab) => (state.tab = tab) }));
    document.title = `${memory.title}｜${TITLE}`;
    $("detail-pane").scrollTop = 0;
    if (!WIDE.matches) window.scrollTo(0, 0);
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
  if (open) $("nav-home").focus();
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
}

// ------------------------------------------------------------------ 事件與啟動

function bindEvents() {
  let timer = 0;
  for (const input of [$("global-q"), $("q")]) {
    input.addEventListener("input", () => {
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
  $("more").addEventListener("click", () => loadList(true));
  $("list").addEventListener("keydown", moveCardFocus);
  $("list").addEventListener("click", (event) => {
    const card = event.target.closest("a.card");
    if (card) state.clickedCard = card.dataset.id;
  });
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
  window.addEventListener("hashchange", () => showDetail(selectedHash()));
}

function start() {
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
  bindEvents();
  drawFilters();
  loadOverview();
  loadList();
  startSync(getSync);
  loadAbout();
  showDetail(selectedHash());
}

start();
