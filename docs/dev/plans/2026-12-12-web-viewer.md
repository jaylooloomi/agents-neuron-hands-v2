# 唯讀網頁畫面：實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**目標：** 由 hands 本機服務提供唯讀網頁畫面，讓使用者用瀏覽器快速看到已沉澱的成果；用 `hands ui` 開啟。

**架構：**
- 服務新增三個固定路由：`/`、`/ui/app.js`、`/ui/app.css`。檔案放在 `src/hands/web/`，以套件資源讀取，回應加上 CSP 等安全標頭。
- 頁面是純 HTML、CSS、JS，只呼叫既有的 v1 讀取 API：overview、find、get（maintenance）與 revisions。
- 所有資料都用 textContent 顯示。業務規則仍只在 core。

**技術：** FastAPI（既有）、原生 JavaScript（不需要建置工具，也不用外部套件）、pytest 與 FastAPI TestClient。

設計：[../specs/2026-12-12-web-viewer-design.md](../specs/2026-12-12-web-viewer-design.md)

## 慣例

- 在 `D:/git/cc/agents-neuron-hands-v2` 的 `feature/hands-v2` 分支工作。每個任務完成後提交，不推送。
- Bash 是 Git Bash，先設 `export PYTHONIOENCODING=utf-8`。
- 測試指令是 `.venv/Scripts/python.exe -m pytest -q`，全部跑完約 90 秒。
- 檔案一律用 UTF-8 與 LF。
- 提交訊息用繁體中文，最後一行是 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。
- **repo 是公開的**：提交前用本機的私人詞清單掃描新增的行。清單涵蓋 email、使用者與公司名稱、本機使用者路徑和私人專案名稱，只放在本機，不放進 repo。新增的行也不得出現成果標題或內容。

## 檔案

| 檔案 | 動作 | 職責 |
|---|---|---|
| `src/hands/web/__init__.py` | 新增 | 讓 `hands.web` 成為可讀取資源的套件 |
| `src/hands/web/index.html` | 新增 | 頁面骨架 |
| `src/hands/web/app.css` | 新增 | 版面與深淺色 |
| `src/hands/web/app.js` | 新增 | 讀取 API 並顯示；簡單的 Markdown 排版 |
| `src/hands/api/web.py` | 新增 | 三個路由與安全標頭 |
| `src/hands/api/app.py` | 修改 | 在 `create_app` 註冊網頁路由 |
| `src/hands/cli/main.py` | 修改 | `hands ui` 指令 |
| `pyproject.toml`、`src/hands/__init__.py` | 修改 | 版本 0.2.6；package-data 加入 `hands.web` |
| `skills/mainagent/load/SKILL.md` | 修改 | 「打開 hands 畫面」的說法與做法 |
| `tests/test_web_ui.py` | 新增 | 網頁與指令的測試（15 項） |
| README、operations、api-contract、engineering-decisions、risks、PROGRESS、evidence | 修改或新增 | 文件與證據 |

---

### Task 1：網頁檔與服務路由

**Files:**
- Create: `src/hands/web/__init__.py`、`src/hands/web/index.html`、`src/hands/web/app.css`、`src/hands/web/app.js`、`src/hands/api/web.py`
- Modify: `src/hands/api/app.py`（docstring、import、`create_app` 結尾）、`pyproject.toml`（package-data）
- Test: `tests/test_web_ui.py`

- [ ] **Step 1：寫會失敗的測試**

建立 `tests/test_web_ui.py`：

```python
"""唯讀網頁畫面（E59）：靜態檔、安全標頭、Host 限制、只用維護讀取，以及 hands ui 指令。"""

from __future__ import annotations

import json
import urllib.request

import pytest
from fastapi.testclient import TestClient

from hands.api.app import create_app
from hands.cli import main as cli
from hands.cli import service
from hands.config import default_config, write_config
from hands.paths import HomeLayout
from hands.storage import schema

ASSETS = [("/", "text/html"), ("/ui/app.js", "text/javascript"), ("/ui/app.css", "text/css")]


@pytest.fixture
def client(core):
    with TestClient(create_app(core), base_url="http://127.0.0.1") as test_client:
        yield test_client


@pytest.fixture
def home(tmp_path):
    layout = HomeLayout(tmp_path / "ui-home")
    layout.ensure_dirs()
    schema.initialize(layout.db_path)
    config = default_config()
    config["service"]["port"] = 0
    config["sync"]["enabled"] = False
    write_config(layout, config)
    yield layout
    service.stop(layout, force=True)


@pytest.mark.parametrize("path, media_type", ASSETS)
def test_assets_are_served_with_security_headers(client, path, media_type):
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"] == f"{media_type}; charset=utf-8"
    csp = response.headers["content-security-policy"]
    for directive in ("default-src 'none'", "script-src 'self'", "connect-src 'self'", "frame-ancestors 'none'"):
        assert directive in csp
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"


def test_page_is_traditional_chinese_and_loads_only_local_assets(client):
    html = client.get("/").text
    assert '<html lang="zh-Hant">' in html and "hands 成果瀏覽" in html
    assert 'src="/ui/app.js"' in html and 'href="/ui/app.css"' in html
    for path, _ in ASSETS:
        text = client.get(path).text
        assert "http://" not in text and "https://" not in text


def test_script_reads_with_maintenance_and_never_parses_data_as_html(client):
    script = client.get("/ui/app.js").text
    assert 'purpose: "maintenance"' in script
    assert '"task"' not in script
    for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
        assert unsafe not in script


def test_web_routes_follow_host_guard(core):
    with TestClient(create_app(core), base_url="http://evil.example") as evil:
        response = evil.get("/")
    assert response.status_code == 403 and response.json()["error"]["code"] == "forbidden_host"


@pytest.mark.parametrize("path", ["/ui/", "/ui/x.js", "/ui/__init__.py", "/index.html"])
def test_only_the_three_fixed_paths_are_served(client, path):
    assert client.get(path).status_code == 404


def test_web_routes_stay_out_of_the_api_schema(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert paths and all(path.startswith("/v1/") for path in paths)
```

- [ ] **Step 2：確認測試失敗**

Run: `.venv/Scripts/python.exe -m pytest tests/test_web_ui.py -q`
Expected:
- 失敗：`/` 回 404，所以 `test_assets_are_served_with_security_headers` 與 `test_page_is_traditional_chinese_and_loads_only_local_assets` 失敗；`test_script_reads_with_maintenance_and_never_parses_data_as_html` 也失敗。
- 通過：`test_web_routes_follow_host_guard`、`test_only_the_three_fixed_paths_are_served`、`test_web_routes_stay_out_of_the_api_schema`。這三項是在確認既有的行為，要一直維持。

- [ ] **Step 3：建立網頁套件**

`src/hands/web/__init__.py`：

```python
"""唯讀網頁畫面的靜態檔（index.html、app.js、app.css），由 hands.api.web 提供。"""
```

`src/hands/web/index.html`：

