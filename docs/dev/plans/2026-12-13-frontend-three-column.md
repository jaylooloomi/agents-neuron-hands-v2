# 網頁畫面改版（三欄工作台）：實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**目標：** 依 [frontendspec](../specs/frontendspec.md) 完整復刻設計圖的三欄工作台。後端補兩項：find 回傳各類型數量、可以篩選未指定領域；網頁靜態檔改成固定清單。版本升為 0.3.1。

**架構：**
- 服務照舊直接提供網頁。
- 頁面改成原生 JavaScript 模組：`src/hands/web/js/*.js` 與一個 `app.css`，沒有建置步驟。
- 純函式不碰 DOM，用 Node 內建測試驗證：文字處理、程式碼標亮、Markdown 解析。
- 畫面只呼叫 v1 讀取 API 與 `GET /v1/sync`。

**技術：**
- FastAPI（既有）。
- 原生 ES modules、CSS container query。
- pytest；Node 24 的 `node --test`，由 pytest 呼叫。
- Lucide 圖示，ISC 授權；使用者已同意下載（2026-12-13）。

## 慣例

- **分支與提交**：
  - 在 `D:/git/cc/agents-neuron-hands-v2` 的 `feature/hands-v2` 分支工作。
  - 每個任務完成後提交，不推送。
  - 提交訊息用繁體中文，最後一行是 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。
- **環境**：
  - Bash 是 Git Bash，先設 `export PYTHONIOENCODING=utf-8`。
  - 檔案一律用 UTF-8 與 LF。
- **測試指令**：`.venv/Scripts/python.exe -m pytest -q`，全部跑完約 5 分鐘；任務中先跑相關的測試檔，提交前再跑全部。
- **repo 是公開的**：
  - 提交前用本機的私人詞清單掃描新增的行。
  - 新增的行不得出現成果標題或內容。
  - 範例資料只用設計圖上的示意文字。
- **程式碼放哪裡**：
  - 後端與測試的完整程式碼列在本計畫。
  - 畫面模組（頁面骨架、CSS、各 UI 模組）的完整程式碼在實作時直接寫進檔案。
  - 本計畫列出它們的介面、DOM 結構、class 名稱與檢查方式，規則以 frontendspec 為準。
- **安全規則**（frontendspec 第 3 節）：
  - 不用 `innerHTML`、`outerHTML`、`insertAdjacentHTML`、`document.write`、`eval`、`new Function`；
  - 不用 `setAttribute("style", …)`；
  - 不寫網址字串 `http://`、`https://`（頁面不連外）。

## 檔案

| 檔案 | 動作 | 職責 |
|---|---|---|
| `src/hands/core/service.py` | 修改 | find：`kind_counts`、`domain_unassigned` |
| `src/hands/api/app.py` | 修改 | `GET /v1/find` 加 `domain_unassigned` 參數 |
| `src/hands/api/web.py` | 修改 | 固定路徑清單：`/`、`/ui/app.css`、`/ui/js/<模組>.js` |
| `src/hands/web/index.html` | 改寫 | 三欄頁面骨架 |
| `src/hands/web/app.css` | 改寫 | token、版面、元件、全文排版、響應式、深色 |
| `src/hands/web/app.js` | 刪除 | 由 `js/main.js` 取代 |
| `src/hands/web/js/text.js` | 新增 | 時間格式、適用情境切句、快捷鍵標示、同步狀態說明（純函式） |
| `src/hands/web/js/highlight.js` | 新增 | 程式碼語言與標亮（純函式） |
| `src/hands/web/js/markdown.js` | 新增 | `parse()`（純函式）與 `render()` |
| `src/hands/web/js/dom.js` | 新增 | `el`、`svgEl`、`copyText` |
| `src/hands/web/js/icons.js` | 新增 | Lucide 路徑資料、自繪 logo、`icon()`、`hydrateIcons()` |
| `src/hands/web/js/labels.js` | 新增 | 中文標籤與對照表 |
| `src/hands/web/js/api.js` | 新增 | API 呼叫 |
| `src/hands/web/js/header.js` | 新增 | 頂部：快捷鍵、同步狀態 |
| `src/hands/web/js/sidebar.js` | 新增 | 左側欄 |
| `src/hands/web/js/list.js` | 新增 | 中欄：結果數、類型數字、卡片 |
| `src/hands/web/js/detail.js` | 新增 | 右欄：抬頭、資訊卡、分頁 |
| `src/hands/web/js/main.js` | 新增 | 狀態、事件、網址、版面切換 |
| `pyproject.toml`、`src/hands/__init__.py` | 修改 | 版本 0.3.1；package-data 加 `js/*.js` |
| `tests/test_find_facets.py` | 新增 | 後端兩項的測試 |
| `tests/test_web_ui.py` | 修改 | 路徑清單、安全規則、同步狀態 |
| `tests/test_web_js.py`、`tests/web/*.test.mjs` | 新增 | 純函式的 Node 測試，由 pytest 呼叫 |
| `scripts/mockup_fixture.py` | 新增 | 在隔離的 HANDS_HOME 建立與設計圖相同的範例資料 |
| api-contract、engineering-decisions（E61）、risks、PROGRESS、evidence | 修改或新增 | 文件與證據 |

---

### Task 1：find 的各類型數量與未指定領域

**Files:**
- Modify: `src/hands/core/service.py`（`find`）、`src/hands/api/app.py`（`find_get`）
- Test: `tests/test_find_facets.py`

- [ ] **Step 1：寫會失敗的測試**

建立 `tests/test_find_facets.py`：

```python
"""find 的各類型數量（kind_counts）與未指定領域（domain_unassigned）：給三欄網頁畫面用（E61）。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from hands.api.app import create_app
from hands.errors import InvalidInput
from helpers import memory, rid


def seed(core):
    def add(key, **fields):
        ids[key] = core.create(memory(**fields))["id"]

    ids = {}
    add("deploy", title="部署前檢查清單", summary="上線前依序確認測試與回滾方式。", keywords=["部署", "上線"],
        kind="procedure", domain="engineering", content_md="## 步驟\n1. 跑測試。\n2. 部署到正式環境。")
    add("venv", title="建立 Python 開發環境", summary="用 uv 建立虛擬環境。", keywords=["Python", "uv"],
        kind="procedure", domain="engineering", content_md="## 具體做法\n執行 uv venv。")
    add("rollback", title="部署後回滾的教訓", summary="部署失敗時要有現成的回滾指令。", keywords=["部署", "回滾"],
        kind="experience", domain="engineering", content_md="## 背景\n部署失敗後找不到回滾指令。")
    add("notes", title="會議記錄要先寫結論", summary="記錄太長沒人讀，結論放最前面。", keywords=["會議", "結論"],
        kind="experience", domain=None, content_md="## 背景\n會議記錄太長。")
    add("lang", title="回覆一律使用繁體中文", summary="使用者指定回覆與文件用繁體中文。", keywords=["繁體中文"],
        kind="preference", domain=None, basis="user_directive", content_md="## 偏好\n使用者明確指定。")
    add("notice", title="部署公告的格式", summary="公告要寫影響範圍與時間。", keywords=["部署", "公告"],
        kind="standard", domain="product", content_md="## 規範\n公告寫影響範圍。")
    return ids


def counts(experience=0, preference=0, standard=0, procedure=0):
    return {"experience": experience, "preference": preference, "standard": standard, "procedure": procedure}


def test_kind_counts_cover_every_kind_without_filters(core):
    seed(core)
    result = core.find({"limit": 50})
    assert result["kind_counts"] == counts(experience=2, preference=1, standard=1, procedure=2)
    assert sum(result["kind_counts"].values()) == result["total"] == 6


def test_kind_counts_follow_the_query_but_ignore_the_kind_filter(core):
    seed(core)
    by_query = core.find({"query": "部署"})
    assert by_query["total"] == 3
    assert by_query["kind_counts"] == counts(experience=1, standard=1, procedure=1)
    only_procedures = core.find({"query": "部署", "kind": "procedure"})
    assert only_procedures["total"] == 1
    assert only_procedures["kind_counts"] == by_query["kind_counts"]


def test_kind_counts_follow_domain_and_disabled(core):
    ids = seed(core)
    assert core.find({"domain": "engineering"})["kind_counts"] == counts(experience=1, procedure=2)
    core.update(ids["notice"], {"request_id": rid(), "expected_revision": 1, "changes": {"status": "disabled"}, "change_reason": "過時"})
    assert core.find({"query": "部署"})["kind_counts"]["standard"] == 0
    assert core.find({"query": "部署", "include_disabled": True})["kind_counts"]["standard"] == 1


def test_kind_counts_are_independent_of_paging(core):
    seed(core)
    first = core.find({"limit": 2})
    second = core.find({"limit": 2, "offset": 2})
    assert first["kind_counts"] == second["kind_counts"] == counts(experience=2, preference=1, standard=1, procedure=2)


def test_domain_unassigned_returns_only_memories_without_domain(core):
    ids = seed(core)
    result = core.find({"domain_unassigned": True, "limit": 50})
    assert {item["id"] for item in result["items"]} == {ids["notes"], ids["lang"]}
    assert result["domain_unassigned"] is True and result["domain"] is None
    assert result["kind_counts"] == counts(experience=1, preference=1)
    assert core.find({})["domain_unassigned"] is False


def test_domain_unassigned_cannot_be_combined_with_domain(core):
    seed(core)
    with pytest.raises(InvalidInput):
        core.find({"domain": "engineering", "domain_unassigned": True})
    with pytest.raises(InvalidInput):
        core.find({"domain_unassigned": "yes"})


def test_find_get_accepts_domain_unassigned(core):
    ids = seed(core)
    with TestClient(create_app(core), base_url="http://127.0.0.1") as client:
        body = client.get("/v1/find", params={"domain_unassigned": "true", "limit": 50}).json()
        assert body["ok"] is True and body["domain_unassigned"] is True
        assert {item["id"] for item in body["items"]} == {ids["notes"], ids["lang"]}
        assert body["kind_counts"]["preference"] == 1
        plain = client.get("/v1/find").json()
        assert plain["domain_unassigned"] is False and sum(plain["kind_counts"].values()) == 6
```

