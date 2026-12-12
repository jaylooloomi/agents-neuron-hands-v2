# 名稱、右上角與左下角（0.3.2）：實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**目標：** 依 [frontendspec 第 13 節](../specs/frontendspec.md#13-032名稱右上角與左下角)：
- 名稱改成 First Hands；
- 右上角：GitHub 同步狀態、設定、帳號；
- 左下角：介面語言、深淺色、設定、說明、本機儲存；
- 設定與說明視窗。

版本 0.3.2。

**架構：**
- **後端**：
  - `GET /v1/sync` 多一個 `remote_host`；
  - 新增唯讀的 `GET /v1/about`，由 `src/hands/about.py` 組資料，遠端拆解與提交者名稱放在 `sync/git.py`。
- **前端**：
  - `<head>` 多一個一般 script `theme.js`，在畫面畫出來之前套用深淺色；
  - 新模組 `panels.js` 負責左下角與兩個視窗；
  - `header.js` 加上設定鈕與帳號；
  - 純函式放 `text.js`。

**技術：** FastAPI、原生 ES modules、`<dialog>`、`<meter>`；pytest 與 `node --test`。

## 慣例

- 照 [三欄工作台計畫](2026-12-13-frontend-three-column.md) 的慣例：
  - 在 `feature/hands-v2` 提交，不推送；
  - 提交前掃描私人詞清單；
  - 不用 `innerHTML` 等寫法、`style` 屬性與 `http(s)://` 字串。
- 新增的 JS 檔案要加進 `src/hands/api/web.py` 的 `JS_MODULES`。`theme.js` 是一般 script，也列在這份清單裡。
- 測試裡的 Git 一律用 `tmp_path` 的本機 bare 遠端。要測「沒有 Git 身分」時，用 `GIT_CONFIG_GLOBAL` 指到空檔，並設 `GIT_CONFIG_NOSYSTEM=1`。

## 檔案

| 檔案 | 動作 | 內容 |
|---|---|---|
| `src/hands/sync/git.py` | 改 | `remote_parts()`、`commit_name()`；提交身分的判斷抽成 `_identity()` |
| `src/hands/sync/worker.py` | 改 | `status()` 多 `remote_host`（第一次讀到後沿用） |
| `src/hands/about.py` | 新 | `directory_bytes()`、`storage()`、`data_repo()`、`collect()` |
| `src/hands/api/app.py` | 改 | `create_app(..., about=None)` 與 `GET /v1/about` |
| `src/hands/api/server.py` | 改 | 把 `about.collect(layout, config)` 傳給 `create_app` |
| `src/hands/web/index.html` | 改 | 名稱、`theme.js`、右上角、側欄上下兩塊、兩個 `<dialog>` |
| `src/hands/web/js/theme.js` | 新 | 一般 script：`window.handsTheme`，`hands:theme` 事件 |
| `src/hands/web/js/panels.js` | 新 | 深淺色按鈕、本機儲存、設定視窗、說明視窗 |
| `src/hands/web/js/header.js` | 改 | 設定鈕、帳號頭像與面板 |
| `src/hands/web/js/text.js` | 改 | `describeSync` 加 GitHub；`formatBytes`、`describeStorage`、`describeAccount`、`themeToggleView` |
| `src/hands/web/js/icons.js` | 改 | sun、moon、circle-question-mark、hard-drive；實心的 github；授權聲明 |
| `src/hands/web/js/api.js`、`main.js` | 改 | `getAbout()`；組裝與 Esc 的先後 |
| `src/hands/web/app.css` | 改 | 深色改掛 `[data-theme="dark"]`；新元件與響應式 |
| `tests/test_about.py` | 新 | 遠端拆解、提交者、目錄大小、`/v1/about` |
| `tests/test_sync.py` | 改 | `remote_host` |
| `tests/test_web_ui.py` | 改 | 資產清單、頁面只呼叫允許的 API |
| `tests/web/*.test.mjs` | 改／新 | `text`、`icons`、`theme` |

## 任務 1：圖示

- [ ] 照同意的清單下載 6 個檔案，各放進新的空資料夾：Lucide 的 sun、moon、circle-question-mark、hard-drive，Octicons 的 `mark-github-24.svg` 與 `LICENSE`。
- [ ] 用 `python -I` 跑 0.3.1 的轉換腳本，只收錄白名單的圖形與屬性。Octicons 的圖形另外轉，允許 `fill-rule`。
- [ ] 更新 `icons.js`：
  - `ICONS` 加 4 個；
  - 新增 `GLYPHS = { github: … }`，`icon()` 遇到 `GLYPHS` 時填滿、不描邊；
  - 開頭的 Feather 清單加 moon 與 circle-question-mark（舊名 help-circle）；
  - 加 Octicons 的 MIT 授權全文，並註明 GitHub 標誌另依 GitHub 的標誌使用規範。
