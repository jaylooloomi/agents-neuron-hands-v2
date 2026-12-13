# 介面語言（0.3.4）：實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**目標：** 照 [設計](../specs/2026-12-13-ui-language-design.md)，讓網頁介面支援繁體中文、英文、日文、韓文。只翻介面，資料照存的內容顯示。版本 0.3.4。

**架構：**

- **`lang.js`**：`<head>` 裡的一般 script，和 `theme.js` 一樣在畫面畫出來之前決定語言、記在 localStorage。
- **`i18n.js`**：`t(key, params)`、數量的單複數、`applyStatic()`。
- **`messages.js`**：所有介面文字，每個鍵並列四種語言。
- **其他模組**：寫死的中文改成 `t()`；`labels.js` 的標籤改成 getter，呼叫的地方不用改。
- **`index.html`**：保留繁體中文當原文，加上 `data-i18n` 與 `data-i18n-attr`。

**技術：** 原生 ES modules、`Intl.PluralRules`；`node --test` 與 pytest。後端、API、schema 與 skills 都不變。

---

## 慣例

- 照 [0.3.3 計畫](2026-12-13-distilled-sessions.md) 的慣例：
  - 在 `feature/hands-v2` 提交，不推送；
  - 提交前用私人詞清單掃描暫存區，也檢查提交訊息；
  - 不用 `innerHTML` 等寫法、`style` 屬性與 `http(s)://` 字串。
- 每個任務先寫會失敗的測試，再實作，跑過相關測試後提交。
- pytest 用短的 `--basetemp`（例如 `.acceptance-tmp/pt`），避免 Windows 的路徑長度上限。
- 翻譯照設計第 7 節的用語對照表。新加的鍵一次寫齊四種語言。

## 檔案

| 檔案 | 動作 | 內容 |
|---|---|---|
| `src/hands/web/js/lang.js` | 新 | 決定、記住語言；`window.handsLang` |
| `src/hands/web/js/i18n.js` | 新 | `language()`、`t()`、`baseText()`、`applyStatic()` |
| `src/hands/web/js/messages.js` | 新 | `MESSAGES`：鍵 → 四種語言 |
| `src/hands/web/index.html` | 改 | 載入 `lang.js`；`data-i18n`、`data-i18n-attr`；兩個語言選單各 4 個選項；說明視窗的快捷鍵改寫 |
| `src/hands/web/app.css` | 改 | `data-i18n-pending` 時隱藏頁面；日文、韓文的字型 |
| `src/hands/web/js/labels.js` | 改 | 標籤改成 getter；`unassignedLabel()`、`domainLabel()` |
| `src/hands/web/js/text.js`、`dom.js`、`markdown.js`、`api.js` | 改 | 文字改用 `t()`；API 錯誤依代碼對應（`apiErrorMessage`） |
| `src/hands/web/js/list.js`、`sidebar.js`、`detail.js`、`sessions.js`、`header.js`、`panels.js`、`main.js` | 改 | 文字改用 `t()`；語言選單；`applyStatic()` |
| `src/hands/api/web.py` | 改 | `JS_MODULES` 加 `lang`、`i18n`、`messages` |
| `tests/web/lang.test.mjs` | 新 | 語言的決定與記錄 |
| `tests/web/i18n.test.mjs` | 新 | 字典完整、參數一致、單複數、退回；程式與頁面用到的鍵都在字典裡 |
| `tests/web/text.test.mjs` | 改 | 文字函式用英、日、韓文各跑一次 |
| `tests/test_web_ui.py` | 改 | 資源清單、模組名稱；字典以外沒有寫死的中日韓文字 |

## 任務 1：語言的決定與記錄（`lang.js`）

- [x] 寫 `tests/web/lang.test.mjs`，照 `theme.test.mjs` 的做法，用 `vm` 在假的 `window`、`document`、`navigator`、`localStorage` 裡執行：
  - 沒有記錄時跟隨 `navigator.languages`：`["zh-TW"]`、`["zh-CN"]`、`["zh"]` → `zh-Hant`；`["ja-JP"]` → `ja`；`["ko"]` → `ko`；`["en-US"]` → `en`；`["fr-FR", "ja"]` → `ja`；`["fr-FR"]` → `en`；沒有 `languages` 時看 `language`。
  - 記錄的值是支援的語言時用它；不是時跟隨瀏覽器。
  - `set("ko")` 寫入 `hands.lang`，`<html lang>` 改成 `ko`；`set("xx")` 不寫入。
  - localStorage 讀寫會丟例外時，照樣跟隨瀏覽器，`set` 不丟例外。
  - 不是繁體中文時，`<html>` 有 `data-i18n-pending`，2 秒的計時器會移除它；繁體中文時沒有。