- [ ] **Step 2：確認測試失敗**

執行：`.venv/Scripts/python.exe -m pytest -q tests/test_find_facets.py`
預期：失敗，原因是回應沒有 `kind_counts`，以及 `domain_unassigned` 被當成未知欄位（`invalid_input`）。

- [ ] **Step 3：實作 core**

`src/hands/core/service.py` 的 `find` 改成：

```python
    def find(self, payload: Any) -> dict[str, Any]:
        payload = payload or {}
        if not isinstance(payload, dict):
            raise InvalidInput("請求內容必須是 JSON 物件")
        c = validate.Collector()
        validate.reject_unknown(
            c, payload, ("query", "kind", "domain", "domain_unassigned", "limit", "offset", "include_disabled")
        )
        c.raise_if_any("查找條件無效")
        query = validate.query_text(payload.get("query"))
        kind = payload.get("kind")
        if kind is not None and kind not in KINDS:
            raise InvalidInput(f"kind「{kind}」無效，可用值：{', '.join(KINDS)}", details=[{"field": "kind", "message": "值無效"}])
        limit = validate.positive_int(payload.get("limit", 10), field="limit", minimum=1, maximum=50)
        offset = validate.positive_int(payload.get("offset", 0), field="offset", minimum=0)
        include_disabled = validate.boolean(payload.get("include_disabled"), field="include_disabled", default=False)
        unassigned = validate.boolean(payload.get("domain_unassigned"), field="domain_unassigned", default=False)
        domain_id = None
        domain_value = payload.get("domain")
        if domain_value is not None:
            if unassigned:
                raise InvalidInput(
                    "domain 與 domain_unassigned 不能同時使用",
                    details=[{"field": "domain_unassigned", "message": "不能與 domain 同時使用"}],
                )
            if not isinstance(domain_value, str) or not domain_value.strip():
                raise InvalidInput("domain 必須是領域代碼或名稱", details=[{"field": "domain", "message": "格式無效"}])
            with closing(self.connect()) as conn:
                domain_id = self._resolve_domain(conn, domain_value.strip(), for_write=False)
        phrase = search.analyze(query).phrase if query else ""
        generation = self.cache.generation()
        views, docs = self._corpus()

        def ranked_for(kind_filter: str | None) -> list[tuple[str, float | None]]:
            key = ("find", phrase, kind_filter, domain_id, unassigned, include_disabled)
            ranked = self.cache.get_search(key)
            if ranked is None:
                filtered = [
                    doc
                    for doc in docs
                    if (include_disabled or doc.status == "active")
                    and (kind_filter is None or doc.kind == kind_filter)
                    and (domain_id is None or doc.domain_id == domain_id)
                    and (not unassigned or doc.domain_id is None)
                ]
                ranked = search.rank(filtered, query)
                self.cache.put_search(key, ranked, generation)
            return ranked

        ranked = ranked_for(kind)
        # 各類型數量：同樣的關鍵字、領域與停用條件，但不套用類型，給畫面上「改選別的類型會有幾筆」用（E61）。
        every_kind = ranked if kind is None else ranked_for(None)
        kind_counts = {name: 0 for name in KINDS}
        for memory_id, _ in every_kind:
            view = views.get(memory_id)
            if view is not None:
                kind_counts[view["kind"]] += 1
        total = len(ranked)
        page = ranked[offset : offset + limit]
        items = [dict(views[memory_id], score=score) for memory_id, score in page if memory_id in views]
        return {
            "query": query,
            "kind": kind,
            "domain": domain_id,
            "domain_unassigned": unassigned,
            "include_disabled": include_disabled,
            "total": total,
            "offset": offset,
            "limit": limit,
            "next_offset": offset + limit if offset + limit < total else None,
            "no_match": total == 0,
            "kind_counts": kind_counts,
            "items": items,
        }
```

- [ ] **Step 4：實作 API 參數**

`src/hands/api/app.py` 的 `find_get` 加參數 `domain_unassigned: bool = False`，並在 payload 加上：

```python
        payload: dict[str, Any] = {
            "limit": limit,
            "offset": offset,
            "include_disabled": include_disabled,
            "domain_unassigned": domain_unassigned,
        }
```

- [ ] **Step 5：確認通過，並跑全部測試**

執行：`.venv/Scripts/python.exe -m pytest -q tests/test_find_facets.py` → 7 passed。
再跑全部測試，預期全部通過。

- [ ] **Step 6：提交**

```bash
git add src/hands/core/service.py src/hands/api/app.py tests/test_find_facets.py
git commit -m "find 回傳各類型數量，並可篩選未指定領域（E61）"
```

---

### Task 2：純函式與 Node 測試

**Files:**
- Create: `src/hands/web/js/text.js`、`src/hands/web/js/highlight.js`、`src/hands/web/js/markdown.js`（先只有 `parse`）、`src/hands/web/js/labels.js`
- Test: `tests/web/text.test.mjs`、`tests/web/highlight.test.mjs`、`tests/web/markdown.test.mjs`、`tests/test_web_js.py`

這一段只新增檔案，服務還在提供舊的 `app.js`。

- [ ] **Step 1：pytest 包裝**

建立 `tests/test_web_js.py`：

```python
"""網頁的純函式（文字處理、程式碼標亮、Markdown 解析）用 Node 內建測試執行；沒有 Node 時略過（E61）。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="沒有安裝 Node，略過網頁純函式測試")
def test_web_pure_functions_pass_node_tests():
    tests = sorted(str(path) for path in (ROOT / "tests" / "web").glob("*.test.mjs"))
    assert tests, "找不到 tests/web/*.test.mjs"
    result = subprocess.run(
        [NODE, "--test", *tests], capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=120
    )
    assert result.returncode == 0, result.stdout + result.stderr
```

- [ ] **Step 2：文字處理的測試**

建立 `tests/web/text.test.mjs`：

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { describeSync, formatTime, shortcutLabel, splitSentences } from "../../src/hands/web/js/text.js";

test("適用情境：在句號與分號後切開，括號與引號裡的不切", () => {
  assert.deepEqual(splitSentences("只同步輸入的對戰遊戲（lockstep。rollback）。不適用於伺服器權威的架構。"), [
    "只同步輸入的對戰遊戲（lockstep。rollback）。",
    "不適用於伺服器權威的架構。",
  ]);
  assert.deepEqual(splitSentences("要先備份；再修改。"), ["要先備份；", "再修改。"]);
  assert.deepEqual(splitSentences("使用者說「先做。再看」的時候"), ["使用者說「先做。再看」的時候"]);
  assert.deepEqual(splitSentences("只有一句"), ["只有一句"]);
  assert.deepEqual(splitSentences("  "), []);
  assert.deepEqual(splitSentences(null), []);
});