```html
<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>hands 成果瀏覽</title>
<link rel="icon" href="data:,">
<link rel="stylesheet" href="/ui/app.css">
<script src="/ui/app.js" defer></script>
</head>
<body>
<header class="top">
  <h1>hands 成果瀏覽</h1>
  <p id="status" class="status">讀取中…</p>
</header>
<p id="banner" class="banner" role="alert" hidden></p>
<section class="stats" aria-label="統計">
  <div id="kind-stats" class="chips"></div>
  <div id="domain-stats" class="chips"></div>
</section>
<form id="filters" class="filters" role="search">
  <input id="q" type="search" placeholder="搜尋標題、摘要與全文（中英文都可以）" aria-label="搜尋" autocomplete="off">
  <select id="kind" aria-label="類型"><option value="">全部類型</option></select>
  <select id="domain" aria-label="領域"><option value="">全部領域</option></select>
  <label class="check"><input id="disabled" type="checkbox"> 包含停用</label>
</form>
<main class="layout">
  <section class="list-pane" aria-label="成果清單">
    <p id="list-meta" class="meta"></p>
    <ol id="list" class="list"></ol>
    <button id="more" class="more" type="button" hidden>載入更多</button>
  </section>
  <article id="detail" class="detail" aria-live="polite">
    <p class="placeholder">點左邊的成果，查看全文、來源與版本歷史。</p>
  </article>
</main>
</body>
</html>
```

`src/hands/web/app.css`：

```css
:root {
  color-scheme: light dark;
  --bg: #f6f7f9;
  --panel: #ffffff;
  --text: #1f2328;
  --muted: #5d6670;
  --line: #d9dee4;
  --accent: #1f6feb;
  --accent-soft: #e3edff;
  --warn: #b35900;
  --warn-soft: #fff1e0;
  --code: #f0f2f5;
  --kind-experience: #2f7d4a;
  --kind-preference: #8a4fbf;
  --kind-standard: #b25b00;
  --kind-procedure: #1f6feb;
  font-family: system-ui, "Segoe UI", "Microsoft JhengHei UI", "Microsoft JhengHei", "PingFang TC", "Noto Sans TC", sans-serif;
  font-size: 15px;
  line-height: 1.6;
}

@media (prefers-color-scheme: dark) {
  :root {
    --bg: #14171b;
    --panel: #1c2026;
    --text: #e6e8eb;
    --muted: #9aa3ad;
    --line: #2f353d;
    --accent: #6ea8ff;
    --accent-soft: #1d2c44;
    --warn: #ffb366;
    --warn-soft: #3a2a17;
    --code: #262b33;
    --kind-experience: #6cc48a;
    --kind-preference: #c39bea;
    --kind-standard: #f0a35c;
    --kind-procedure: #6ea8ff;
  }
}

* { box-sizing: border-box; }
body { margin: 0; padding: 16px 20px 32px; background: var(--bg); color: var(--text); }
a { color: var(--accent); }
h1 { margin: 0; font-size: 1.3rem; }

.top { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 16px; margin-bottom: 12px; }
.status { margin: 0; color: var(--muted); font-size: 0.9rem; }
.banner { margin: 0 0 12px; padding: 8px 12px; border-radius: 6px; background: var(--warn-soft); color: var(--warn); }

.stats { display: grid; gap: 6px; margin-bottom: 12px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border: 1px solid var(--line); border-radius: 999px; background: var(--panel); color: var(--text); font: inherit; font-size: 0.85rem; cursor: pointer; }
.chip b { font-weight: 600; color: var(--muted); }
.chip[aria-pressed="true"] { border-color: var(--accent); background: var(--accent-soft); }
.chip.static { cursor: default; color: var(--muted); }

.filters { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }
.filters input[type="search"] { flex: 1 1 260px; min-width: 0; }
input, select { font: inherit; padding: 5px 8px; border: 1px solid var(--line); border-radius: 6px; background: var(--panel); color: var(--text); }
.check { display: inline-flex; align-items: center; gap: 4px; color: var(--muted); }

.layout { display: grid; gap: 16px; grid-template-columns: 1fr; }
@media (min-width: 900px) {
  .layout { grid-template-columns: minmax(320px, 2fr) 3fr; align-items: start; }
  .detail { position: sticky; top: 12px; max-height: calc(100vh - 24px); overflow: auto; }
}

.meta { margin: 0 0 8px; color: var(--muted); font-size: 0.85rem; }
.list { display: grid; gap: 6px; margin: 0; padding: 0; list-style: none; }
.item { display: grid; gap: 2px; padding: 8px 10px; border: 1px solid var(--line); border-radius: 8px; background: var(--panel); color: inherit; text-decoration: none; }
.item:hover { border-color: var(--accent); }
.item[aria-current="true"] { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
.item-title { font-weight: 600; }
.item-title .badge { margin-left: 6px; }
.item-meta { display: flex; flex-wrap: wrap; gap: 4px 10px; color: var(--muted); font-size: 0.8rem; }
.item-summary { display: -webkit-box; overflow: hidden; color: var(--muted); font-size: 0.88rem; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.more { width: 100%; margin-top: 10px; padding: 8px; border: 1px solid var(--line); border-radius: 8px; background: var(--panel); color: var(--text); font: inherit; cursor: pointer; }

.detail { min-width: 0; padding: 16px 20px; border: 1px solid var(--line); border-radius: 10px; background: var(--panel); }
.detail h2 { margin: 0 0 8px; font-size: 1.2rem; }
.placeholder { margin: 0; color: var(--muted); }
.error { color: var(--warn); }
.muted { color: var(--muted); }

.badges { display: flex; flex-wrap: wrap; gap: 6px; margin: 0 0 10px; }
.badge { display: inline-block; padding: 0 8px; border: 1px solid var(--line); border-radius: 999px; color: var(--muted); font-size: 0.78rem; font-weight: normal; }
.badge.off { border-color: var(--warn); color: var(--warn); }
.kind-experience { border-color: var(--kind-experience); color: var(--kind-experience); }
.kind-preference { border-color: var(--kind-preference); color: var(--kind-preference); }
.kind-standard { border-color: var(--kind-standard); color: var(--kind-standard); }
.kind-procedure { border-color: var(--kind-procedure); color: var(--kind-procedure); }
.verify-verified { border-color: var(--kind-experience); color: var(--kind-experience); }
.verify-disputed { border-color: var(--warn); color: var(--warn); }

.facts { display: grid; grid-template-columns: max-content 1fr; gap: 2px 12px; margin: 0 0 8px; font-size: 0.85rem; }
.facts dt { color: var(--muted); }
.facts dd { margin: 0; word-break: break-all; }
.block h3 { margin: 16px 0 6px; padding-bottom: 4px; border-bottom: 1px solid var(--line); font-size: 0.95rem; }
.block p { margin: 0 0 6px; white-space: pre-wrap; }
.keywords { display: flex; flex-wrap: wrap; gap: 6px; }
.kw { padding: 0 8px; border-radius: 4px; background: var(--code); font-size: 0.85rem; }

.md { overflow-wrap: anywhere; }
.md h4, .md h5, .md h6 { margin: 14px 0 6px; font-size: 1rem; }
.md h5, .md h6 { font-size: 0.95rem; }
.md p, .md blockquote { white-space: pre-wrap; }
.md blockquote { margin: 0 0 8px; padding: 4px 12px; border-left: 3px solid var(--line); color: var(--muted); }
.md pre { margin: 0 0 8px; padding: 10px 12px; overflow-x: auto; border-radius: 6px; background: var(--code); }
.md code, .ref { font-family: ui-monospace, "Cascadia Code", Consolas, monospace; }
.md code { padding: 0 4px; border-radius: 4px; background: var(--code); font-size: 0.88em; }
.md pre code { padding: 0; background: none; }
.md-list { margin: 0 0 8px; padding-left: 20px; }
.md-list li.ordered { list-style: none; }
.md-list .num { margin-right: 6px; color: var(--muted); }
.md-list .lvl-1 { margin-left: 20px; }
.md-list .lvl-2 { margin-left: 40px; }
.table-wrap { margin: 0 0 8px; overflow-x: auto; }
.md table { border-collapse: collapse; font-size: 0.88rem; }
.md th, .md td { padding: 4px 8px; border: 1px solid var(--line); text-align: left; vertical-align: top; }
.md th { background: var(--code); }

.sources, .revisions { display: grid; gap: 6px; margin: 0; padding: 0; list-style: none; }
.sources li, .revisions li { display: grid; gap: 1px; }
.sources small, .revisions small { color: var(--muted); }
.rev-head { color: var(--muted); font-size: 0.85rem; }
.ref { margin: 0 2px; }
```