- [x] 跑 `node --test tests/web/lang.test.mjs`，確認失敗（檔案不存在）。
- [x] 新增 `src/hands/web/js/lang.js`：

  ```js
  (() => {
    const KEY = "hands.lang";
    const SUPPORTED = ["zh-Hant", "en", "ja", "ko"];
    const PRIMARY = { zh: "zh-Hant", en: "en", ja: "ja", ko: "ko" };
    const REVEAL_AFTER = 2000;
    const root = document.documentElement;
    const normalize = (value) => (SUPPORTED.includes(value) ? value : null);
    const fromBrowser = () => {
      const tags = (navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language]).filter(Boolean);
      for (const tag of tags) {
        const code = PRIMARY[String(tag).toLowerCase().split("-")[0]];
        if (code) return code;
      }
      return "en";
    };
    let saved = null;
    try { saved = window.localStorage.getItem(KEY); } catch (error) { saved = null; }
    let choice = normalize(saved);
    const resolved = () => choice || fromBrowser();
    root.lang = resolved();
    if (resolved() !== "zh-Hant") {
      root.setAttribute("data-i18n-pending", "");
      window.setTimeout(() => root.removeAttribute("data-i18n-pending"), REVEAL_AFTER);
    }
    window.handsLang = {
      supported: SUPPORTED.slice(),
      choice: () => choice,
      resolved,
      set(next) {
        const code = normalize(next);
        if (!code) return;
        choice = code;
        try { window.localStorage.setItem(KEY, code); } catch (error) { /* 只在這一頁有效 */ }
        root.lang = code;
      },
    };
  })();
  ```

- [x] `web.py` 的 `JS_MODULES` 加 `lang`；`index.html` 在 `theme.js` 後面加 `<script src="/ui/js/lang.js"></script>`。
- [x] `tests/test_web_ui.py`：資源順序改成 `theme.js`、`lang.js`、`app.css`、`main.js`；`lang` 和 `theme` 一樣沒有 `import`、`export`。
- [x] 跑 Node 與 `tests/test_web_ui.py`，全部通過後提交：「網頁：介面語言的決定與記錄（0.3.4）」。

## 任務 2：翻譯核心（`i18n.js`、`messages.js`）

- [x] 寫 `tests/web/i18n.test.mjs`：
  - 每個鍵都有四種語言，值是非空字串，或 `{ one?, other }` 的物件（只有英文可以有 `one`）；
  - 每個鍵在四種語言用到的 `{參數}` 相同（物件取所有形式的聯集）；
  - `t()`：沒有 `window.handsLang` 時是繁體中文；設 `globalThis.handsLang = { resolved: () => "en" }` 後是英文；參數代入；`count` 是 1 與 2 時英文選不同形式；不認得的鍵回傳鍵名；不支援的語言退回繁體中文。
- [x] 跑測試，確認失敗。
- [x] 新增 `messages.js`（`export const MESSAGES = { ... }`，依區域分組）與 `i18n.js`：

  ```js
  import { MESSAGES } from "./messages.js";

  export const LANGUAGES = ["zh-Hant", "en", "ja", "ko"];
  const BASE = "zh-Hant";

  export function language() {
    const lang = globalThis.handsLang;
    const code = lang && typeof lang.resolved === "function" ? lang.resolved() : BASE;
    return LANGUAGES.includes(code) ? code : BASE;
  }

  const rules = new Map();
  function plural(lang, count) {
    if (!rules.has(lang)) rules.set(lang, new Intl.PluralRules(lang));
    return rules.get(lang).select(count);
  }

  export function t(key, params = {}) {
    const entry = MESSAGES[key];
    if (!entry) return key;
    const lang = language();
    let text = entry[lang] ?? entry[BASE];
    if (text && typeof text === "object") text = text[plural(lang, Number(params.count))] ?? text.other;
    if (typeof text !== "string") return key;
    return text.replace(/\{(\w+)\}/g, (match, name) => (name in params ? String(params[name]) : match));
  }

  // 繁體中文的原文：內建領域用它判斷名稱有沒有被改過。
  export function baseText(key) {
    const entry = MESSAGES[key];
    return entry && typeof entry[BASE] === "string" ? entry[BASE] : "";
  }

  // 頁面上寫死的文字：data-i18n 換文字，data-i18n-attr 換屬性（「屬性:鍵」，以空白分隔）。
  export function applyStatic(root) {
    for (const node of root.querySelectorAll("[data-i18n]")) node.textContent = t(node.dataset.i18n);
    for (const node of root.querySelectorAll("[data-i18n-attr]")) {
      for (const pair of node.dataset.i18nAttr.trim().split(/\s+/)) {
        const at = pair.indexOf(":");
        if (at > 0) node.setAttribute(pair.slice(0, at), t(pair.slice(at + 1)));
      }
    }
  }
  ```