test("適用情境：有換行或清單符號時照行切，不再切句", () => {
  assert.deepEqual(splitSentences("- 第一項\n- 第二項。還有。\n\n3. 第三項"), ["第一項", "第二項。還有。", "第三項"]);
});

test("時間以本機時間顯示到分鐘", () => {
  assert.equal(formatTime("2026-12-13T00:41:00"), "2026-12-13 00:41");
  assert.equal(formatTime("不是時間"), "不是時間");
  assert.equal(formatTime(""), "");
});

test("快捷鍵：Mac 顯示 ⌘ K，其他系統顯示 Ctrl K", () => {
  assert.equal(shortcutLabel({ platform: "MacIntel" }), "⌘ K");
  assert.equal(shortcutLabel({ userAgentData: { platform: "macOS" } }), "⌘ K");
  assert.equal(shortcutLabel({ platform: "Win32" }), "Ctrl K");
  assert.equal(shortcutLabel({}), "Ctrl K");
});

test("同步狀態的說明", () => {
  assert.deepEqual(describeSync({ enabled: false }), { key: "disabled", label: "未啟用同步", icon: "cloud-off", tone: "muted", spin: false, detail: "" });
  const synced = describeSync({ enabled: true, state: "synced", last_push_ok_at: "2026-12-13T00:41:00" });
  assert.equal(synced.label, "已同步");
  assert.equal(synced.tone, "success");
  assert.equal(synced.detail, "最後一次推送：2026-12-13 00:41");
  const pending = describeSync({ enabled: true, state: "pending_push", last_error_code: "offline" });
  assert.equal(pending.label, "待推送");
  assert.match(pending.detail, /原因：離線/);
  assert.equal(describeSync({ enabled: true, state: "running" }).spin, true);
  assert.equal(describeSync({ enabled: true, state: "behind" }).label, "待同步");
  assert.equal(describeSync({ enabled: true, state: "snapshot_failed" }).tone, "danger");
  assert.equal(describeSync(null).label, "無法取得同步狀態");
});
```

- [ ] **Step 3：程式碼標亮的測試**

建立 `tests/web/highlight.test.mjs`：

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { languageLabel, normalizeLanguage, tokenize } from "../../src/hands/web/js/highlight.js";

const join = (tokens) => tokens.map((token) => token.text).join("");
const pick = (tokens, type) => tokens.filter((token) => token.type === type).map((token) => token.text);

test("語言名稱與標籤", () => {
  assert.equal(normalizeLanguage("sh"), "bash");
  assert.equal(normalizeLanguage("Shell"), "bash");
  assert.equal(normalizeLanguage("ps1"), "powershell");
  assert.equal(normalizeLanguage("py"), "python");
  assert.equal(normalizeLanguage("SQL"), "sql");
  assert.equal(normalizeLanguage("text"), "");
  assert.equal(normalizeLanguage(""), "");
  assert.equal(normalizeLanguage("rust"), "rust");
  assert.equal(languageLabel("bash"), "Bash");
  assert.equal(languageLabel("pwsh"), "PowerShell");
  assert.equal(languageLabel("python"), "Python");
  assert.equal(languageLabel("sql"), "SQL");
  assert.equal(languageLabel("json"), "JSON");
  assert.equal(languageLabel("text"), "");
  assert.equal(languageLabel("rust"), "rust");
});

test("切出來的片段接起來與原文相同", () => {
  const samples = [
    ["-- 範例\nCREATE TABLE t AS\nSELECT * FROM users WHERE name = 'a''b';", "sql"],
    ['echo "$HOME" $PATH # 註解\nfor f in *.txt; do cat "$f"; done', "bash"],
    ["def f(x):\n    return \"a\" # c\n'''多行\n字串'''", "python"],
    ["$env:Path = 'x' # c\nForeach ($i in 1..3) { Write-Output $i }", "powershell"],
    ['{"a": 1, "b": [true, null, -2.5e3]}', "json"],
    ["fn main() {}", "rust"],
    ["", "sql"],
  ];
  for (const [code, lang] of samples) assert.equal(join(tokenize(code, lang)), code);
});

test("SQL：註解、關鍵字、字串", () => {
  const tokens = tokenize("-- 範例\nCREATE TABLE t AS\nSELECT * FROM users WHERE name = 'a';", "sql");
  assert.deepEqual(pick(tokens, "comment"), ["-- 範例"]);
  assert.deepEqual(pick(tokens, "keyword"), ["CREATE", "TABLE", "AS", "SELECT", "FROM", "WHERE"]);
  assert.deepEqual(pick(tokens, "string"), ["'a'"]);
});

test("bash：變數、字串、註解；# 在字中間不是註解", () => {
  const tokens = tokenize('echo "$HOME" $PATH a#b # 註解', "bash");
  assert.deepEqual(pick(tokens, "variable"), ["$PATH"]);
  assert.deepEqual(pick(tokens, "string"), ['"$HOME"']);
  assert.deepEqual(pick(tokens, "comment"), ["# 註解"]);
});

test("Python 與 PowerShell 的關鍵字", () => {
  assert.deepEqual(pick(tokenize("def f(x):\n    return x", "python"), "keyword"), ["def", "return"]);
  const ps = tokenize("Foreach ($i in $list) { $env:Path }", "powershell");
  assert.deepEqual(pick(ps, "keyword"), ["Foreach", "in"]);
  assert.deepEqual(pick(ps, "variable"), ["$i", "$list", "$env:Path"]);
});

test("不支援的語言只有一個純文字片段", () => {
  assert.deepEqual(tokenize("fn main() {}", "rust"), [{ type: "plain", text: "fn main() {}" }]);
});
```

- [ ] **Step 4：Markdown 解析的測試**

建立 `tests/web/markdown.test.mjs`：

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { parse, parseInline } from "../../src/hands/web/js/markdown.js";

const text = (value) => ({ type: "text", text: value });

test("標題與段落", () => {
  assert.deepEqual(parse("## 目標\n內容第一行\n內容第二行\n\n### 小節"), [
    { type: "heading", level: 2, inline: [text("目標")] },
    { type: "paragraph", inline: [text("內容第一行\n內容第二行")] },
    { type: "heading", level: 3, inline: [text("小節")] },
  ]);
});

test("編號清單與巢狀項目、續行與空行", () => {
  const [list] = parse("1. **確認範圍**：說明\n   補充一句\n   - 理由：x\n\n2. 第二步");
  assert.equal(list.type, "list");
  assert.equal(list.items.length, 2);
  const [first, second] = list.items;
  assert.equal(first.marker, "1.");
  assert.equal(first.ordered, true);
  assert.deepEqual(first.inline, [{ type: "strong", text: "確認範圍" }, text("：說明\n補充一句")]);
  assert.equal(first.children.length, 1);
  assert.equal(first.children[0].items[0].ordered, false);
  assert.deepEqual(first.children[0].items[0].inline, [text("理由：x")]);
  assert.deepEqual(second.inline, [text("第二步")]);
});

test("勾選清單", () => {
  const [list] = parse("- [x] 已完成\n- [ ] 未完成");
  assert.deepEqual(list.items.map((item) => [item.task, item.inline]), [
    [true, [text("已完成")]],
    [false, [text("未完成")]],
  ]);
});

test("程式碼區塊：語言、內容，沒有結尾也到文件結束", () => {
  assert.deepEqual(parse("```sql\nSELECT 1;\n```\n後面"), [
    { type: "code", lang: "sql", text: "SELECT 1;" },
    { type: "paragraph", inline: [text("後面")] },
  ]);
  assert.deepEqual(parse("```\na\nb"), [{ type: "code", lang: "", text: "a\nb" }]);
});

test("表格、引言、分隔線", () => {
  assert.deepEqual(parse("| a | b |\n|---|:-:|\n| 1 | **2** |"), [
    { type: "table", rows: [[[text("a")], [text("b")]], [[text("1")], [{ type: "strong", text: "2" }]]] },
  ]);
  assert.deepEqual(parse("> 引言\n> 第二行"), [{ type: "quote", inline: [text("引言\n第二行")] }]);
  assert.deepEqual(parse("上\n\n---\n\n下"), [
    { type: "paragraph", inline: [text("上")] },
    { type: "hr" },
    { type: "paragraph", inline: [text("下")] },
  ]);
});