`src/hands/web/app.js`：

```javascript
// hands 成果瀏覽：唯讀網頁畫面（E59）。
// 只呼叫既有的 v1 讀取 API；讀全文用維護讀取（maintenance），不計任務使用次數。
// 所有資料都用 textContent 或文字節點顯示，不把資料當 HTML 解析。
"use strict";

(() => {
  const PAGE_SIZE = 50;
  const KIND_LABELS = { experience: "經驗", preference: "偏好與習慣", standard: "規範與標準", procedure: "流程" };
  const BASIS_LABELS = { user_directive: "使用者要求", observation: "實際觀察", inference: "AI 推論" };
  const VERIFICATION_LABELS = { unverified: "未驗證", verified: "已驗證", disputed: "有爭議" };
  const STATUS_LABELS = { active: "啟用", disabled: "停用" };
  const SYNC_LABELS = {
    synced: "已同步",
    running: "同步中",
    scheduled: "等待同步",
    behind: "尚未同步最新資料",
    pending_push: "待補推",
    snapshot_failed: "快照失敗",
  };
  const FIELD_LABELS = {
    title: "標題",
    summary: "摘要",
    keywords: "關鍵字",
    kind: "類型",
    domain_id: "領域",
    content_md: "全文",
    applies_when: "適用情境",
    basis: "依據",
    verification_status: "驗證狀態",
    status: "狀態",
  };
  const PLACEHOLDER = "點左邊的成果，查看全文、來源與版本歷史。";
  const NARROW = window.matchMedia("(max-width: 899px)");

  const $ = (id) => document.getElementById(id);
  const state = {
    q: "",
    kind: "",
    domain: "",
    disabled: false,
    next: null,
    overview: null,
    selected: "",
    listSeq: 0,
    detailSeq: 0,
  };
  let searchTimer = 0;

  // ---------------------------------------------------------------- 共用

  function el(tag, props, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props || {})) {
      if (value === undefined || value === null || value === false) continue;
      if (key === "text") node.textContent = String(value);
      else if (key === "className") node.className = value;
      else node.setAttribute(key, value === true ? "" : String(value));
    }
    for (const child of children) {
      if (child !== undefined && child !== null && child !== false) node.append(child);
    }
    return node;
  }

  async function api(path, options) {
    let response;
    try {
      response = await fetch(path, options);
    } catch (error) {
      throw new Error("hands 服務沒有在執行：請執行 hands ui，再重新整理這一頁。");
    }
    let body = null;
    try {
      body = await response.json();
    } catch (error) {
      body = null;
    }
    if (!response.ok || !body || body.ok !== true) {
      const message = body && body.error && body.error.message;
      throw new Error(message || `hands 服務回應錯誤（HTTP ${response.status}）。`);
    }
    return body;
  }

  function query(params) {
    const search = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (value !== "" && value !== undefined && value !== null) search.set(key, String(value));
    }
    return search.toString();
  }

  function pad(value) {
    return String(value).padStart(2, "0");
  }

  function formatTime(iso) {
    const date = new Date(iso);
    if (!iso || Number.isNaN(date.getTime())) return iso || "";
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  function label(map, value) {
    return map[value] || value || "";
  }

  function showBanner(message) {
    const banner = $("banner");
    banner.textContent = message || "";
    banner.hidden = !message;
  }

  function selectedHash() {
    try {
      return decodeURIComponent(window.location.hash.slice(1));
    } catch (error) {
      return "";
    }
  }

  function memoryLink(id) {
    return el("a", { className: "ref", href: `#${encodeURIComponent(id)}`, text: id });
  }

  function joinLinks(ids) {
    const out = [];
    ids.forEach((id, index) => {
      if (index > 0) out.push("、");
      out.push(memoryLink(id));
    });
    return out;
  }

  // ---------------------------------------------------------------- 頂部與統計

  function renderStatus(health, overview) {
    const counts = overview.by_status || {};
    const sync = health.sync || {};
    const syncText = sync.enabled === false ? "未啟用" : label(SYNC_LABELS, sync.state);
    $("status").textContent = [
      `工具 ${health.version}`,
      `成果 ${counts.active ?? overview.total} 筆（停用 ${counts.disabled ?? 0} 筆）`,
      `資料版本 ${health.data_version}`,
      `同步：${syncText}`,
    ].join("｜");
  }

  function chip(text, count, pressed, onClick) {
    if (!onClick) return el("span", { className: "chip static" }, text, el("b", { text: count }));
    const button = el(
      "button",
      { type: "button", className: "chip", "aria-pressed": pressed ? "true" : "false" },
      text,
      el("b", { text: count }),
    );
    button.addEventListener("click", onClick);
    return button;
  }

  function renderStats() {
    const overview = state.overview;
    if (!overview) return;
    $("kind-stats").replaceChildren(
      ...Object.keys(KIND_LABELS).map((kind) =>
        chip(KIND_LABELS[kind], overview.by_kind[kind] || 0, state.kind === kind, () =>
          setFilter("kind", state.kind === kind ? "" : kind),
        ),
      ),
    );
    $("domain-stats").replaceChildren(
      ...overview.by_domain
        .filter((domain) => domain.count > 0)
        .map((domain) =>
          domain.code
            ? chip(domain.name || domain.code, domain.count, state.domain === domain.code, () =>
                setFilter("domain", state.domain === domain.code ? "" : domain.code),
              )
            : chip(domain.name || "未指定", domain.count, false, null),
        ),
    );
  }

  async function loadStats() {
    try {
      state.overview = await api(`/v1/overview?${query({ include_disabled: state.disabled })}`);
      renderStats();
    } catch (error) {
      showBanner(error.message);
    }
  }

  function setFilter(name, value) {
    state[name] = value;
    $(name).value = value;
    renderStats();
    loadList();
  }

  // ---------------------------------------------------------------- 清單

  function listItem(item) {
    const link = el(
      "a",
      { className: "item", href: `#${encodeURIComponent(item.id)}`, "aria-current": item.id === state.selected ? "true" : null },
      el(
        "span",
        { className: "item-title" },
        item.title,
        item.status === "disabled" ? el("span", { className: "badge off", text: "停用" }) : null,
      ),
      el(
        "span",
        { className: "item-meta" },
        el("span", { className: `badge kind-${item.kind}`, text: label(KIND_LABELS, item.kind) }),
        item.domain ? el("span", { text: item.domain.name || item.domain.code }) : null,
        el("span", { text: `第 ${item.current_revision} 版` }),
        el("span", { text: formatTime(item.updated_at) }),
      ),
      el("span", { className: "item-summary", text: item.summary }),
    );
    link.dataset.id = item.id;
    return el("li", null, link);
  }

  async function loadList(append = false) {
    const seq = append ? state.listSeq : ++state.listSeq;
    const offset = append ? state.next : 0;
    const more = $("more");
    more.disabled = true;
    if (!append) $("list-meta").textContent = "讀取中…";
    try {
      const params = {
        q: state.q,
        kind: state.kind,
        domain: state.domain,
        include_disabled: state.disabled,
        limit: PAGE_SIZE,
        offset,
      };
      const result = await api(`/v1/find?${query(params)}`);
      if (seq !== state.listSeq) return;
      showBanner("");
      const items = result.items.map(listItem);
      if (append) $("list").append(...items);
      else $("list").replaceChildren(...items);
      state.next = result.next_offset;
      more.hidden = result.next_offset === null || result.next_offset === undefined;
      const order = state.q ? "依相關度排序" : "由新到舊";
      $("list-meta").textContent = result.no_match ? "沒有符合的成果。" : `共 ${result.total} 筆，${order}`;
    } catch (error) {
      if (seq !== state.listSeq) return;
      showBanner(error.message);
      if (!append) $("list-meta").textContent = "";
    } finally {
      if (seq === state.listSeq) more.disabled = false;
    }
  }

  // ---------------------------------------------------------------- 詳情

  function section(title, ...children) {
    return el("section", { className: "block" }, el("h3", { text: title }), ...children);
  }

  function markSelected() {
    for (const link of document.querySelectorAll("#list a.item")) {
      if (link.dataset.id === state.selected) link.setAttribute("aria-current", "true");
      else link.removeAttribute("aria-current");
    }
  }

  function renderSources(sources) {
    if (!sources || !sources.length) return el("p", { className: "muted", text: "這一版沒有記錄來源。" });
    return el(
      "ul",
      { className: "sources" },
      ...sources.map((source) =>
        el(
          "li",
          null,
          el("span", { text: source.session_title || source.session_id }),
          el("small", {
            text: [source.agent_tool, source.session_title ? source.session_id : null, source.locator].filter(Boolean).join("｜"),
          }),
        ),
      ),
    );
  }

  function renderRelations(relations) {
    const outgoing = (relations && relations.outgoing) || [];
    const incoming = (relations && relations.incoming) || [];
    const derived = outgoing.filter((relation) => relation.type === "derived_from").map((relation) => relation.to);
    const merged = incoming.filter((relation) => relation.type === "derived_from").map((relation) => relation.from);
    const rows = [];
    if (derived.length) rows.push(el("p", null, "整併自：", ...joinLinks(derived)));
    if (merged.length) rows.push(el("p", null, "已整併進：", ...joinLinks(merged)));
    return rows.length ? el("div", { className: "relations" }, ...rows) : null;
  }

  function renderRevisions(items) {
    return el(
      "ol",
      { className: "revisions" },
      ...[...items].reverse().map((item) => {
        const changed = (item.changed_fields || []).map((name) => label(FIELD_LABELS, name));
        return el(
          "li",
          null,
          el("span", {
            className: "rev-head",
            text: `第 ${item.revision} 版｜${formatTime(item.created_at)}｜${label(STATUS_LABELS, item.status)}`,
          }),
          el("span", { text: item.change_reason || "（沒有記錄原因）" }),
          changed.length ? el("small", { text: `改了：${changed.join("、")}` }) : null,
        );
      }),
    );
  }

  function renderDetail(memory, revisions) {
    const badges = el(
      "p",
      { className: "badges" },
      el("span", { className: `badge kind-${memory.kind}`, text: label(KIND_LABELS, memory.kind) }),
      memory.domain ? el("span", { className: "badge", text: memory.domain.name || memory.domain.code }) : null,
      el("span", { className: memory.status === "active" ? "badge" : "badge off", text: label(STATUS_LABELS, memory.status) }),
      el("span", {
        className: `badge verify-${memory.verification_status}`,
        text: label(VERIFICATION_LABELS, memory.verification_status),
      }),
      el("span", { className: "badge", text: `依據：${label(BASIS_LABELS, memory.basis)}` }),
      el("span", { className: "badge", text: `第 ${memory.current_revision} 版` }),
    );
    const facts = el(
      "dl",
      { className: "facts" },
      el("dt", { text: "ID" }),
      el("dd", { text: memory.id }),
      el("dt", { text: "建立" }),
      el("dd", { text: formatTime(memory.created_at) }),
      el("dt", { text: "更新" }),
      el("dd", { text: formatTime(memory.updated_at) }),
      el("dt", { text: "任務使用次數" }),
      el("dd", { text: memory.use_count }),
    );
    const body = el("div", { className: "md" });
    body.append(renderMarkdown(memory.content_md));
    const parts = [el("h2", { text: memory.title }), badges, facts, section("摘要", el("p", { text: memory.summary }))];
    if (memory.applies_when) parts.push(section("適用情境", el("p", { text: memory.applies_when })));
    if (memory.keywords && memory.keywords.length) {
      const words = memory.keywords.map((word) => el("span", { className: "kw", text: word }));
      parts.push(section("關鍵字", el("p", { className: "keywords" }, ...words)));
    }
    parts.push(section("全文", body));
    parts.push(section("來源", renderSources(memory.sources)));
    const relations = renderRelations(memory.relations);
    if (relations) parts.push(section("相關成果", relations));
    parts.push(section("版本歷史", renderRevisions(revisions.items || [])));
    $("detail").replaceChildren(...parts);
  }

  async function showDetail(id) {
    const seq = ++state.detailSeq;
    const detail = $("detail");
    state.selected = id;
    markSelected();
    if (!id) {
      detail.replaceChildren(el("p", { className: "placeholder", text: PLACEHOLDER }));
      return;
    }
    detail.replaceChildren(el("p", { className: "placeholder", text: "讀取中…" }));
    try {
      const [loaded, revisions] = await Promise.all([
        api("/v1/get", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ids: [id], purpose: "maintenance" }),
        }),
        api(`/v1/memories/${encodeURIComponent(id)}/revisions`),
      ]);
      if (seq !== state.detailSeq) return;
      const memory = loaded.items[0];
      if (!memory) {
        detail.replaceChildren(el("p", { className: "placeholder", text: `找不到成果 ${id}。` }));
        return;
      }
      renderDetail(memory, revisions);
      if (NARROW.matches) detail.scrollIntoView({ block: "start" });
    } catch (error) {
      if (seq !== state.detailSeq) return;
      detail.replaceChildren(el("p", { className: "placeholder error", text: error.message }));
    }
  }

  // ---------------------------------------------------------------- 全文：簡單的 Markdown

  const LIST_LINE = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
  const TABLE_LINE = /^\s*\|/;
  const QUOTE_LINE = /^\s*>/;

  function inline(text) {
    const pattern = /`([^`]+)`|\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)\s]+)\)/g;
    const out = [];
    let last = 0;
    let match;
    while ((match = pattern.exec(text)) !== null) {
      if (match.index > last) out.push(text.slice(last, match.index));
      if (match[1] !== undefined) out.push(el("code", { text: match[1] }));
      else if (match[2] !== undefined) out.push(el("strong", { text: match[2] }));
      else out.push(`${match[3]}（${match[4]}）`);
      last = pattern.lastIndex;
    }
    if (last < text.length) out.push(text.slice(last));
    return out;
  }

  function renderList(lines) {
    const list = el("ul", { className: "md-list" });
    for (const line of lines) {
      const [, indent, marker, text] = line.match(LIST_LINE);
      const level = Math.min(Math.floor(indent.replace(/\t/g, "  ").length / 2), 2);
      const ordered = /\d/.test(marker);
      const item = el("li", { className: ordered ? `lvl-${level} ordered` : `lvl-${level}` });
      if (ordered) item.append(el("span", { className: "num", text: marker }));
      item.append(...inline(text));
      list.append(item);
    }
    return list;
  }

  function tableCells(line) {
    return line
      .trim()
      .replace(/^\|/, "")
      .replace(/\|$/, "")
      .split("|")
      .map((cell) => cell.trim());
  }

  function renderTable(lines) {
    const rows = lines.map(tableCells).filter((row) => !row.every((cell) => /^:?-{2,}:?$/.test(cell)));
    const table = el("table");
    rows.forEach((row, index) => {
      const tag = index === 0 ? "th" : "td";
      table.append(el("tr", null, ...row.map((cell) => el(tag, null, ...inline(cell)))));
    });
    return el("div", { className: "table-wrap" }, table);
  }

  function renderMarkdown(source) {
    const fragment = document.createDocumentFragment();
    const lines = String(source || "").replace(/\r\n?/g, "\n").split("\n");
    let paragraph = [];
    const flush = () => {
      if (paragraph.length) fragment.append(el("p", null, ...inline(paragraph.join("\n"))));
      paragraph = [];
    };
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      const fence = line.match(/^\s*(`{3,}|~{3,})/);
      if (fence) {
        flush();
        const code = [];
        i += 1;
        while (i < lines.length && !lines[i].trim().startsWith(fence[1])) {
          code.push(lines[i]);
          i += 1;
        }
        i += 1;
        fragment.append(el("pre", null, el("code", { text: code.join("\n") })));
        continue;
      }
      const heading = line.match(/^(#{1,6})\s+(.*)$/);
      if (heading) {
        flush();
        fragment.append(el(`h${Math.min(heading[1].length + 3, 6)}`, null, ...inline(heading[2])));
        i += 1;
        continue;
      }
      const block = [QUOTE_LINE, TABLE_LINE, LIST_LINE].find((pattern) => pattern.test(line));
      if (block) {
        flush();
        const group = [];
        while (i < lines.length && block.test(lines[i])) {
          group.push(lines[i]);
          i += 1;
        }
        if (block === QUOTE_LINE) {
          const quote = group.map((text) => text.replace(/^\s*>\s?/, "")).join("\n");
          fragment.append(el("blockquote", null, ...inline(quote)));
        } else if (block === TABLE_LINE) {
          fragment.append(renderTable(group));
        } else {
          fragment.append(renderList(group));
        }
        continue;
      }
      if (line.trim()) paragraph.push(line);
      else flush();
      i += 1;
    }
    flush();
    return fragment;
  }

  // ---------------------------------------------------------------- 事件與啟動

  function bindEvents() {
    $("filters").addEventListener("submit", (event) => event.preventDefault());
    $("q").addEventListener("input", () => {
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(() => {
        state.q = $("q").value.trim();
        loadList();
      }, 300);
    });
    $("kind").addEventListener("change", () => setFilter("kind", $("kind").value));
    $("domain").addEventListener("change", () => setFilter("domain", $("domain").value));
    $("disabled").addEventListener("change", () => {
      state.disabled = $("disabled").checked;
      loadStats();
      loadList();
    });
    $("more").addEventListener("click", () => loadList(true));
    window.addEventListener("hashchange", () => showDetail(selectedHash()));
  }

  async function start() {
    for (const [value, text] of Object.entries(KIND_LABELS)) $("kind").append(el("option", { value, text }));
    bindEvents();
    try {
      const [health, overview] = await Promise.all([
        api("/v1/health"),
        api(`/v1/overview?${query({ include_disabled: true })}`),
      ]);
      renderStatus(health, overview);
      for (const domain of overview.by_domain) {
        if (domain.code) $("domain").append(el("option", { value: domain.code, text: domain.name || domain.code }));
      }
    } catch (error) {
      $("status").textContent = "";
      showBanner(error.message);
    }
    await Promise.all([loadStats(), loadList()]);
    if (selectedHash()) showDetail(selectedHash());
  }

  start();
})();
```

- [ ] **Step 4：加路由與打包設定**

建立 `src/hands/api/web.py`：

```python
"""唯讀網頁畫面：由本機服務提供三個固定的靜態檔，不屬於 /v1 API 契約（E59）。

畫面只呼叫既有的 v1 讀取 API；業務規則仍只在共用核心。
設計見 docs/dev/specs/2026-12-12-web-viewer-design.md。
"""