- [ ] `tests/web/icons.test.mjs`：`GLYPHS` 也只用安全的圖形與屬性；頁面用到的圖示名稱都存在。

## 任務 2：遠端拆解與提交者名稱（`sync/git.py`）

```python
FALLBACK_NAME = "hands-sync"
FALLBACK_EMAIL = "hands-sync@localhost"


def _identity(repo: Path) -> tuple[str, str] | None:
    name = run_git(repo, "config", "user.name", timeout=20)
    email = run_git(repo, "config", "user.email", timeout=20)
    if name.ok and name.stdout and email.ok and email.stdout:
        return name.stdout, email.stdout
    return None


def has_identity(repo: Path) -> bool:
    return _identity(repo) is not None


def identity_args(repo: Path) -> list[str]:
    if has_identity(repo):
        return []
    return ["-c", f"user.name={FALLBACK_NAME}", "-c", f"user.email={FALLBACK_EMAIL}"]


def commit_name(repo: Path) -> str:
    """提交快照時用的作者名稱：資料專案有 Git 身分就用它，否則是 hands-sync（和 identity_args 同一個判斷）。"""
    identity = _identity(repo)
    return identity[0] if identity else FALLBACK_NAME


def remote_parts(url: str | None) -> dict[str, str | None] | None:
    """把遠端網址拆成主機、帳號與儲存庫名稱，給畫面顯示；不保留帳號密碼、連接埠與完整網址。"""
```

規則：
- `user@host:path`，以及主機名稱裡有點的 `host:path`（排除 Windows 磁碟代號）；
- `scheme://[帳密@]host[:port]/path`，其中 `file://` 視為本機路徑；
- 其他都是本機路徑，`host`、`owner` 為 `None`；
- `name` 去掉 `.git`，主機轉小寫，帳號保留大小寫。

**測試**（`tests/test_about.py`）：
- https、帶帳密（結果不含密碼）、`git@`、`ssh://…:22`、`github.com:owner/repo`；
- Windows 路徑、POSIX 路徑、`file://`；
- 空字串回傳 `None`；
- 提交者名稱：有身分時是 `user.name`；隔離全域設定、沒有身分時是 `hands-sync`。

## 任務 3：同步狀態的 `remote_host`（`sync/worker.py`）

- `_UNSET = object()`；`self._remote_host = _UNSET`。
- `remote_host()` 第一次呼叫時，執行 `git.remote_parts(git.remote_url(self.repo_dir, self.remote))`，之後沿用。
- `status()` 回傳的物件多 `"remote_host"`。

**測試**（`tests/test_sync.py`）：
- 本機 bare 遠端是 `None`；
- 把 origin 改成 `https://github.com/acme/hands-memory.git`（不推送），結果是 `github.com`。

## 任務 4：`GET /v1/about`

`src/hands/about.py`：
- `directory_bytes(root, exclude)`：不跟隨連結，略過讀不到的檔案；`exclude` 只看第一層。
- `storage(layout)`：`home_bytes`（排除 `runtime`），以及 `shutil.disk_usage` 的 total 與 free；失敗時回傳 `None`。
- `data_repo(repo_dir, branch)`：沒有設定時回傳 `None`。不是 Git 儲存庫時，`remote` 與 `commit_name` 都是 `None`。
- `collect(layout, config)` 回傳 `home`、`storage`、`data_repo`。

`api/app.py`：

```python
@app.get("/v1/about")
def about_info() -> dict[str, Any]:
    health = core.health()
    info: dict[str, Any] = {"home": None, "storage": None, "data_repo": None}
    if about is not None:
        info.update(about())
    return {
        "ok": True,
        "about": {
            "version": __version__,
            "api_version": API_VERSION,
            "schema_version": health["schema_version"],
            "data_version": health["data_version"],
            **info,
        },
    }
```

`server.py`：`create_app(core, ..., about=lambda: collect_about(layout, config))`。

**測試**：
- 沒有 provider 時三欄是 `null`；
- 有 provider 時，遠端是 `{"host": "github.com", "owner": "acme", "name": "hands-memory"}`，回應文字不含網址裡的密碼；
- 目錄大小不含第一層的 `runtime`，但含更深層同名的資料夾。

## 任務 5：深淺色（`theme.js` 與 CSS）