- [x] `JS_MODULES` 加 `i18n`、`messages`；`test_web_ui.py` 的模組名稱規則放寬成 `[a-z][a-z0-9]*`。
- [x] 跑測試，全部通過後提交：「網頁：翻譯核心與字典（0.3.4）」。

## 任務 3：靜態頁面

- [x] `i18n.test.mjs` 加：
  - 讀 `index.html`，每個 `data-i18n` 的鍵都在字典裡；元素裡只有文字（沒有子元素），文字等於繁體中文的值；
  - 每個 `data-i18n-attr` 的鍵都在字典裡，屬性的值等於繁體中文的值。
- [x] `test_web_ui.py` 加：`index.html` 裡每段含中日韓文字的文字，所在元素都有 `data-i18n`；每個含中日韓文字的屬性，都列在 `data-i18n-attr`。有 `lang` 屬性的元素（語言選單的選項）除外。
- [x] 跑測試，確認失敗。
- [x] 改 `index.html`：
  - 和圖示並列的文字包一層 `<span data-i18n>`（頂部、側欄、左下角按鈕、返回清單、說明視窗的四種類型）；
  - 搜尋框、按鈕、區塊的 `aria-label`、`placeholder` 加 `data-i18n-attr`；
  - 兩個語言選單都列 4 個選項，選項加 `lang`；設定視窗的「目前只有繁體中文。」改成「換語言後會重新載入這一頁。成果的內容照原文顯示，不會翻譯。」；
  - 說明視窗的快捷鍵改成 `<kbd>Ctrl K</kbd> / <kbd>⌘ K</kbd>`，說明「跳到搜尋框（Mac 用 ⌘ K）」。
- [x] `app.css`：
  - `html[data-i18n-pending] body { visibility: hidden; }`；
  - `:root:lang(ja)`、`:root:lang(ko)` 的 `--font`（設計 6.7）。
- [x] `main.js` 的 `start()` 一開始呼叫 `applyStatic(document)`，最後移除 `data-i18n-pending`。
- [x] 跑測試，全部通過後提交：「網頁：頁面上的固定文字改用字典（0.3.4）」。

## 任務 4：標籤與文字函式

- [x] `text.test.mjs` 加一組 `for (const lang of ["en", "ja", "ko"])` 的測試：`describeSync`、`describeStorage`、`themeToggleView`、`sessionLabel`、`describeSessionStatus`、`describeVia`、`describeResult`、`sessionNote`、`sessionPrompt`、`apiErrorMessage` 的結果不含漢字以外的中文標點（`、`、`；`、`（`），英文的數量用對單複數。既有的繁體中文測試不改，結果要完全一樣。
- [x] 加 `labels` 的測試：`domainLabel` 對內建領域、改過名稱的內建領域、自建領域、未指定，在中文與英文的結果。
- [x] 跑測試，確認失敗。
- [x] `labels.js`：
  - `KINDS`、`BASIS`、`VERIFICATION`、`STATUS`、`SYNC_STATES`、`SESSION_STATUS` 的 `label`（與 `short`）改成 getter；
  - `SYNC_ERRORS`、`FIELD_LABELS`、`SESSION_VIA` 的值改成 getter；
  - `UNASSIGNED_LABEL` 改成 `unassignedLabel()`；
  - 新增 `domainLabel(domain)`：內建領域的名稱等於 `baseText("domain.<code>")` 時回傳 `t("domain.<code>")`，否則回傳 `domain.name || domain.code`。
- [x] `text.js`：文字改用 `t()`；分隔與括號用 `sep.list`、`sep.clause`、`paren`，狀態說明的兩句話用 `session.note.join` 接起來；新增 `apiErrorMessage({ code, message, status })`（設計 6.5）。
- [x] `dom.js`、`markdown.js`：複製的提示、程式碼卡、表格、核取方塊、連結的寫法。
- [x] `pytest` 加：`messages.js` 裡 7 個內建領域的繁體中文名稱，和 `schema.INITIAL_DOMAINS` 相同。
- [x] 跑測試，全部通過後提交：「網頁：標籤與文字函式改用字典（0.3.4）」。

