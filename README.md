# Agents Neuron Hands v2（hands）

hands 把工作中的**經驗、操作習慣、規範與流程／SOP** 沉澱成可追溯、可重用、可修訂的成果，讓下一個任務能直接沿用，解放人的注意力。

- 工具專案（本倉庫）：程式、工具 skills 與文件。
- 資料專案 [agents-neuron-hands-memory-v2](https://github.com/jaylooloomi/agents-neuron-hands-memory-v2)：保存成果資料庫的一致快照；私人成果不放進工具專案。

## 安裝

在 Claude App 的 Code 分頁對 Agent 說一句話：

> 請依照 https://github.com/jaylooloomi/agents-neuron-hands-v2 的 INSTALL.md 幫我安裝 hands。

Agent 會依 [INSTALL.md](INSTALL.md) 取得工具專案並執行 `python scripts/bootstrap.py`。也可以自己執行（需要 Python 3.11 以上與 Git）：

```bash
git clone https://github.com/jaylooloomi/agents-neuron-hands-v2.git D:/git/agents-neuron-hands-v2
python D:/git/agents-neuron-hands-v2/scripts/bootstrap.py
```

安裝會建立 `~/.hands/`（執行環境、設定、工作庫 `data/hands.sqlite`、記錄），連接或 clone 資料專案到 `D:/git/agents-neuron-hands-memory-v2`（沒有 D: 槽時用 `~/hands/projects/`），安裝 skills 到 `~/.claude/skills/hands-*`，並在背景啟動本機服務做健康檢查與唯讀查詢。重跑即更新：保留既有資料、設定與你修改過的 skills。

## 開始使用

安裝完成後，開一個新的 Claude Code 對話，直接貼上範例：

**沉澱這段對話**（在要整理的既有 session 貼上）：

> 幫我沉澱這段對話中的工作經驗、操作習慣與流程，並告訴我新增或更新了什麼。

**查詢已保存成果**（在工作對話中貼上，將括號替換成實際任務）：

> 找出適用於「〔目前任務〕」的經驗、習慣與流程，說明做法及來源。沒有相關成果就直接告訴我。

空資料庫查無成果是正常結果。若同時裝有其他記憶工具，可以明確說「用 hands 沉澱…」或輸入 `/hands-distill`、`/hands-load`。

其他已支援的操作（說法與細節見 [docs/operations.md](docs/operations.md)）：

| 操作 | skill |
|---|---|
| 查來源、修正、停用／重新啟用、單筆還原、標記驗證（每次修改都保留版本與原因） | `/hands-adjust` |
| 依日期、專案或指定 session 批次沉澱；逐 session 記錄進度，中斷可接續，未變更的對話自動略過 | `/hands-batch-distill` |
| 整理已保存成果：找出重複並整併、補充修正、有依據的過時標記（不刪資料） | `/hands-organize` |
| 檢查狀態、更新 hands、處理同步問題 | `/hands-install` |

**用網頁瀏覽成果**：對 Agent 說「打開 hands 畫面」，或執行 `hands ui`，就會用瀏覽器打開唯讀畫面（預設 `http://127.0.0.1:48731/`）。可以看統計、搜尋與篩選，點開看全文、來源與版本歷史，也可以複製建議 prompt；畫面只能看、不能改，也只能在這台電腦上開。

夜間排程（S07）：hands 不會自己建立排程。可用 Claude 桌面版的本機排程（或 Windows 工作排程器）定時執行 hands-batch-distill，建議設定見 operations.md。

## 運作方式

```text
Claude Code（主 Agent 讀 skill，委派 subagent 做萃取／分類／比對）
        │  hands call → 本機 HTTP API（127.0.0.1）
        ▼
hands 服務（FastAPI，按需在背景啟動）── 共用核心：驗證、版本、交易、計次、快取
        │
        ▼
~/.hands/data/hands.sqlite（正式工作庫）
        │  保存成功後自動：一致快照＋manifest → git commit → git push（失敗待補推，不撤銷本機保存）
        ▼
agents-neuron-hands-memory-v2/snapshots/{hands.sqlite, manifest.json}
```

- AI 負責語意（萃取、分類、比對、選擇操作）；Python 負責固定規則（結構驗證、精確去重、重送識別、預期版本、交易、快取失效、同步）。
- 每次新增或修改都保存完整版本、修改原因與該版全部來源（工具＋session）。
- 流程與經驗附一段建議 prompt：之後遇到相同情況，Agent 可以照著做，也可以從畫面複製去用。
- 查找支援繁體中文與英文錯誤訊息，標題、摘要、關鍵字、適用條件、正文與建議 prompt 都會參與；先回摘要，再按需讀全文。

## 管理 CLI

執行檔在 `~/.hands/runtime/Scripts/hands.exe`（macOS／Linux：`~/.hands/runtime/bin/hands`）。

| 指令 | 用途 |
|---|---|
| `hands status [--json]` | 工作庫、服務與同步狀態 |
| `hands ui [--no-open]` | 打開唯讀網頁畫面（服務沒開會先啟動）；`--no-open` 只印網址 |
| `hands service ensure／status／stop` | 服務管理（平常不需要手動啟動） |
| `hands sync` | 立即安排快照同步並等待結果 |
| `hands call POST v1/find --stdin`／`--file <檔案>` | 呼叫本機 API（skills 使用：查詢用 heredoc 送 UTF-8 JSON；寫入與含反斜線的請求先寫成 UTF-8 檔案再用 `--file`） |
| `hands sessions current／list／render` | 讀取 Claude Code 對話紀錄（來源識別、批次沉澱） |
| `hands install` | 安裝／重跑更新（通常由 bootstrap 呼叫） |

API 契約見 [docs/dev/api-contract.md](docs/dev/api-contract.md)，操作與疑難排解見 [docs/operations.md](docs/operations.md)。

## 開發

```bash
uv venv .venv --python 3.14
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"
.venv/Scripts/python.exe -m pytest -q
```

- `src/hands/core`：資料操作規則；`storage`：SQLite schema；`cache`：快取；`api`：HTTP API；`sync`：快照與 Git；`cli`：安裝與服務管理。
- `skills/mainagent`、`skills/subagent`：skill 原稿（安裝時攤平成 `hands-<名稱>`）。
- 規格：[docs/](docs/README.md)（planning）；進度與驗收證據：[PROGRESS.md](PROGRESS.md)、[docs/dev/](docs/dev/)。