test("行內語法；HTML 只當文字", () => {
  assert.deepEqual(parseInline("`code` 與 **粗體** 與 [文字](https://example.test) 與 <b>x</b>"), [
    { type: "code", text: "code" },
    text(" 與 "),
    { type: "strong", text: "粗體" },
    text(" 與 "),
    { type: "link", text: "文字", url: "https://example.test" },
    text(" 與 <b>x</b>"),
  ]);
});
```

測試檔裡的網址只在 `tests/` 下，不會被服務提供。

- [ ] **Step 5：確認失敗**

執行：`.venv/Scripts/python.exe -m pytest -q tests/test_web_js.py`
預期：失敗，因為模組還不存在。

- [ ] **Step 6：實作 `labels.js`**

只有常數，沒有 DOM：
- `KIND_ORDER`；`KINDS[kind] = { label, short, icon }`：
  - `experience`：經驗／經驗／`book-open`；
  - `preference`：偏好與習慣／偏好／`sliders-horizontal`；
  - `standard`：規範與標準／規範／`shield-check`；
  - `procedure`：流程／流程／`workflow`。
- `DOMAIN_ICONS`：engineering `code-xml`、research `flask-conical`、product `box`、market `megaphone`、business `briefcase`、management `users`、operations `settings`。
  - 另有 `DOMAIN_FALLBACK_ICON = "tag"`、`UNASSIGNED_ICON = "circle-dashed"`、`UNASSIGNED = "__unassigned__"`。
- `BASIS`：
  - `observation`：實際觀察，`eye`；
  - `user_directive`：使用者要求，`user`；
  - `inference`：AI 推論，`sparkles`。
  - 另附 tone：`observation`、`directive`、`inference`。
- `VERIFICATION`：
  - `unverified`：未驗證，`circle-check`，outline；
  - `verified`：已驗證，`circle-check`，實心，success；
  - `disputed`：有爭議，`shield-exclamation-point`，danger。
- `STATUS`：
  - `active`：啟用，`circle-check`，實心，success；
  - `disabled`：停用，`circle-pause`，muted。
- `SYNC_STATES`：依 frontendspec 5.2 的表；`SYNC_ERRORS`：offline 離線、auth 認證失敗、remote_missing 找不到遠端、remote_diverged 遠端分歧、push_failed 推送失敗。
- `FIELD_LABELS`：沿用舊 app.js；`AGENT_TOOLS = { "claude-code": "Claude Code" }`。

- [ ] **Step 7：實作 `text.js`**

- `formatTime(iso)`：同舊 app.js。
- `splitSentences(text)`：
  1. 去掉前後空白，空字串回 `[]`。
  2. 有換行時，每一行去掉開頭的 `-`、`*`、`+` 或 `1.`、`1)` 再去空白，略過空行，不再切句。
  3. 沒有換行時逐字掃描，用深度計數略過成對的括號與引號：`（）`、`()`、`「」`、`『』`、`[]`、`【】`、`“”`。深度為 0 時，遇到 `。`、`；`、`;` 就切開，標點留在前一句。
  4. 每句去空白，去掉空句。
- `shortcutLabel(nav)`：看 `nav.userAgentData?.platform` 或 `nav.platform`，含 `mac`（不分大小寫）就回 `"⌘ K"`，否則回 `"Ctrl K"`。
- `describeSync(sync)`：
  - 參數是 `GET /v1/sync` 回應裡的 `sync`；
  - 回傳 `{ key, label, icon, tone, spin, detail }`。
  - `detail`：
    - 有 `last_push_ok_at` 時為「最後一次推送：<時間>」；
    - 有 `last_error_code` 時再加「原因：<中文>」，用「；」連接。

- [ ] **Step 8：實作 `highlight.js`**

- `normalizeLanguage(info)`：
  - 先取第一個字、轉小寫。
  - 對照：`sh`、`shell`、`zsh`、`console`、`bash` → `bash`；`ps1`、`pwsh`、`powershell` → `powershell`；`py`、`python` → `python`；`sql` → `sql`；`json` → `json`。
  - `text`、`txt`、`plain`、空字串 → `""`；其他照原樣。
- `languageLabel(info)`：
  - 五種語言依序顯示 Bash、PowerShell、Python、SQL、JSON；
  - `""` 不顯示標籤；
  - 其他語言顯示原字。
- `tokenize(code, info)`：
  - 支援的語言各有一組 `[type, RegExp]` 規則，用 sticky（`y`）旗標從目前位置比對。
  - 先比中的規則勝出；都沒比中時吃一個字當 `plain`，相鄰的 `plain` 合併。
  - 不支援的語言回 `[{ type: "plain", text: code }]`；空字串回 `[]`。
- 各語言的規則：
  - **bash**：
    - comment：`(?<=^|\s)#[^\n]*`；
    - string：`"(?:\\.|[^"\\])*"`、`'[^']*'`；
    - variable：`\$\{[^}\n]*\}|\$[A-Za-z_]\w*|\$[0-9@#?$!*-]`；
    - keyword：`if then else elif fi for in do done while until case esac function return export local set unset echo cd exit source`；
    - number：`\b\d+(?:\.\d+)?\b`。
  - **powershell**：
    - comment：`<#[\s\S]*?#>`、`#[^\n]*`；
    - string：雙引號，以反引號跳脫；單引號，以兩個單引號跳脫；
    - variable：`\$(?:\{[^}]*\}|[A-Za-z_][\w:]*)`；
    - keyword，不分大小寫：`if else elseif foreach for while do switch function param return try catch finally throw in begin process end break continue`；
    - number。
  - **python**：
    - comment：`#[^\n]*`；
    - string：三引號字串、單行字串，可加 `r b f u` 前綴；
    - keyword：Python 3 的保留字；
    - number。
  - **sql**：
    - comment：`--[^\n]*`、`/\*[\s\S]*?\*/`；
    - string：單引號，以兩個單引號跳脫；
    - keyword，不分大小寫：`select from where and or not insert into values update set delete create table view index as on join left right inner outer group by order having limit offset union all distinct drop alter add column primary key foreign references null is in exists case when then else end begin commit rollback transaction with default unique check if`；
    - number。
  - **json**：
    - string：`"(?:\\.|[^"\\])*"`；
    - keyword：`true false null`；
    - number：`-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b`。
- 關鍵字規則用 `\b(?:…)\b`。

- [ ] **Step 9：實作 `markdown.js` 的 `parse` 與 `parseInline`**