from __future__ import annotations

from importlib import resources
from typing import Callable

from fastapi import FastAPI, Response

# 只允許同源的 script、style 與 fetch；頁面不從網路載入任何東西，也不能被嵌入其他網頁。
CONTENT_SECURITY_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)

SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    # 更新版本後不會拿到舊頁面。
    "Cache-Control": "no-store",
}

# 路徑 → (檔名, media type)。只有這三個固定路徑，沒有路徑參數。
ASSETS = {
    "/": ("index.html", "text/html"),
    "/ui/app.js": ("app.js", "text/javascript"),
    "/ui/app.css": ("app.css", "text/css"),
}


def read_asset(name: str) -> bytes:
    return resources.files("hands.web").joinpath(name).read_bytes()


def _serve(name: str, media_type: str) -> Callable[[], Response]:
    def serve() -> Response:
        return Response(content=read_asset(name), media_type=media_type, headers=SECURITY_HEADERS)

    serve.__name__ = "web_" + name.replace(".", "_")
    return serve


def register(app: FastAPI) -> None:
    for path, (name, media_type) in ASSETS.items():
        app.add_api_route(path, _serve(name, media_type), methods=["GET"], include_in_schema=False)
```

修改 `src/hands/api/app.py`：
- docstring：`- 回覆一律是 JSON：` 改成 `- API 回覆一律是 JSON：`。在這一行之後加上：`- 另外提供唯讀網頁畫面（GET /、/ui/app.js、/ui/app.css），不屬於 v1 契約，見 web.py（E59）。`
- import：在 `from ..sync.worker import SyncWorker` 下一行加 `from . import web`。
- `create_app` 的最後：把

```python
        return {"ok": True, "message": "服務即將關閉。"}

    return app
