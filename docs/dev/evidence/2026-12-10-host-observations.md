# Claude Code 宿主觀察與宿主驗收狀態（2026-12-10）

## 已在真實宿主環境觀察到的事實

以下都是在 Claude Code 桌面版（Code 分頁）內，透過 Bash 工具實際取得的：

| 觀察 | 結果 | 對設計的影響 |
|---|---|---|
| Bash 工具的環境變數 | `CLAUDE_CODE_SESSION_ID` 存在（36 字元 UUID）；`CLAUDE_CODE_ENTRYPOINT=claude-desktop` | `hands sessions current` 優先用這個變數判斷「目前這段對話」；沒有時才退回該專案最近修改的紀錄檔（E25） |
| 背景服務能否在 Bash 工具指令結束後存活 | 能。安裝時由 Bash 工具啟動的服務，幾個工具呼叫之後仍在運行（`tasklist` 查到 service.json 記錄的 pid） | 按需啟動的服務可以跨多次 skill 呼叫沿用（E16） |
| Bash 工具使用的 shell | Git Bash（MSYS）。以 `/` 開頭的參數會被改寫成 Windows 路徑，例如 `/v1/memories` → `C:/Program Files/Git/v1/memories` | skills 一律寫 `v1/...`；CLI 也會還原被改寫的路徑（E33） |
| 對話紀錄格式 | 每段對話一個 `~/.claude/projects/<編碼後專案路徑>/<session_id>.jsonl`；項目有 user／assistant 與 `isSidechain`、`isMeta`、`isCompactSummary` 標記，以及 `custom-title` | `hands sessions list／render` 依此解析：略過思考內容與 subagent 內部訊息，標出壓縮摘要（E34）；宿主驗收後補上助手進度說明（E43） |
| 專案層設定是否即時套用 | 會。在 session 進行中新增 `.claude/settings.json`（`permissions.deny` 擋 `mcp__claudex__propose`、`mcp__claudex__feedback`），這兩個工具立刻從本 session 的可用工具中移除 | 宿主驗收可以用專案層 deny 擋住其他記憶工具的寫入 |
| session 中途新增的 skills 能否使用 | 同一輪內不能。session 啟動後才建立的專案層 `.claude/skills/hands-probe`，以及讀過檔案的巢狀 `hostcheck/.claude/skills/hands-probe2`，Skill 工具都回報 `Unknown skill` | skills 在 session 啟動時載入：安裝或更新後要開新對話（安裝回報已提示）；宿主驗收要在新的 session 進行 |
| 中文命令列參數 | cp950 主控台會破壞命令列中的非 ASCII 內容 | 請求內容一律用 heredoc 走標準輸入，或寫成 UTF-8 檔案（E24） |

宿主驗收另外觀察到四項宿主行為：Bash 工具合併反斜線、subagent 回覆中的 HTML 實體、背景執行的 subagent、存成思考區塊的助手進度說明。細節與修正見 [2026-12-10-host-acceptance.md](2026-12-10-host-acceptance.md)。

## 宿主驗收的準備（歷史紀錄）

完成條件 2 要求在真實 Claude Code 宿主中驗證 skill 載入、委派 subagent、依 skill 沉澱，以及查詢與「查無結果」；CLI 端到端執行與自動測試不能取代這一項。

2026-12-10 使用者選擇開新的桌面 session 驗收（下方「實際採用的方式」），過程與結果見 [2026-12-10-host-acceptance.md](2026-12-10-host-acceptance.md)。以下保留當時的受阻原因與 CLI 無人值守方式，供日後重做驗收參考。

**當時的受阻原因：**

- 本機原生 CLI（`C:\Users\User\.local\bin\claude.exe`，2.1.322）的登入已過期，`claude auth status` 回報 `loggedIn: false`，無法用 `claude -p` 做無人值守的宿主測試。
- Agent 不能代為登入。

**CLI 登入後可用的驗收程序（未採用）：**

