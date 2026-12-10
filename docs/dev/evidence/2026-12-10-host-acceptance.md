# 真實宿主驗收（Claude 桌面 app，2026-12-10）

## 環境與方式

- **宿主**：Claude 桌面 app 的 Code 分頁，Claude Code 2.1.337（取自對話紀錄的 version 欄位），Windows 10。Bash 工具是 Git Bash。
- **驗收 session**：`ba49b279-f22a-4ac3-8f24-4bdec50a9177`。使用者選擇「開新 session 驗收」後，由開發 session 啟動，權限模式為 bypassPermissions。
- **隔離資料**：HANDS_HOME、資料專案與本機 bare 遠端都放在開發 session 的 scratchpad（`host-acceptance/`）。
  - skills 渲染到 repo 的 `.claude/skills/hands-*`。這些檔案已 git-excluded，指向隔離的 HANDS_HOME。
  - 專案設定 deny ClaudeX 的寫入工具（`mcp__claudex__propose`、`mcp__claudex__feedback`）。
- **核對方式**：開發 session 用唯讀腳本核對三樣東西，再和驗收 session 的回報比對：
  - 隔離工作庫的成果、版本、每版來源集合、寫入請求與讀取計次；
  - bare 遠端的快照提交；
  - 驗收 session 與其 subagents 的對話紀錄（Skill、Agent、Bash 呼叫）。
- **方式的界線**：驗收由一個依 brief 操作的 Agent session 執行，它同時扮演使用者，用 Skill 工具呼叫 hands skills，不是人工在新對話逐句輸入。
  - 已驗證的真實宿主行為：宿主載入 skill、Agent 依 skill 指示委派 subagent、透過 `hands call` 讀寫。
  - 沒有驗證：使用者只說觸發詞時，宿主會不會自動選中 hands skill（而不是 ClaudeX）。見 R2。

## 第一輪（hands 0.2.0）

8 個步驟全部通過，正式流程沒有錯誤。

| 步驟 | skill | 驗收 session 的結果 | 開發 session 核對 |
|---|---|---|---|
| 1 載入 | hands-probe（驗收用） | 宿主列出 10 個 hands-* skills；probe 取得 session_id、skill 目錄與參數 | 紀錄中有 Skill 呼叫 |
| 3 沉澱 | hands-distill | 委派 1 個萃取 subagent，它先 Read `hands-extract/SKILL.md` 與 `content-guide.md`。新增流程 `M01TC5PMXRJG8` 與偏好 `M01TC5PMQJCE9`（都是 r1） | 寫入請求 create ×2；來源都是本 session；快照「資料版本 2」（兩筆新增合併成一次快照） |
| 4 再沉澱 | hands-distill | 比對後兩筆都略過；原樣重送得到 `duplicate` | 多一筆 create 請求紀錄，沒有新版本 |
| 5 補充 | hands-distill | 委派比對 subagent；流程 r1 → r2，`change_reason` 記錄新依據與改了什麼 | update；r2 的來源集合含兩個 locator；快照「資料版本 3」 |
| 6 載入 | hands-load | find 後用 `purpose=task` 展開；use_count 0 → 1 | 讀取計次 1 筆 |
| 7 查無 | hands-load | 4 組查詢都是 `no_match`，直接回報查無 | — |
| 8 調整 | hands-adjust | 列出來源與 r1／r2 歷史，restore 後得到 r3（內容等於 r1），r2 保留 | restore；快照「資料版本 4」 |

- **同步**：每次保存後用 `GET v1/sync --param wait=20` 查，都是 `synced`。bare 遠端有快照提交 `2a705f4`、`37f6b71`、`f6c24a8`。
- **subagent**：兩個 subagent 都只用了 Read 與 Bash。萃取耗時 395 秒，比對耗時 209 秒。
- **ClaudeX**：主 Agent 與 subagents 的紀錄中，`mcp__claudex__*` 呼叫數為 0。

## 第一輪發現與 0.2.1 的修正

| 發現 | 影響 | 修正 | 驗證 |
|---|---|---|---|
| 宿主把部分助手進度說明改寫成摘要、存成思考區塊；`sessions render` 會略過 | 沉澱，尤其是批次沉澱，會漏掉助手的實際做法與回覆（例如步驟 2 的版本回報） | render 以 `#N.k` 標出進度說明並註明是改寫摘要；既有 `#N` 不變（E43） | test_render_shows_narration_without_shifting_turn_numbers；對第一輪的真實紀錄執行新版 render：32 則標出，步驟 2 回報出現在 `#7.1`，主編號 #1–#75 連續 |
| Bash 工具會把指令中的 `\\` 合併成 `\`（短指令實測；JSONL 記錄的仍是 `\\`） | `\\P` 會解析失敗；`\\b`、`\\t`、`\\n` 會被靜默改成控制字元 | skills 的寫入請求一律 Write 寫檔＋`--file`，含反斜線的請求也是（E44）；core 拒收 tab、換行以外的控制字元並提示改用 `--file`（E42） | test_control_characters_*；宿主驗證見第二輪 R2 |
| subagent 的結果轉給主 Agent 時，`<`、`>` 變成 `&lt;`、`&gt;` | 照抄會把實體存進正文，或改壞既有的 `<…>` 參數 | subagent 把結果 JSON 寫到主 Agent 指定的結果檔，主 Agent 用 Read 讀檔（E45） | 第二輪 R2 |
| Agent 工具在此宿主一律背景執行，subagent 很慢 | 主 Agent 可能提前結束，或自行輪詢檔案 | skill 寫明「等完成通知再整合、不要輪詢」；短對話由主 Agent 自己萃取（E45） | 第二輪 |
| hands-load「已在對話中就不要重複呼叫」在剛沉澱完的情況下不明確 | 可能漏記或重複記使用次數 | 補上規則：本 session 第一次拿來做任務時，仍用 `purpose=task` 呼叫一次（E45） | — |

**隔離環境升級 0.2.0 → 0.2.1**：對同一個 HANDS_HOME 重跑 bootstrap，結果如下：
- 舊服務自動關閉，新版服務啟動；
- 工作庫沿用（成果 2 筆、版本 4 筆、資料版本 4）；
- 8 個 skills 更新；
- 健康檢查、唯讀查詢與快照同步都成功。

## 第二輪（hands 0.2.1）

進行中：驗證上述修正，並補跑 hands-batch-distill（含模擬中斷後接續）與 hands-organize。

## 與 ClaudeX 的觸發重疊（R2）

- 驗收 session 觀察到：
  - 「幫我沉澱這段對話」符合 claudex-memory 的觸發詞，ClaudeX MCP 指示也要求在沉澱時提出全域條目；
  - 查詢與還原的說法也接近 ClaudeX 的觸發詞。
- 本次驗收一律明確呼叫 hands-* skills，ClaudeX 寫入工具也在專案設定中 deny，所以沒有實際衝突。
- 使用者決定維持已確認的 S02 範例文字，另外提示可以說「用 hands …」或 `/hands-distill`。