```

改成

```python
        return {"ok": True, "message": "服務即將關閉。"}

    web.register(app)
    return app
```

修改 `pyproject.toml` 的 package-data：

```toml
[tool.setuptools.package-data]
hands = ["py.typed"]
"hands.web" = ["*.html", "*.js", "*.css"]
```

- [ ] **Step 5：確認測試通過、JS 語法正確**

Run: `.venv/Scripts/python.exe -m pytest tests/test_web_ui.py -q`
Expected: `11 passed`

Run: `node --check src/hands/web/app.js`
Expected: 沒有輸出，結束代碼 0

- [ ] **Step 6：提交**

```bash
git add src/hands/web src/hands/api/web.py src/hands/api/app.py pyproject.toml tests/test_web_ui.py
git commit -m "網頁畫面：服務提供唯讀頁面與靜態檔（E59）" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2：`hands ui` 指令

**Files:**
- Modify: `src/hands/cli/main.py`（docstring、import、parser、`cmd_ui`、`COMMANDS`）
- Test: `tests/test_web_ui.py`（在檔尾加入）

- [ ] **Step 1：寫會失敗的測試**

在 `tests/test_web_ui.py` 檔尾加入：

```python
def _fake_service(monkeypatch, opened, result=True):
    monkeypatch.setattr(service, "ensure", lambda layout, config: {"base_url": "http://127.0.0.1:48999", "state": "reused"})
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: opened.append(url) or result)


def test_ui_no_open_only_prints_url(home, capsys, monkeypatch):
    opened = []
    _fake_service(monkeypatch, opened)
    assert cli.main(["--home", str(home.root), "ui", "--no-open"]) == 0
    out = capsys.readouterr().out
    assert "http://127.0.0.1:48999/" in out and opened == []


def test_ui_opens_the_browser(home, capsys, monkeypatch):
    opened = []
    _fake_service(monkeypatch, opened)
    assert cli.main(["--home", str(home.root), "ui"]) == 0
    out = capsys.readouterr().out
    assert opened == ["http://127.0.0.1:48999/"] and "已用預設瀏覽器打開" in out


def test_ui_reports_when_the_browser_cannot_open(home, capsys, monkeypatch):
    opened = []
    _fake_service(monkeypatch, opened, result=False)
    assert cli.main(["--home", str(home.root), "ui"]) == 0
    assert "請手動開啟" in capsys.readouterr().out
    assert cli.main(["--home", str(home.root), "--json", "ui"]) == 0
    body = json.loads(capsys.readouterr().out)
    assert body == {"ok": True, "url": "http://127.0.0.1:48999/", "opened": False, "service": "reused"}


def test_ui_page_is_served_by_the_real_service(home, capsys):
    assert cli.main(["--home", str(home.root), "--json", "ui", "--no-open"]) == 0
    url = json.loads(capsys.readouterr().out)["url"]
    with urllib.request.urlopen(url, timeout=10) as response:
        html = response.read().decode("utf-8")
        csp = response.headers["Content-Security-Policy"]
    assert "hands 成果瀏覽" in html and "default-src 'none'" in csp
```