- 輸入先把 `\r\n`、`\r` 轉成 `\n`。
- **區塊**，依序判斷：
  - 程式碼圍欄：`^\s*(`{3,}|~{3,})(.*)$`，`lang` 取圍欄後的第一個字。
  - 標題：`^(#{1,6})\s+(.*)$`。
  - 分隔線：`^\s*(-{3,}|\*{3,}|_{3,})\s*$`。
  - 表格：連續的 `^\s*\|` 行，去掉分隔行。
  - 引言：連續的 `^\s*>` 行。
  - 清單：`^(\s*)([-*+]|\d+[.)])\s+(.*)$`。
  - 其他非空行併成段落，段落內保留換行。
- **清單**：
  - 用縮排建立巢狀：縮排比目前項目深，就成為它的子清單；最多三層。
  - 清單內縮排 ≥ 2 的非清單行，是上一項的續行，以換行接上。
  - 空行後如果下一個非空行還是清單行，同一份清單繼續；否則結束。
  - 項目的形狀是 `{ marker, ordered, task, inline, children }`：
    - `task`：`[x]`、`[X]` 為 true，`[ ]` 為 false，不是勾選項目時為 null；
    - `ordered`：看項目自己的符號是不是數字。
  - 清單節點是 `{ type: "list", items }`。
- **行內**：`parseInline(text)` 依序比對 `` `code` ``、`**粗體**`、`[文字](網址)`，其他都是 `text`，HTML 也是文字。

- [ ] **Step 10：確認通過**

執行：`.venv/Scripts/python.exe -m pytest -q tests/test_web_js.py` → 1 passed（Node 那邊全部通過）。
再跑全部測試，預期全部通過。

- [ ] **Step 11：提交**

```bash
git add src/hands/web/js tests/web tests/test_web_js.py
git commit -m "網頁純函式：文字處理、程式碼標亮、Markdown 解析與 Node 測試"
```

---

### Task 3：圖示與 DOM 小工具

**Files:**
- Create: `src/hands/web/js/dom.js`、`src/hands/web/js/icons.js`
- Test: `tests/web/icons.test.mjs`

- [ ] **Step 1：測試**

建立 `tests/web/icons.test.mjs`：

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { ICONS } from "../../src/hands/web/js/icons.js";
import { KINDS, DOMAIN_ICONS, BASIS, VERIFICATION, STATUS, SYNC_STATES } from "../../src/hands/web/js/labels.js";

const ALLOWED = new Set(["path", "circle", "rect", "line", "polyline", "polygon", "ellipse"]);

test("每個圖示只用安全的圖形與屬性", () => {
  for (const [name, shapes] of Object.entries(ICONS)) {
    assert.ok(shapes.length > 0, name);
    for (const [tag, attrs] of shapes) {
      assert.ok(ALLOWED.has(tag), `${name}: ${tag}`);
      for (const value of Object.values(attrs)) assert.match(String(value), /^[0-9A-Za-z .,\-]+$/, `${name}: ${value}`);
    }
  }
});

test("對照表用到的圖示都存在", () => {
  const used = [
    ...Object.values(KINDS).map((kind) => kind.icon),
    ...Object.values(DOMAIN_ICONS),
    ...[BASIS, VERIFICATION, STATUS, SYNC_STATES].flatMap((map) => Object.values(map).map((entry) => entry.icon)),
    "layers", "search", "chevron-right", "chevron-down", "copy", "check", "info", "panel-left", "arrow-left", "x", "tag", "circle-dashed", "chart-no-axes-column",
  ];
  for (const name of used) assert.ok(ICONS[name], name);
});

test("icons.js 附上 Lucide 的 ISC 授權全文", () => {
  const source = readFileSync(new URL("../../src/hands/web/js/icons.js", import.meta.url), "utf8");
  assert.match(source, /ISC License/);
  assert.match(source, /Lucide/);
});
```

- [ ] **Step 2：產生 `icons.js`**

- 用暫存資料夾裡已下載的 34 個 SVG 與 LICENSE，以一次性的轉換腳本產生 `ICONS`。腳本放在暫存區，不進 repo。
- 轉換規則：
  - 只接受上面 7 種圖形；
  - 屬性只保留 `d cx cy r x y width height rx ry x1 y1 x2 y2 points`；
  - 值必須符合 `^[0-9A-Za-z .,\-]+$`；
  - 檔案超過 5 KB、或含 `<!DOCTYPE`、`<!ENTITY` 就拒絕。
- 檔頭寫：
  - 來源（Lucide 官方 GitHub 儲存庫 lucide-icons/lucide，2026-12-13 下載，不寫網址）；
  - ISC 授權全文。
- 兩個圖示在上游已更名：警告用 `triangle-exclamation-point`，有爭議用 `shield-exclamation-point`。
- logo 是自繪的實心手形，不是 Lucide 的圖示：手掌、四指與拇指都用圓角矩形組成，`fill="currentColor"`。

- [ ] **Step 3：`dom.js` 與 `icons.js` 的函式**

- **`dom.js`**：
  - `el(tag, props, ...children)`：同舊 app.js，另外支援：
    - `className`；
    - `text`；
    - `dataset`（物件）；
    - 其他屬性。
    - 不接受 `style`，遇到就丟錯。
  - `svgEl(tag, attrs, ...children)`：用 `createElementNS`。
  - `copyText(text, { button, selectNode, hint })`：
    - 成功：`button` 的圖示換成 `check`，`aria-label` 與提示改成「已複製」，2 秒後還原。
    - 失敗：選取 `selectNode` 的文字，`hint` 顯示「請按 Ctrl+C 複製」。
    - 寫入剪貼簿用 `navigator.clipboard.writeText`，並先檢查 `window.isSecureContext`。
- **`icons.js`**：
  - `icon(name, { size = 20, className, filled = false, label })`：
    - 回傳 `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">`。
    - `filled`：第一個圖形填滿，其餘加上 class `icon-knockout`（CSS 讓它變白）。
    - 沒有 `label` 時加 `aria-hidden="true"`；有 `label` 時加 `role="img"` 與 `aria-label`。
  - `logo(size)`：自繪手形。
  - `hydrateIcons(root)`：把 `[data-icon]` 元素換成對應的圖示。

- [ ] **Step 4：通過並提交**

執行：`.venv/Scripts/python.exe -m pytest -q tests/test_web_js.py` → 通過。

```bash
git add src/hands/web/js/dom.js src/hands/web/js/icons.js tests/web/icons.test.mjs
git commit -m "網頁圖示：Lucide 路徑資料（ISC）與自繪 logo"
```

---

### Task 4：新版頁面：骨架、頂部、左側欄、中欄

**Files:**
- Modify: `src/hands/api/web.py`、`pyproject.toml`（package-data）、`tests/test_web_ui.py`
- Rewrite: `src/hands/web/index.html`、`src/hands/web/app.css`
- Delete: `src/hands/web/app.js`
- Create: `src/hands/web/js/api.js`、`header.js`、`sidebar.js`、`list.js`、`detail.js`（先只有佔位）、`main.js`

- [ ] **Step 1：改寫 `tests/test_web_ui.py` 的網頁部分**

- **固定清單**：用 `from hands.api.web import ASSETS, JS_MODULES` 取得清單，逐一檢查狀態碼、Content-Type 與安全標頭。
- **清單與檔案一致**：用 `importlib.resources.files("hands.web")` 走訪所有 `.html`、`.css`、`.js`，略過 `__init__.py` 與 `__pycache__`，集合要等於清單裡的檔名。
- **清單外回 404**：`/ui/`、`/ui/app.js`、`/ui/js/`、`/ui/js/x.js`、`/ui/__init__.py`、`/index.html`。
- **只載入清單內的檔案**：
  - 頁面只引用 `/ui/app.css` 與 `/ui/js/main.js`；
  - 每個 JS 的 `from "./x.js"` 都在 `JS_MODULES` 裡；
  - 所有檔案都沒有 `http://`、`https://`。
- **安全規則**：所有 JS 合起來檢查：
  - 有 `purpose: "maintenance"`，沒有 `"task"`；
  - 沒有 `innerHTML`、`outerHTML`、`insertAdjacentHTML`、`document.write`、`eval(`、`new Function`、`setAttribute("style"`；
  - HTML 沒有 `style=`。
- **同步狀態**（取代原本的 `test_header_uses_only_sqlite_data`）：
  - JS 有 `/v1/sync`，沒有 `/v1/health`；
  - 唯一的 `method: "POST"` 是讀全文的 `/v1/get`。
- **建議 prompt**：所有 JS 合起來，含 `suggested_prompt`、`建議 prompt`、`navigator.clipboard.writeText`、`已複製`、`請按 Ctrl+C 複製`、`還沒有建議 prompt`；CSS 含 `.prompt-text` 與 `.copy-button`。
- **授權聲明**：`icons.js` 含 `ISC License`。
- `hands ui` 的四個測試不變。

- [ ] **Step 2：確認失敗**

執行：`.venv/Scripts/python.exe -m pytest -q tests/test_web_ui.py`
預期：失敗（還沒有清單與新檔案）。

- [ ] **Step 3：`web.py` 改成固定清單**

```python
# 頁面用到的 JS 模組；新增模組時要加在這裡（測試會檢查清單與檔案一致）。
JS_MODULES = ("main", "api", "dom", "icons", "labels", "text", "header", "sidebar", "list", "detail", "markdown", "highlight")

# 路徑 → (套件內的檔名, media type)。清單寫死，沒有路徑參數（E61）。
ASSETS = {
    "/": ("index.html", "text/html"),
    "/ui/app.css": ("app.css", "text/css"),
    **{f"/ui/js/{name}.js": (f"js/{name}.js", "text/javascript") for name in JS_MODULES},
}


def read_asset(name: str) -> bytes:
    return resources.files("hands.web").joinpath(*name.split("/")).read_bytes()
```

另外兩處修改：
- docstring 改成「固定清單」。
- `pyproject.toml`：`"hands.web" = ["*.html", "*.css", "js/*.js"]`。

- [ ] **Step 4：`index.html`**

頁面骨架如下；圖示用 `<span data-icon="名稱"></span>`，由 `hydrateIcons` 換成 SVG。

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
<script type="module" src="/ui/js/main.js"></script>
</head>
<body>
<div class="app" id="app" data-view="list">
  <header class="topbar">
    <button class="drawer-toggle" id="drawer-toggle" type="button" aria-controls="sidebar" aria-expanded="false">
      <span data-icon="panel-left"></span><span>篩選</span></button>
    <div class="brand"><span class="brand-logo" id="brand-logo"></span><span class="brand-name">hands</span><span class="brand-tag">v2</span></div>
    <span class="brand-divider" aria-hidden="true"></span>
    <p class="tagline">個人的可重用工作經驗、習慣、標準與流程庫（人與 AI 協作）</p>
    <div class="global-search" role="search">
      <span data-icon="search"></span>
      <input id="global-q" type="search" placeholder="搜尋標題、摘要或全文…" aria-label="搜尋成果" autocomplete="off">
      <kbd class="shortcut" id="shortcut"></kbd>
    </div>
    <div class="sync has-tip" id="sync" tabindex="0" role="status"></div>
  </header>
  <p id="banner" class="banner" role="alert" hidden></p>
  <div class="columns">
    <nav class="sidebar" id="sidebar" aria-label="瀏覽">
      <button type="button" class="nav-item nav-home" id="nav-home"><span data-icon="layers"></span><span class="nav-label">成果庫</span></button>
      <h2 class="nav-heading">依類型瀏覽</h2>
      <ul class="nav-list" id="nav-kinds"></ul>
      <hr class="nav-divider">
      <h2 class="nav-heading">依領域瀏覽</h2>
      <ul class="nav-list" id="nav-domains"></ul>
      <hr class="nav-divider">
      <div class="nav-check">
        <label><input type="checkbox" id="include-disabled"> 包含停用項目</label>
        <span class="has-tip" tabindex="0" aria-describedby="disabled-tip"><span data-icon="info"></span>
          <span class="tip" role="tooltip" id="disabled-tip">勾選後，也列出已停用（被取代或過時）的成果</span></span>
      </div>
    </nav>
    <div class="scrim" id="scrim" hidden></div>
    <section class="list-pane" id="list-pane" aria-label="成果清單">
      <h2 class="pane-title">搜尋與篩選</h2>
      <div class="list-search"><span data-icon="search"></span>
        <input id="q" type="search" placeholder="搜尋標題、摘要或全文…" aria-label="搜尋成果" autocomplete="off"></div>
      <div class="filters">
        <label class="select-field"><span>類型：</span><select id="kind"><option value="">全部</option></select><span data-icon="chevron-down"></span></label>
        <label class="select-field"><span>領域：</span><select id="domain"><option value="">全部</option></select><span data-icon="chevron-down"></span></label>
      </div>
      <div class="result-row"><p class="result-count" id="result-count" aria-live="polite"></p><div class="kind-counts" id="kind-counts"></div></div>
      <p class="pane-error" id="list-error" role="alert" hidden></p>
      <ol class="cards" id="list"></ol>
      <div class="list-end" id="list-end"><button class="more" id="more" type="button" hidden>載入更多</button></div>
    </section>
    <section class="detail-pane" id="detail-pane" aria-label="成果內容">
      <button type="button" class="back" id="back" hidden><span data-icon="arrow-left"></span>返回清單</button>
      <article class="detail" id="detail"></article>
    </section>
  </div>
</div>
</body>
</html>
```

- [ ] **Step 5：`app.css`**

**token**：照 frontendspec 5.1 的表，淺色寫在 `:root`，深色寫在 `@media (prefers-color-scheme: dark)`。另外加：
- `--on-solid: #FFFFFF`；
- `--radius-sm: 6px`、`--radius: 8px`、`--radius-lg: 10px`；
- `--header-h: 72px`；
- 字型堆疊。

**區塊與 class**：

| 區塊 | class |
|---|---|
| 頂部 | `.topbar`、`.brand`、`.brand-tag`、`.brand-divider`、`.tagline`、`.global-search`、`.shortcut`、`.sync`（`data-tone`）、`.tip`／`.has-tip`（hover 與 focus-within 時顯示）、`.drawer-toggle` |
| 欄位 | `.columns`（grid：248px 424px minmax(0,1fr)，高 `calc(100dvh - var(--header-h))`，三欄各自 `overflow:auto`） |
| 左側欄 | `.sidebar`、`.nav-item`（`aria-current="true"` 時淺藍底）、`.nav-icon`（`data-tone` 用類型顏色）、`.nav-count`、`.nav-heading`、`.nav-divider`、`.nav-check` |
| 中欄 | `.pane-title`、`.list-search`、`.filters`、`.select-field`（`appearance:none`，chevron 圖示絕對定位）、`.result-row`、`.kind-count`（`data-kind`、`aria-pressed`、`data-empty`）、`.cards`、`.card`（`aria-current` 時 2px 藍框、淺藍底）、`.card-badges`、`.card-title`（兩行截斷）、`.card-summary`（兩行截斷）、`.card-chevron`、`.more`、`.pane-error` |
| 徽章 | `.badge`；`.badge-kind[data-kind]`（類型顏色）、`.badge-domain`、`.badge-off` |
| 右欄 | `.detail-pane`（`container-type: inline-size`）、`.placeholder`；其他見 Task 5 |
| 動態 | `.spin`（旋轉）；`@media (prefers-reduced-motion: reduce)` 時關閉動畫與轉場 |

**響應式**（frontendspec 5.8）：
- `@media (max-width: 1199px)`：
  - `.columns` 改為 360px 與 1fr；
  - `.sidebar` 改成 `position: fixed` 的抽屜，平常 `transform: translateX(-100%)`；
  - `.app[data-drawer="open"]` 時滑出，並顯示 `.scrim`；
  - 顯示 `.drawer-toggle`。
- `@media (max-width: 899px)`：
  - `.columns` 改成一欄，頁面自然捲動；
  - `.app[data-view="list"] .detail-pane`、`.app[data-view="detail"] .list-pane` 隱藏；
  - `.tagline`、`.list-search` 隱藏；
  - 顯示 `.back`。

- [ ] **Step 6：`api.js`**

- `api(path, options)`：沿用舊 app.js 的錯誤處理與訊息。
- `getOverview(includeDisabled)` → `GET /v1/overview?include_disabled=`。
- `findMemories({ q, kind, domain, includeDisabled, offset })`：
  - `domain === UNASSIGNED` 時送 `domain_unassigned=true`，不送 `domain`；
  - `limit` 固定 50。
- `getMemory(id)` → `POST /v1/get`，`{ ids: [id], purpose: "maintenance" }`。
- `getRevisions(id)` → `GET /v1/memories/{id}/revisions`。
- `getSync()` → `GET /v1/sync`，回傳 `body.sync`。

- [ ] **Step 7：`header.js`**

- `initHeader({ onShortcut })`：
  - `#shortcut` 顯示 `shortcutLabel(navigator)`；
  - 換上 logo；
  - 綁定 Ctrl+K 與 ⌘K：`preventDefault`，聚焦 `#global-q` 並選取文字。
- `renderSync(view)`：
  - `#sync` 放圖示與文字，`data-tone` 設成 `view.tone`；
  - `view.spin` 時圖示加 `.spin`；
  - 有 `detail` 時加上 `.tip`。
- `startSync(load)`：
  - 立刻執行一次；
  - 之後每 60 秒，在 `document.visibilityState === "visible"` 時執行；
  - `visibilitychange` 變成 visible 時也執行。
  - 失敗時顯示 `describeSync(null)`。

- [ ] **Step 8：`sidebar.js`**

- `renderSidebar({ overview, state, onKind, onDomain, onHome })`：
  - **類型**：`#nav-kinds` 依 `KIND_ORDER` 建項目，每項是：

    ```html
    <li><button class="nav-item" data-kind="experience" aria-current="true|false">
      圖示 <span class="nav-label">經驗</span> <span class="nav-count">79</span></button></li>
    ```

  - **領域**：`#nav-domains` 依 `overview.by_domain` 的順序建項目，規則：
    - 啟用中的領域都列出；
    - 停用的領域，`count > 0` 才列，名稱加「（已停用）」；
    - `code === null` 且 `count > 0` 時，最後列「未指定」，值為 `UNASSIGNED`。
  - **成果庫**：`#nav-home` 在沒有類型與領域篩選時加上 `aria-current="true"`。
  - **事件**：點類型或領域時呼叫 `onKind(kind)`、`onDomain(code)`；再點一次已選的項目，傳入 `""` 取消篩選。

- [ ] **Step 9：`list.js`**

- `renderCount(total)`：`#result-count` 顯示「共 N 筆結果」。
- `renderKindCounts(kindCounts, state, onKind)`：
  - 四個 `button.kind-count`，`data-kind` 為類型，文字是 `KINDS[k].short` 加數字；
  - 選取中的加 `aria-pressed="true"`，數字為 0 的加 `data-empty`。
- `card(item, selected)`：結構如下。

  ```html
  <li><a class="card" href="#ID" data-id="ID" aria-current="true?">
    <span class="card-badges"><span class="badge badge-kind" data-kind="procedure">圖示 流程</span><span class="badge badge-domain">工程</span>[<span class="badge badge-off">停用</span>]</span>
    <span class="card-title" title="完整標題">標題</span>
    <span class="card-summary">摘要</span>
    <span class="card-chevron">圖示</span></a></li>
  ```

- `renderCards(items, { append, selected })`、`markSelected(id)`。
- `renderEmpty(onClear)`：顯示「沒有符合的成果。」與「清除篩選」按鈕。

- [ ] **Step 10：`main.js` 與佔位的 `detail.js`**

- **`detail.js`**：先只有 `renderPlaceholder(text)`，在 Task 5 完成。
- **`main.js` 的狀態**：`{ q, kind, domain, includeDisabled, selected, tab: "content", next, overview, listSeq, detailSeq }`。
- **啟動**：
  1. `hydrateIcons(document)`；
  2. `initHeader`；
  3. 填類型下拉；
  4. `loadOverview()`：
     - 用 `include_disabled = 勾選框` 取 overview；
     - 填領域下拉（含「未指定」）；
     - `renderSidebar`。
  5. `loadList()`；
  6. `startSync(getSync)`；
  7. 網址有 `#ID` 時讀詳情。
- **搜尋**：
  - `#global-q` 與 `#q` 雙向同步：一邊輸入就更新另一邊的值；
  - 停止輸入 300 毫秒後才 `loadList()`；
  - 按 Esc 清空並查詢。
- **篩選**：
  - `setKind`、`setDomain`：同步下拉、側欄與四色數字，然後 `loadList()`。
  - `goHome`：清空關鍵字、類型與領域。
- **`loadList(append)`**：
  - 沿用序號機制，丟掉過時的回應。
  - 結果顯示：`renderCount`、`renderKindCounts`、`renderCards`。
  - 沒有結果時 `renderEmpty`。
  - 有下一頁時，用 `IntersectionObserver` 觀察 `#list-end`，進入畫面就載下一頁。
  - 失敗時在 `#list-error` 顯示訊息，並顯示「載入更多」。
- **包含停用**：勾選框改變時重抓 overview 與清單。

- [ ] **Step 11：通過、看畫面、提交**

1. 跑全部測試，預期全部通過。
2. 用內建瀏覽器開隔離環境的服務（Task 8 的範例資料，或先用測試資料）看一次：
   - 頂部、側欄、中欄都出現；
   - 篩選與搜尋有作用；
   - 四色數字跟著搜尋改變。

```bash
git rm src/hands/web/app.js
git add src/hands/api/web.py pyproject.toml src/hands/web tests/test_web_ui.py
git commit -m "網頁改版：三欄骨架、頂部、左側欄與清單"
```

---

### Task 5：右欄詳情與全文排版

**Files:**
- Modify: `src/hands/web/js/detail.js`、`src/hands/web/js/markdown.js`（加 `render`）、`src/hands/web/js/main.js`、`src/hands/web/app.css`

- [ ] **Step 1：`markdown.js` 的 `render(blocks)`**

依 frontendspec 5.6 的規則轉成 DocumentFragment：

| 節點 | DOM |
|---|---|
| `heading` 1–2 | `h3.md-section` |
| `heading` 3 | `h4.md-sub` |
| `heading` 4–6 | `p.md-strong` |
| `paragraph` | `p` |
| `list` | `ol.md-list` 或 `ul.md-list`，依第一項的符號決定 |
| 編號項目 | `li.md-step`：`span.md-num`（數字，去掉 `.` 與 `)`）與 `div.md-item`（行內內容與子清單） |
| 項目符號 | `li.md-bullet` |
| 勾選項目 | `li.md-task`：`span.md-check`，`data-checked` 標示勾選，勾選時放 `check` 圖示 |
| `code` | 程式碼卡，見下方 |
| `table` | `div.table-wrap > table`，第一列 `th` |
| `quote` | `blockquote` |
| `hr` | `hr.md-hr` |
| 行內 | `code`、`strong`；`link` 顯示「文字（網址）」的純文字 |

程式碼卡：

```html
<figure class="code-card">
  <figcaption class="code-head"><span class="code-lang">SQL</span><button class="copy-button" type="button" aria-label="複製程式碼">copy 圖示</button></figcaption>
  <pre class="code-body"><code><span class="tok-keyword">SELECT</span>…</code></pre>
</figure>
```

- 片段的 class：`tok-comment`、`tok-keyword`、`tok-string`、`tok-number`、`tok-variable`；`plain` 是文字節點。
- 複製按鈕用 `copyText(原文, …)`。

- [ ] **Step 2：`detail.js`**

`renderDetail(memory, revisions, { tab, onTab })` 依 frontendspec 5.5 建立：

```html
<div class="detail-head">
  <div class="head-main">
    <p class="card-badges">類型徽章 領域徽章</p>
    <h2 class="detail-title">標題</h2>
    <p class="pills">
      <span class="pill" data-tone="version">第 N 版</span>
      <span class="pill" data-tone="success">圖示 啟用</span>
      <span class="pill" data-tone="outline">圖示 未驗證</span>
      <span class="pill" data-tone="observation">圖示 實際觀察</span>
      <span class="pill pill-plain">圖示 任務使用：N 次</span>
    </p>
    <p class="ids">ID <code>…</code><button class="copy-button" aria-label="複製 ID">…</button>・建立 …・更新 …</p>
  </div>
  <dl class="meta-box"><div><dt>狀態</dt><dd>啟用</dd></div>…依據、版本、任務使用…</dl>
</div>
<div class="info-card">
  <div class="info-row"><div class="info-label">摘要</div><div class="info-value">…</div></div>
  <div class="info-row"><div class="info-label">適用情境</div><ul class="info-bullets">…splitSentences…</ul></div>
  <div class="info-row"><div class="info-label">關鍵字</div><div class="keywords"><span class="keyword">…</span></div></div>
  <div class="info-row prompt-row"><div class="info-label">建議 prompt</div>
    <div class="prompt-box" data-collapsed="true"><pre class="prompt-text">…</pre><button class="copy-button prompt-copy" aria-label="複製建議 prompt">…</button></div>
    <button class="link-button prompt-toggle" hidden>展開全部</button><span class="copy-hint" role="status"></span></div>
</div>
<div class="tabs" role="tablist">
  <button role="tab" id="tab-content" aria-selected="true" aria-controls="panel">全文</button>
  <button role="tab" id="tab-sources" aria-selected="false" aria-controls="panel" tabindex="-1">來源</button>
  <button role="tab" id="tab-history" aria-selected="false" aria-controls="panel" tabindex="-1">歷史</button>
</div>
<div class="tab-panel md" id="panel" role="tabpanel" aria-labelledby="tab-content">…</div>
```

- **建議 prompt 的展開**：插入畫面後用 `requestAnimationFrame` 量 `scrollHeight`。超過 4 行才顯示「展開全部」；展開後改成「收合」。
- **沒有 prompt 時**：流程與經驗顯示 `p.muted`「還沒有建議 prompt。」；偏好與規範沒有 prompt 時不顯示這一列。
- **來源分頁**：
  - 每個來源一張 `div.source-card`：
    - 第一行：對話標題，沒有時顯示 session ID；
    - 第二行 `small`：宿主（以 `AGENT_TOOLS` 顯示）、session ID、位置。
  - 下方「相關成果」：
    - outgoing 的 derived_from 顯示「整併自」；
    - incoming 的顯示「已整併進」；
    - 連結是 `a.ref`，`href="#ID"`。
- **歷史分頁**：`ol.timeline`，由新到舊，每版一個 `li`：
  - `span.pill[data-tone=version]` 第 N 版、時間、狀態；
  - 修改原因；
  - 「改了：…」。
- **切換分頁**：
  - 呼叫 `onTab(name)`，由 main 記住。
  - 鍵盤：←、→、Home、End。

- [ ] **Step 3：`main.js` 接上詳情**

- `showDetail(id)`：同時送 `getMemory` 與 `getRevisions`，丟掉過時回應，然後 `renderDetail`。
- 選取的卡片加上 `aria-current`；換一筆時右欄捲回頂端。
- 找不到時顯示「找不到成果 ID。」；錯誤時顯示訊息。

- [ ] **Step 4：CSS**

加上這些 class 的樣式，值照 frontendspec 5.1 與 5.5–5.6：
- 抬頭：`.detail-head`、`.head-main`、`.detail-title`、`.pills`、`.pill`（`data-tone`：version、success、outline、danger、muted、observation、directive、inference）、`.pill-plain`、`.ids`、`.meta-box`；
- 資訊卡：`.info-card`、`.info-row`、`.info-label`、`.info-value`、`.info-bullets`、`.keywords`、`.keyword`、`.prompt-box`、`.prompt-text`、`.prompt-toggle`、`.copy-button`、`.copy-hint`；
- 分頁：`.tabs`（`position: sticky; top: 0`）、`[role=tab]`、`.tab-panel`；
- 全文：`.md-section`、`.md-sub`、`.md-strong`、`.md-list`、`.md-step`、`.md-num`、`.md-item`、`.md-bullet`、`.md-task`、`.md-check`、`.code-card`、`.code-head`、`.code-lang`、`.code-body`、`.tok-*`、`.table-wrap`、`.md-hr`；
- 來源與歷史：`.source-card`、`.timeline`、`.ref`。

另外：
- 用 `@container (max-width: 759px)` 讓 `.meta-box` 移到膠囊下方。
- 用 `@container (max-width: 559px)` 讓資訊卡的標籤移到內容上方。

- [ ] **Step 5：通過、看畫面、提交**

1. 跑全部測試，預期全部通過。
2. 用內建瀏覽器看：抬頭、資訊卡、三個分頁、程式碼卡與複製都正常。

```bash
git add src/hands/web
git commit -m "網頁改版：右欄詳情、分頁與全文排版"
```

---

### Task 6：互動、窄版與無障礙

**Files:**
- Modify: `src/hands/web/js/main.js`、`src/hands/web/js/list.js`、`src/hands/web/app.css`

- [ ] **Step 1：互動**

- **清單**：卡片上按 ↑、↓ 移動焦點；Enter 由連結本身開啟。
- **自動選取**：
  - 條件：第一次載入、網址沒有 `#ID`、`matchMedia("(min-width: 900px)")` 成立。
  - 做法：清單回來後用 `history.replaceState` 寫入第一筆的 `#ID`，再 `showDetail`。
- **換篩選**：右欄維持原本那一筆。
- **抽屜**（寬度未滿 1200px）：
  - 打開：`#drawer-toggle` 切換 `.app[data-drawer="open"]` 與 `aria-expanded`；焦點移到側欄第一個項目；`.list-pane`、`.detail-pane` 設 `inert`。
  - 關閉：Esc、點 `.scrim`，或選了類型、領域；關閉後焦點回到按鈕。
- **一欄版面**（寬度未滿 900px）：
  - 有選取時 `data-view="detail"`；
  - 「← 返回清單」：如果是從清單點進來的，用 `history.back()`；否則清空網址的 `#ID` 並回到清單。

- [ ] **Step 2：無障礙檢查**

- 每個可以點的元素都看得到焦點框：2px 藍色 outline，偏移 2px。
- 卡片與導覽項目用 `aria-current`；四色數字用 `aria-pressed`；結果數用 `aria-live`。
- 圖示按鈕都有 `aria-label`。

- [ ] **Step 3：通過並提交**

```bash
git add src/hands/web
git commit -m "網頁改版：鍵盤操作、自動選取、窄版與無障礙"
```

---

### Task 7：文件與版本

**Files:**
- Modify: `pyproject.toml`、`src/hands/__init__.py`、`docs/dev/api-contract.md`、`docs/dev/engineering-decisions.md`、`docs/dev/risks.md`、`docs/dev/specs/2026-12-12-web-viewer-design.md`（頂部加註）

- [ ] **Step 1：版本**：`pyproject.toml` 與 `src/hands/__init__.py` 都改成 `0.3.1`。
- [ ] **Step 2：api-contract**：
  - 標題改成工具 0.3.1。
  - find 一列：請求加 `domain_unassigned?`；回應加 `kind_counts`（同樣的關鍵字、領域與停用條件，不套用 kind）與 `domain_unassigned`。
  - 「網頁畫面」一條改成固定清單，並寫明畫面也讀 `GET /v1/sync`。
- [ ] **Step 3：工程決策 E61**：
  - 內容：
    - 三欄工作台；
    - find 的 `kind_counts` 與 `domain_unassigned`；
    - 靜態檔的固定清單；
    - 頂部再次顯示同步狀態：只讀 `GET /v1/sync`，取代 E60 的「頂部只顯示 SQLite 資料」；
    - Lucide 圖示（ISC）；
    - 純函式的 Node 測試，沒有 Node 時略過。
  - 理由：使用者提供設計圖並確認 8 個決定（2026-12-13）。
  - 測試：`test_find_facets.py`、`test_web_ui.py`、`test_web_js.py`。
- [ ] **Step 4：risks**：新增一條「畫面用到 container query、`inert`、ES modules，需要近兩年的瀏覽器」。影響：舊瀏覽器版面錯亂。對策：使用者用 Chrome 或 Edge 的目前版本。
- [ ] **Step 5：舊設計文件加註**：web-viewer 設計的「畫面」一節前加一句「0.3.1 起版面改為三欄工作台，見 frontendspec」。
- [ ] **Step 6：提交**：跑全部測試，掃描私人詞，然後提交「文件：0.3.1 三欄工作台（E61）」。

---

### Task 8：範例資料與瀏覽器驗收

**Files:**
- Create: `scripts/mockup_fixture.py`

- [ ] **Step 1：`scripts/mockup_fixture.py`**

- **參數**：`--home <路徑>`，必填。
  - 路徑等於 `~/.hands`，或工作庫裡已經有成果時，拒絕執行。
- **建立環境**：
  1. 建立 HandsHome、初始化資料庫、寫入設定；
  2. 服務埠設 0；
  3. 同步接本機 bare Git 遠端：在 home 旁邊建 `mockup-remote.git`，`memory_remote` 指向它，`memory_repo_dir` 是 home 底下的資料夾。
- **建立成果**：用 `HandsCore`（業務規則在 core），共 154 筆。
  - 類型：經驗 79、偏好 27、規範 16、流程 32。
  - 領域：工程 42、研究 18、產品 20、市場 12、商務 17、管理 24、營運 21。
  - 示意用的填充成果先建；設計圖的四張卡片最後依序建立：
    1. 交付前確認測試結果；
    2. 先列選項，再比較取捨；
    3. API 路由命名與驗證；
    4. 資料修改前的一致備份流程。
  - 第 4 筆再 PATCH 一次，成為第 2 版。
- **任務使用**：對「資料修改前的一致備份流程」做 56 次任務讀取，每次用不同的 request_id，讓任務使用成為 56 次。
- **內容**：照設計圖的文字。全文含：
  - 目標；
  - 操作步驟（四步，粗體加冒號）；
  - SQL 程式碼；
  - 檢查點（四個 `- [x]`）。
- **適用情境**：三行，不加句號（照設計圖）。
- **關鍵字**：資料備份、資料修改、還原、風險控制、變更管理。

- [ ] **Step 2：瀏覽器驗收**（frontendspec 第 8 節）

1. 用 `hands --home <範例> ui --no-open` 啟動服務，以內建瀏覽器開啟。
2. 視窗設為 1568×971，截圖，和設計圖並排比對；有差異就調整 CSS。
3. 依序看寬度 1280、1024、800、375，以及深色模式。
4. 用正式資料快照（SQLite backup，放在另一個隔離的 HANDS_HOME，關閉同步）檢查：
   - 長標題、30 個關鍵字、長 prompt；
   - bash 與 python 程式碼、表格。
5. 看過詳情後，確認任務使用次數不變。
6. 截圖只傳給使用者；evidence 只記數量。

- [ ] **Step 3：提交**：`scripts/mockup_fixture.py` 與驗收時對 CSS 的調整。

---

### Task 9：證據與進度

- [ ] **Step 1**：新增 `docs/dev/evidence/2026-12-13-three-column-ui.md`：
  - 測試數量；
  - 驗收項目與結果；
  - 並排比對的結論；
  - 界線：截圖不放進 repo、字型差異。
- [ ] **Step 2**：更新 evidence README、PROGRESS（E61、測試數、下一步 7）。
- [ ] **Step 3**：掃描私人詞，提交。
- [ ] **Step 4**：回報使用者。推送、PR、合併與更新正式環境，各自等使用者同意。