## 任務 5：畫面模組與語言選單

- [x] `api.js`：錯誤改用 `apiErrorMessage`；連不上服務時用 `error.offline`。
- [x] `list.js`、`sidebar.js`：`domainLabel`、`unassignedLabel()`、停用、空白提示、類型數字的 `aria-label`。
- [x] `detail.js`：分頁、版本、使用次數、ID 與時間、資訊框、建議 prompt、來源、相關成果、歷史。`TABS` 改成存鍵名。
- [x] `sessions.js`：狀態下拉的數量、空白提示、詳情各列、成果清單的標題。
- [x] `header.js`：同步的 `aria-label`、帳號面板。
- [x] `panels.js`：本機儲存、設定視窗的資訊；語言選單：
  - 兩個選單的值設成 `handsLang.resolved()`；
  - 改了就 `handsLang.set(value)`，重新載入；從設定視窗改的，先在 sessionStorage 記 `hands.reopen = "settings"`，載入後打開設定視窗再刪掉；
  - `window.handsLang` 不存在時（`lang.js` 沒有載入），選單停用。
- [x] `main.js`：常數改成呼叫 `t()`；分頁標題 `app.titleWith`；類型下拉。
- [x] `test_web_ui.py` 加：除了 `messages.js`，JS 模組（去掉註解）與 `app.css`（去掉註解）都沒有中日韓文字；給開發者看的兩個錯誤（`dom.js` 不能用 style、`icons.js` 沒有這個圖示），以及 `text.js` 切句用的中文標點（處理資料，不是畫面文字）除外。
- [x] `i18n.test.mjs` 加：JS 模組裡 `t("…")` 的鍵都在字典裡；字典裡每個鍵都有地方用到（程式、`index.html`，或以前綴組合的鍵，例如 `domain.`、`error.code.`）。
- [x] 跑全部的 Node 測試與 `tests/test_web_ui.py`，通過後提交：「網頁：各模組改用字典，語言選單可以切換（0.3.4）」。

## 任務 6：翻譯檢查

- [x] 對照設計第 7 節的用語對照表，逐一檢查 `messages.js` 的英、日、韓文：用語一致、語氣一致（日文用です・ます、韓文用합니다체）、標點跟著語言。
- [x] 有修改就跑 Node 測試，提交：「網頁：翻譯用語統一（0.3.4）」。

## 任務 7：瀏覽器實測與截圖

- [x] 用 0.3.3 的示意資料（隔離的 `HANDS_HOME` 與 `CLAUDE_CONFIG_DIR`）啟動 `hands ui --no-open`。
- [x] 每種語言：
  - 寬版（1440×900）與窄版（390×844）各截圖，淺色與深色各一張；
  - 成果清單、詳情（全文、來源、歷史）、已沉澱的對話（有新訊息、依成果來源推定）、設定與說明視窗；
  - 頂部在 320–1200px 每 10px 檢查一次：按鈕不被擠出、文字不重疊（`header_check.mjs`）。實際量到 1600px。
- [x] 切換語言：從左下角與設定視窗各切一次；重新載入後語言對、選取還在、設定視窗會再打開。
- [x] 清掉 localStorage，把瀏覽器語言設成 `ja`、`fr` 各載入一次，確認跟隨瀏覽器與退回英文。
- [x] 主控台沒有錯誤；網路請求只有清單裡的檔案與讀取 API。
- [x] 截圖給使用者驗收。
- 實測時發現的問題與修正、開發中使用者另外要求的三項（版本號、側欄拖拉、已沉澱的對話移到上方），見 [evidence](../evidence/2026-12-13-ui-language.md) 與設計第 10 節。

## 任務 8：文件與版本

- [x] `pyproject.toml`、`src/hands/__init__.py`：0.3.4。
- [x] frontendspec 新增第 15 節「0.3.4：介面語言」；13.3、13.4 的介面語言改成四種。
- [x] `engineering-decisions.md` 加 E65。
- [x] 證據 `docs/dev/evidence/2026-12-13-ui-language.md`；`docs/dev/evidence/README.md` 加一列。
- [x] `PROGRESS.md`：PR 清單補上 #18；版本；下一步 10；測試數。
- [x] 跑全套 pytest 與 Node 測試，通過後提交：「文件：0.3.4 介面語言的規格、E65、證據與版本號」。