- [ ] **Step 2：確認測試失敗**

Run: `.venv/Scripts/python.exe -m pytest tests/test_web_ui.py -q`
Expected: 新的 4 項失敗。`cli.webbrowser` 不存在，所以前三項會出現 AttributeError；第四項是 argparse 不認得 `ui`，結束代碼 2。原本的 11 項維持通過。

- [ ] **Step 3：實作**

修改 `src/hands/cli/main.py`：

docstring 在 `hands call METHOD PATH …` 那一行之後加一行：

```text
  hands ui               打開唯讀網頁畫面（自動按需啟動服務）
```

import 區在 `import sys` 下一行加：

```python
import webbrowser
```

`build_parser` 中，把 `    return parser` 改成：

```python

    p = sub.add_parser("ui", parents=[common], help="打開唯讀網頁畫面（自動按需啟動服務）")
    p.add_argument("--no-open", action="store_true", help="只印網址，不打開瀏覽器")
    return parser
```

在 `COMMANDS = {` 之前加入：

```python
def cmd_ui(args: argparse.Namespace, layout: HomeLayout) -> int:
    info = service.ensure(layout, load_config(layout))
    url = info["base_url"].rstrip("/") + "/"
    opened = False if args.no_open else _open_browser(url)
    if args.json:
        _print_json({"ok": True, "url": url, "opened": opened, "service": info.get("state")})
        return EXIT_OK
    print(f"hands 畫面：{url}")
    if opened:
        print("已用預設瀏覽器打開。")
    elif not args.no_open:
        print("沒有辦法自動打開瀏覽器，請手動開啟上面的網址。")
    return EXIT_OK


def _open_browser(url: str) -> bool:
    try:
        return bool(webbrowser.open(url))
    except Exception:  # 沒有桌面環境時 webbrowser 可能丟出各種錯誤；改成提示手動開啟。
        return False


```

`COMMANDS` 加一行 `    "ui": cmd_ui,`，放在 `"sessions": cmd_sessions,` 之後。

- [ ] **Step 4：確認測試通過**

Run: `.venv/Scripts/python.exe -m pytest tests/test_web_ui.py tests/test_cli.py -q`
Expected: 全部通過（test_web_ui 15 項）

- [ ] **Step 5：提交**

```bash
git add src/hands/cli/main.py tests/test_web_ui.py
git commit -m "網頁畫面：hands ui 按需啟動服務並打開瀏覽器" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3：版本 0.2.6 與 hands-load skill

**Files:**
- Modify: `pyproject.toml`（`version = "0.2.5"` → `"0.2.6"`）、`src/hands/__init__.py`（`__version__ = "0.2.5"` → `"0.2.6"`）
- Modify: `skills/mainagent/load/SKILL.md`

升版是必要的：`service.ensure` 只在版本不同時才換掉正在執行的舊服務。不升版的話，更新安裝後仍是舊服務在跑，畫面不會出現。

- [ ] **Step 1：改版本**：照上面的兩處修改。

- [ ] **Step 2：改 skill**

description 行：把 `「之前怎麼做的，查 hands」時使用。Use when the user asks to look up saved hands experiences, habits or procedures for a task.` 改成

```text
「之前怎麼做的，查 hands」時使用；使用者說「打開 hands 畫面」「用網頁看 hands 的成果」時，開啟唯讀網頁畫面。Use when the user asks to look up saved hands experiences, habits or procedures for a task, or to open the hands web viewer.
```

在 `## 錯誤處理` 之前插入：

````markdown
## 用網頁瀏覽成果

使用者想自己瀏覽 hands 存了哪些成果（例如說「打開 hands 畫面」「用網頁看 hands 的成果」）時，不用逐筆查詢，直接開啟唯讀網頁畫面：

```bash
{{HANDS_CLI}} ui
```

- 指令會在需要時啟動服務、印出網址（例如 `http://127.0.0.1:48731/`），並用預設瀏覽器打開；打不開時，請使用者手動開啟網址。
- 回報網址，並說明：畫面只能看、不能改；只能在這台電腦的瀏覽器開；要修正、停用或標記驗證，請用 hands-adjust。
- 在畫面上看全文屬於維護讀取，不計任務使用次數。

````

- [ ] **Step 3：跑相關測試**

Run: `.venv/Scripts/python.exe -m pytest tests/test_install.py tests/test_api.py tests/test_web_ui.py -q`
Expected: 全部通過

- [ ] **Step 4：提交**

```bash
git add pyproject.toml src/hands/__init__.py skills/mainagent/load/SKILL.md
git commit -m "0.2.6：hands-load 加入打開網頁畫面的說法" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4：文件

**Files:** `README.md`、`docs/operations.md`、`docs/dev/api-contract.md`、`docs/dev/engineering-decisions.md`、`docs/dev/risks.md`、`PROGRESS.md`

- [ ] **Step 1：用腳本套用修改**

每個錨點都必須只出現一次，有任何一個不符就不寫入任何檔案。把下面的腳本存成 scratchpad 的 `apply_web_docs.py`，在 repo 根目錄用 `.venv/Scripts/python.exe <腳本>` 執行：

```python
import sys
from pathlib import Path