- `theme.js` 是一般 script，放在 `<head>`、樣式表之前：
  - 讀 localStorage 的 `hands.theme`（`light`／`dark`，其他值視為跟隨系統）；
  - 在 `<html>` 設 `data-theme`；
  - 提供 `window.handsTheme = { choice(), resolved(), set(choice) }`；
  - 每次套用後在 `document` 送出 `hands:theme` 事件；
  - 跟隨系統時，系統切換會跟著變；其他分頁的 `storage` 事件也會跟著變。
- `app.css`：
  - `:root` 的 `color-scheme` 改成 `light`；
  - `@media (prefers-color-scheme: dark) { :root { … } }` 改成 `:root[data-theme="dark"] { color-scheme: dark; … }`，數值不變。
- **測試** `tests/web/theme.test.mjs`：用 `vm` 在假的 window、document 與 localStorage 裡執行，檢查：
  - 沒有選擇時照系統；
  - `set("dark")` 會寫入，`set("system")` 會移除；
  - 系統切換只在跟隨系統時生效；
  - 其他分頁的 `storage` 事件。

## 任務 6：右上角與名稱

- **`index.html`**：
  - `.brand-name` 改成 First Hands；
  - `.top-actions` 裡依序放 `#sync`、`.top-divider`、`#settings-top`，以及 `.account`（`#account-button`、`#account-menu`）。
- **`text.js`**：
  - `describeSync`：`remote_host === "github.com"` 而且 `push_enabled !== false` 時，文字前加「GitHub 」；已同步時圖示用 `github`，`tone` 用 `plain`。
  - `describeAccount(dataRepo)`：回傳 `{ initial, owner, host, name, commitName, kind }`，`kind` 是 `none`、`no-remote`、`local` 或 `remote`。
- **`header.js`**：
  - `initHeader({ onShortcut, onSettings })`；
  - `renderAccount(about)`；
  - 帳號面板的開關：按鈕、Esc、點外面。
- **Node 測試**：GitHub 文字與圖示；推送關閉時不加 GitHub；頭像字。

## 任務 7：左下角與兩個視窗

- **`index.html`**：
  - 側欄改成 `<aside id="sidebar">`，裡面是 `<nav class="sidebar-nav">`（原本的項目）與 `.sidebar-foot`；
  - 兩個 `<dialog>`：`#settings-dialog`、`#help-dialog`，說明的文字直接寫在頁面。
- **`text.js`**：
  - `formatBytes`；
  - `describeStorage(storage)`：回傳 `{ label, ratio, percent, detail }` 或 `null`；
  - `themeToggleView(resolved)`。
- **`panels.js`**：
  - `initPanels({ onOpenSettings })` 回傳 `{ openSettings }`；
  - `renderAbout(about)`：本機儲存與設定視窗的資訊；
  - 深淺色按鈕與設定視窗的單選，都跟著 `hands:theme` 更新。
- **`main.js`**：
  - 啟動時讀一次 `GET /v1/about`，打開設定時再讀一次；
  - Esc 先關帳號面板與視窗，再關抽屜。
- **CSS**：
  - 側欄改成上下兩塊，上面自己捲動；
  - 視窗高度不足 640px 時，整個側欄一起捲；
  - 新增按鈕、量表、視窗與帳號面板的樣式；
  - 窄版隱藏「設定」「帳號」文字，只留圖示。
- **Node 測試**：容量格式（B、KB、MB、GB）、比例與說明、深淺色按鈕的文字。

## 任務 8：頁面規則測試（`tests/test_web_ui.py`）

- 頁面載入的資產依序是 `/ui/js/theme.js`、`/ui/app.css`、`/ui/js/main.js`。
- 頁面呼叫的 API 只有：overview、find、get、revisions、sync（GET）、about（GET）。POST 仍然只有讀全文一個。
- 名稱是 First Hands；分頁標題仍是「hands 成果瀏覽」。

## 任務 9：驗證與文件

- [ ] 跑全部 pytest。
- [ ] 隔離環境：用 0.3.1 的示意資料：
  - 資料專案的 origin 設成 `https://github.com/example-user/hands-memory-demo.git`；
  - `remote.origin.pushurl` 指向本機的 bare 遠端，先用 `git remote get-url --push origin` 確認。
- [ ] 截圖與參考圖並排：
  - 右上角（淺色）、左下角（深色）、名稱；
  - 視窗開關、帳號面板、深淺色切換與重新整理後保留；
  - 1280、1024、800、375 寬度；
  - console 沒有錯誤，只呼叫允許的 API。
- [ ] 更新文件：
  - `api-contract.md`；
  - `engineering-decisions.md`：E63（E62 已用於 bootstrap）；
  - frontendspec 第 12 節的實作調整；
  - `PROGRESS.md`、證據、版本 0.3.2。