1. **準備隔離的測試專案。**
   - 建立 `<scratch>/host-project`。
   - 用 bootstrap 安裝到隔離的 HANDS_HOME 與本機 bare 遠端，`--skills-dir <scratch>/host-project/.claude/skills`，讓 skills 成為專案層級，不寫入使用者的 `~/.claude/skills`。
2. **擋住其他記憶工具的寫入。** 在測試專案的 `.claude/settings.json` 用 `permissions.deny` 擋住 ClaudeX 的寫入工具（`mcp__claudex__propose`、`mcp__claudex__feedback`）。這樣可以觀察觸發是否被搶走，又不會把測試內容寫進使用者真實的 ClaudeX 記憶。
3. **用已知內容的測試對話跑沉澱。**
   1. 第一輪讓宿主做一件小工作並說明一個決定，例如「在這個專案建立 deploy-check.sh，執行前要先跑單元測試再檢查 migration，因為上次漏跑造成事故」。
   2. 第二輪（`--resume` 同一 session）貼上 S02 範例 prompt「幫我沉澱這段對話中的工作經驗、操作習慣與流程，並告訴我新增或更新了什麼。」
   3. 核對以下各項：
      - 有沒有載入 hands-distill（而非其他記憶工具）；
      - 是否委派 subagent 萃取；
      - 保存結果與來源 session_id 是否等於該對話；
      - 回報是否把本機保存與同步分開說明。
4. **再沉澱一次。** 預期 duplicate 或 no_change，不會重複新增。
5. **修訂。** 在對話中補一個新條件後再沉澱，預期同一成果升版，並保留舊版與原因。
6. **查詢。** 開新的 session，貼上 S02 第二段 prompt，任務填「部署前檢查」。預期依摘要選擇後讀全文，回報來源；改填無關任務時，預期直接回報查無結果。
7. **保存證據。** 把每輪的輸出與工作庫狀態存到這個資料夾，標明哪些項目通過、哪些未通過。

**無人值守執行的指令。** 以下旗標都已對照本機 claude.exe 2.1.322 的 `--help`，在測試專案目錄執行：

```bash
claude -p "<prompt>" --session-id <自訂 UUID> \
  --setting-sources project,local --strict-mcp-config \
  --allowedTools "Bash,Read,Write,Task,Glob,Grep" --max-budget-usd 3 --output-format json
# 下一輪：claude -p "<prompt>" --resume <同一 UUID> …（其餘旗標相同）
```

各旗標的作用：

- `--strict-mcp-config` 不載入任何 MCP 伺服器，所以 ClaudeX MCP 不會出現。
- `--setting-sources project,local` 不讀使用者層設定。
- `--session-id` 讓核對來源 session_id 有確定的答案。
- `--max-budget-usd` 限制花費。

使用者層的 `~/.claude/skills`（含 claudex-memory）是否仍會載入，要在第一輪輸出中確認。若仍會載入，改用隔離的 CLAUDE_CONFIG_DIR：需要使用者在該目錄另外登入一次。

**實際採用的方式：新的桌面 session。**

- 工具 repo 的 `.claude/skills/hands-*` 已渲染並指向隔離的 host-acceptance HANDS_HOME；`.claude/settings.json` 擋住 ClaudeX 寫入工具。兩者都列在 `.git/info/exclude`，不會提交。
- 已提出一張新 session 卡片（hands-host-test）：在這個資料夾開新的桌面 session，依序驗收 probe、沉澱、再沉澱、修訂、查詢、查無結果、查來源與還原。
- 使用者啟動後，開發 session 讀隔離工作庫與該 session 的對話紀錄核對結果，寫入 host-acceptance。
- 驗收結束後要刪除 `.claude/` 與 `hostcheck/`，避免之後在這個資料夾開的 session 載入測試用 skills。

**另一種方式：** 在桌面版開一個指向測試專案的新 session，由使用者貼上同樣的 prompt。這種方式不需要 CLI 登入，但 CLAUDE_CONFIG_DIR 無法隔離（會一起載入使用者的其他 skills 與 MCP），所以仍需要步驟 2 的 deny 設定。