SPEC = "docs/dev/specs/2026-12-12-web-viewer-design.md"
E59 = (
    "| E59 | 唯讀網頁畫面由服務直接提供：`GET /`、`/ui/app.js`、`/ui/app.css`，檔案在 `src/hands/web/`。"
    "畫面只呼叫既有的 v1 讀取 API，讀全文用 `purpose: \"maintenance\"`。回應加上 CSP（`default-src 'none'`，"
    "只允許同源的 script、style 與 fetch）、`nosniff`、`no-referrer`、`X-Frame-Options: DENY` 與 `no-store`。"
    "`hands ui` 按需啟動服務並打開瀏覽器 | 使用者要一個簡單的網頁畫面，快速看到沉澱了哪些成果（2026-12-12，"
    "[設計](specs/2026-12-12-web-viewer-design.md)）。由服務提供，內容永遠是最新的，不需要建置工具或另一個程式；"
    "畫面只能看，業務規則仍只在 core。成果內容一律用 textContent 顯示，CSP 再擋一層 | tests/test_web_ui.py；"
    "瀏覽器實測見 [evidence](evidence/2026-12-12-web-viewer.md) |\n"
)
EDITS = {
    "README.md": [
        (
            "| 檢查狀態、更新 hands、處理同步問題 | `/hands-install` |\n\n",
            "| 檢查狀態、更新 hands、處理同步問題 | `/hands-install` |\n\n"
            "**用網頁瀏覽成果**：對 Agent 說「打開 hands 畫面」，或執行 `hands ui`，就會用瀏覽器打開唯讀畫面"
            "（預設 `http://127.0.0.1:48731/`）。可以看統計、搜尋與篩選，點開看全文、來源與版本歷史；"
            "畫面只能看、不能改，也只能在這台電腦上開。\n\n",
        ),
        (
            "| `hands status [--json]` | 工作庫、服務與同步狀態 |\n",
            "| `hands status [--json]` | 工作庫、服務與同步狀態 |\n"
            "| `hands ui [--no-open]` | 打開唯讀網頁畫面（服務沒開會先啟動）；`--no-open` 只印網址 |\n",
        ),
    ],
    "docs/operations.md": [
        (
            "| 檢查狀態、更新、同步問題 | 「檢查 hands 狀態」「更新 hands」 | hands-install |\n",
            "| 檢查狀態、更新、同步問題 | 「檢查 hands 狀態」「更新 hands」 | hands-install |\n"
            "| 用網頁瀏覽已保存的成果 | 「打開 hands 畫面」 | hands-load（執行 `hands ui`） |\n",
        ),
        (
            "## 位置\n",
            "## 網頁畫面\n\n"
            "`hands ui` 會在需要時啟動服務，再用預設瀏覽器打開畫面。網址是 `state/service.json` 的 `base_url`，"
            "預設 `http://127.0.0.1:48731/`；加 `--no-open` 只印網址。\n\n"
            "- 只能看、不能改：要修正、停用、還原或標記驗證，用 hands-adjust。\n"
            "- 頂部是工具版本、成果數、資料版本與同步狀態；點類型或領域的數量可以篩選，再點一次取消。\n"
            "- 在畫面上看全文屬於維護讀取，不計任務使用次數。\n"
            "- 只接受本機連線，頁面不從網路載入任何東西。\n"
            "- 服務在執行時，網址可以加進書籤。重開機後服務不會自己啟動，要先執行 `hands ui` 或任何 hands 指令。\n\n"
            "## 位置\n",
        ),
        (
            "| `version_conflict` | 成果已被其他操作修改：重新讀取、比對後再送，不要直接覆蓋 |\n",
            "| `version_conflict` | 成果已被其他操作修改：重新讀取、比對後再送，不要直接覆蓋 |\n"
            "| 網頁畫面打不開，或顯示「hands 服務沒有在執行」 | 服務沒有在執行（例如剛重開機）：執行 `hands ui`，"
            "會先啟動服務再打開畫面；畫面已經開著的話，重新整理即可 |\n",
        ),
    ],
    "docs/dev/api-contract.md": [
        ("（API v1，工具 0.2.5）", "（API v1，工具 0.2.6）"),
        (
            "- **請求本文：**",
            "- **網頁畫面：** `GET /`、`/ui/app.js`、`/ui/app.css` 是唯讀網頁畫面的靜態檔，不屬於 v1 契約，"
            "也不列在 OpenAPI。畫面只呼叫本文件的讀取 API，讀全文用 `purpose: \"maintenance\"`，不計次（E59）。\n"
            "- **請求本文：**",
        ),
    ],
    "docs/dev/risks.md": [("更新：2026-12-12（工具 0.2.5）", "更新：2026-12-12（工具 0.2.6）")],
    "PROGRESS.md": [
        ("（E01–E58）", "（E01–E59）"),
        ("- 工具版本：0.2.5（schema 2，API v1）。", "- 工具版本：0.2.6（schema 2，API v1）。正式安裝仍是 0.2.5，見「下一步」5。"),
        (
            "正式環境同日更新到 0.2.5（[evidence](docs/dev/evidence/2026-12-12-update-0.2.5.md)） |\n",
            "正式環境同日更新到 0.2.5（[evidence](docs/dev/evidence/2026-12-12-update-0.2.5.md)） |\n"
            "| 網頁畫面（2026-12-12） | 做一個簡單的唯讀網頁畫面，快速看到沉澱了哪些成果；只看成果，不含批次紀錄 | "
            f"由 hands 服務提供，用 `hands ui` 開啟（E59，[設計]({SPEC})）。0.2.6 在 feature 分支完成；"
            "推送、合併與更新安裝要另外取得使用者同意 |\n",
        ),
    ],
}
planned = {}
for rel, pairs in EDITS.items():
    text = Path(rel).read_text(encoding="utf-8")
    for old, new in pairs:
        if text.count(old) != 1:
            sys.exit(f"ABORT {rel}: {text.count(old)} matches for {old[:50]!r}")
        text = text.replace(old, new)
    planned[rel] = text
decisions = Path("docs/dev/engineering-decisions.md").read_text(encoding="utf-8")
if "| E59 |" in decisions or not decisions.endswith("|\n"):
    sys.exit("ABORT engineering-decisions.md: E59 already present or file does not end with a table row")
planned["docs/dev/engineering-decisions.md"] = decisions + E59
for rel, text in planned.items():
    Path(rel).write_bytes(text.encode("utf-8"))
    print("updated", rel)
```

PROGRESS 的錨點是使用者決定表中「0.2.5 交付」那一列的結尾。

Expected: 印出 7 行 `updated …`。

- [ ] **Step 2：檢查**

Run: `git diff --stat`
Expected: 6 個檔案有變動；`git diff` 中沒有私人內容。

- [ ] **Step 3：提交**

```bash
git add README.md docs/operations.md docs/dev/api-contract.md docs/dev/engineering-decisions.md docs/dev/risks.md PROGRESS.md
git commit -m "文件：網頁畫面的用法、契約說明與工程決策 E59" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5：打包檢查與瀏覽器實測

這個 Task 不改程式。發現問題時，修正程式並補測試，再回到這裡重測。

- [ ] **Step 1：打包檢查**

```bash
S="<scratchpad 目錄>"
uv venv "$S/pkgcheck" --python 3.14 -q
uv pip install --python "$S/pkgcheck/Scripts/python.exe" --no-deps -q .
ls "$S/pkgcheck/Lib/site-packages/hands/web"
rm -rf "$S/pkgcheck"
```

Expected: 列出 `__init__.py  app.css  app.js  index.html`。

- [ ] **Step 2：準備隔離環境**

用 SQLite backup 從正式工作庫取得一致的唯讀快照。隔離環境用埠 48799，並關閉同步：

```bash
PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe - "$S/ui-home" <<'PY'
import sqlite3
import sys
from pathlib import Path

from hands.config import default_config, write_config
from hands.paths import HomeLayout

layout = HomeLayout(Path(sys.argv[1]))
layout.ensure_dirs()
source = sqlite3.connect(f"file:{(Path.home() / '.hands/data/hands.sqlite').as_posix()}?mode=ro", uri=True)
target = sqlite3.connect(layout.db_path)
source.backup(target)
target.close()
source.close()
config = default_config()
config["service"]["port"] = 48799
config["sync"]["enabled"] = False
write_config(layout, config)
print("ready")
PY
.venv/Scripts/hands.exe --home "$S/ui-home" --json ui --no-open
```

Expected: `"url": "http://127.0.0.1:48799/"`。

- [ ] **Step 3：在內建瀏覽器檢查**

先讀 built-in-browser skill，再打開 `http://127.0.0.1:48799/`，逐項確認：

1. 頂部顯示工具 0.2.6、成果數、資料版本，同步顯示「未啟用」。
2. 四種類型的數量加起來等於啟用中的成果數；點一個類型，清單的「共 N 筆」等於該類型的數量；再點一次就取消。
3. 中文關鍵字與英文關鍵字都查得到結果，清單改成「依相關度排序」。
4. 沒有關鍵字時清單由新到舊；「載入更多」會接續下一頁 50 筆。
5. 點一筆：網址變成 `#<ID>`；詳情有標記、ID、時間、使用次數、摘要、全文、來源與版本歷史；按上一頁會回到前一筆。
6. 有 derived_from 關聯的成果顯示「整併自」或「已整併進」，點了會開啟那一筆。用 `include_disabled` 的 find 找一筆停用的成果來確認。
7. 勾選「包含停用」後，統計與清單都包含停用成果，停用的成果有標示。
8. 用 mobile 尺寸檢查窄版：上下排列，點一筆後捲到詳情。用深色模式檢查文字是否清楚。
9. console 沒有錯誤，也沒有 CSP 違規。
10. 使用次數：打開詳情前後各查一次，確認隔離工作庫的 `SELECT SUM(use_count) FROM memories` 沒變。

- [ ] **Step 4：給使用者的截圖**

用 Edge headless 拍兩張：寬版開啟一筆詳情，窄版顯示清單。存到 scratchpad，用 SendUserFile 傳給使用者，不放進 repo。

```bash
EDGE="/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
"$EDGE" --headless=new --disable-gpu --hide-scrollbars --user-data-dir="$S/edge-profile" --window-size=1400,900 --virtual-time-budget=8000 --screenshot="$S/hands-ui-desktop.png" "http://127.0.0.1:48799/#<一筆成果的 ID>"
"$EDGE" --headless=new --disable-gpu --hide-scrollbars --user-data-dir="$S/edge-profile" --window-size=420,900 --virtual-time-budget=8000 --screenshot="$S/hands-ui-narrow.png" "http://127.0.0.1:48799/"
```

- [ ] **Step 5：收尾**

```bash
.venv/Scripts/hands.exe --home "$S/ui-home" service stop
rm -rf "$S/ui-home" "$S/edge-profile"
```

確認隔離服務已停止，並刪除資料複本。

---

### Task 6：證據、PROGRESS 與最後檢查

**Files:**
- Create: `docs/dev/evidence/2026-12-12-web-viewer.md`
- Modify: `docs/dev/evidence/README.md`、`PROGRESS.md`

- [ ] **Step 1：全部測試**

Run: `.venv/Scripts/python.exe -m pytest -q`
Expected: 150 passed（原本 135 項，加上網頁畫面 15 項）

- [ ] **Step 2：寫證據**

建立 `docs/dev/evidence/2026-12-12-web-viewer.md`，只記數量與設定，不記成果標題或內容。`〈 〉` 內填 Task 5 的實際觀察值：

```markdown
# 網頁畫面的實測（2026-12-12）

使用者要一個簡單的網頁畫面，快速看到沉澱了哪些成果。設計見 [specs/2026-12-12-web-viewer-design.md](../specs/2026-12-12-web-viewer-design.md)，工程決策見 E59。

## 環境

- 工具 0.2.6（feature/hands-v2）。
- 隔離的 HANDS_HOME、埠 48799，同步關閉。
- 資料：依使用者同意，用 SQLite backup 取得正式工作庫的唯讀快照。實測後已刪除。

## 自動測試

`tests/test_web_ui.py` 15 項通過；全部 〈N〉 項通過。

## 打包

在乾淨的虛擬環境安裝套件，`hands/web/` 有 `index.html`、`app.js`、`app.css`。

## 瀏覽器實測

| 項目 | 結果 |
|---|---|
| 頂部狀態 | 〈工具版本、成果數（停用數）、資料版本、同步狀態〉 |
| 類型統計與篩選 | 〈各類型數量；點選後清單筆數與統計一致〉 |
| 搜尋 | 〈中文與英文各一個查詢，各命中幾筆〉 |
| 分頁 | 〈載入更多後的筆數〉 |
| 詳情與上一頁 | 〈結果〉 |
| 相關成果連結 | 〈結果〉 |
| 包含停用 | 〈數量變化〉 |
| 窄版與深色模式 | 〈結果〉 |
| console | 〈錯誤數、CSP 違規數〉 |
| 使用次數 | 打開 〈n〉 筆詳情前後，`SUM(use_count)` 都是 〈值〉 |

## 界線

- 正式安裝仍是 0.2.5。要推送、合併並更新安裝後，才能在正式環境用 `hands ui`。
- 截圖只傳給使用者，沒有放進 repo。
```

- [ ] **Step 3：更新索引與 PROGRESS**

`docs/dev/evidence/README.md`：
- 在 `| [2026-12-12-update-0.2.5.md](2026-12-12-update-0.2.5.md) | … |` 這一列之後加 `| [2026-12-12-web-viewer.md](2026-12-12-web-viewer.md) | 網頁畫面：打包檢查，以及用正式工作庫的唯讀快照在隔離環境做的瀏覽器實測 |`。
- 在「…不記對話內容與成果標題。」之後加一句：`網頁畫面的瀏覽器實測依使用者同意，用正式工作庫的唯讀快照（隔離的 HANDS_HOME、另一個埠、關閉同步），證據一樣只記數量。`
- 把測試數「135 項」改成「〈N〉 項」，並在「主控台視窗回歸測試 5 項，見 E58」之後加「；網頁畫面測試 15 項，見 E59」。

`PROGRESS.md`：
- 測試那一行比照上面修改。
- 「下一步」加第 5 項：`5. 網頁畫面（0.2.6，E59）已在 feature/hands-v2 完成，並通過測試與瀏覽器實測（[evidence](docs/dev/evidence/2026-12-12-web-viewer.md)）。要在正式環境使用，需要推送、合併並更新安裝，待使用者同意。`

- [ ] **Step 4：掃描與提交**

```bash
git add -A
git diff --cached | grep -E "^\+" | grep -v "noreply@anthropic.com" | grep -inE "$PRIVATE_TERMS|@[a-z0-9-]+\.(com|tw|net|org)|ghp_|github_pat"
git commit -m "證據：網頁畫面的打包檢查與瀏覽器實測" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

`PRIVATE_TERMS` 是本機的私人詞清單（以 `|` 分隔），只在本機設定，不能是空的。

Expected: grep 沒有輸出，提交成功。推送、合併與更新正式安裝要另外取得使用者同意，不在這個計畫內。
