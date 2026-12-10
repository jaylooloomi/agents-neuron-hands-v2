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
| Bash 工具會把指令中的 `\\` 合併成 `\`（短指令實測；JSONL 記錄的仍是 `\\`） | `\\P` 會解析失敗；`\\b`、`\\t`、`\\n` 會被靜默改成控制字元 | skills 的寫入請求一律 Write 寫檔＋`--file`，含反斜線的請求也是（E44）；core 拒收 tab、換行以外的控制字元並提示改用 `--file`（E42） | test_control_characters_*；第二輪：寫入都走 Write＋`--file`，反斜線逐字保存 |
| subagent 的結果轉給主 Agent 時，`<`、`>` 變成 `&lt;`、`&gt;` | 照抄會把實體存進正文，或改壞既有的 `<…>` 參數 | subagent 把結果 JSON 寫到主 Agent 指定的結果檔，主 Agent 用 Read 讀檔（E45） | 第二輪：保存的內容沒有誤轉的實體；subagent 回覆本身仍被轉義 |
| Agent 工具在此宿主一律背景執行，subagent 很慢 | 主 Agent 可能提前結束，或自行輪詢檔案 | skill 寫明「等完成通知再整合、不要輪詢」；短對話由主 Agent 自己萃取（E45） | 第二輪：主 Agent 等到通知才整合，但用了固定時間的等待指令；0.2.2 改寫等待方式（E48） |
| hands-load「已在對話中就不要重複呼叫」在剛沉澱完的情況下不明確 | 可能漏記或重複記使用次數 | 補上規則：本 session 第一次拿來做任務時，仍用 `purpose=task` 呼叫一次（E45） | — |

**隔離環境升級 0.2.0 → 0.2.1**：對同一個 HANDS_HOME 重跑 bootstrap，結果如下：
- 舊服務自動關閉，新版服務啟動；
- 工作庫沿用（成果 2 筆、版本 4 筆、資料版本 4）；
- 8 個 skills 更新；
- 健康檢查、唯讀查詢與快照同步都成功。

## 第二輪（hands 0.2.1）

第二輪驗證第一輪的修正，並補跑批次沉澱與整理。四個步驟都通過，hands 沒有回任何錯誤。

| 步驟 | skill | 驗收 session 的結果 | 開發 session 核對 |
|---|---|---|---|
| R1 版本與 render | — | 0.2.1；render 標頭寫「助手進度說明 32 則以 #N.k 標出」 | 與新版 render 對第一輪紀錄的結果相同 |
| R2 反斜線與 HTML 實體 | hands-distill（指定委派） | 萃取 subagent 先 Read 兩份指引，用 Write 寫結果檔，回覆只寫路徑與摘要。主 Agent 用 Read 讀檔，用 Write 寫請求、再 `--file` 送出，新增偏好 `M01TC7P4BD3DB` | 正文的 `C:\tools\bin\app.exe`、`<專案根目錄>\config\app.toml` 逐字正確：反斜線 27 個，控制字元與 HTML 實體都是 0；快照「資料版本 5」 |
| R3 批次沉澱（模擬中斷） | hands-batch-distill ×2 | 第一次：依日期與專案列出 2 個 session，建立批次 `B01TC7S25YP1Y`；開發 session 依指示標為 skipped（沒有讀內容），本 session 標為 running 後停下。第二次：從 open 批次接續、委派萃取，新增 3 筆經驗，略過 2 筆，未解衝突 1 筆，批次變成 completed | 批次項目：本 session done（attempts 2）、開發 session skipped；新增 3 筆；快照「資料版本 8」 |
| R4 整理 | hands-organize（沒有委派） | 測試準備：用 API 新增與流程重疊的規範 `M01TC95P7TWM6`。整理結果：<br>• 流程 `M01TC5PMXRJG8` 從 r3 補充到 r4，帶上規範的來源與 derived_from 關聯<br>• 規範從 r1 到 r2 停用，原因「已由 M01TC5PMXRJG8 涵蓋」<br>• 兩筆經驗修正失效的交叉參照<br>• 其餘並存 | 關聯 `M01TC5PMXRJG8 -derived_from-> M01TC95P7TWM6`；成果 7 筆（啟用 6、停用 1），版本完整，沒有刪除；快照「資料版本 13」 |

- **同步**：每次保存後都是 `synced`。bare 遠端新增快照提交 `ab632b8`、`c2c0f26`、`aecee3b`、`be616ca`、`7defa8b`。
- **ClaudeX**：主 Agent 與 4 個 subagent 的紀錄中，`mcp__claudex__*` 呼叫數為 0。
- **沒有涵蓋的部分**：
  - merge API（`POST v1/merge`）：整理時一筆已完整涵蓋另一筆，依 skill 改用補充＋停用。
  - 實際萃取多個 session：批次中另一個 session 依指示略過。多 session 批次在 CLI 實測過。
- **未解衝突的處理正確**：批次萃取把第一輪加入後又被還原掉的「通知值班人員」再提出來。主 Agent 沒有覆蓋既有成果，列為未解衝突。

## 第二輪發現與 0.2.2 的修正

| 發現 | 影響 | 修正 | 驗證 |
|---|---|---|---|
| 其他 session 傳來的訊息存成 isMeta 的 user 訊息，render 與 list 都略過 | 由其他 session 驅動的對話，使用者要求整段缺漏 | render 以 `#N.k 其他 session 傳來的訊息（來自 …）` 標出；list 另計 `cross_session_messages`（E46） | test_render_and_list_include_cross_session_messages；第三輪：兩則訊息都以 `#N.k` 標出，list 計數 2 |
| render 預設一頁 60000 字，超過 Bash 工具約 30000 字的顯示上限 | 宿主把輸出另存成檔案，subagent 要多次 Read，也容易漏讀 | 預設一頁改為 25000 字（E47） | 第三輪：中文頁仍超過上限，0.2.3 改以位元組計（E49） |
| skill 要求「結果回來前不要結束這一輪」，驗收 session 因此用 `timeout … tail -f` 等待 | 通知要等等待指令結束才送達 | 改成先做不依賴結果的工作，沒有其他工作就結束這一輪等通知；不用 sleep、timeout 或輪詢（E48） | 第四輪：派出 subagent 後結束這一輪，完成通知約 2 分 43 秒後送達，宿主自動接續 |
| `GET v1/batches` 清單沒有 `next`，skill 卻說從清單接續 | 接續時要自己再查 | skill 改讀 `GET v1/batches/<id>` 的 `next`（E48） | 第二輪實際就是這樣接續成功 |
| 批次重新萃取把使用者還原掉的內容再提出來 | 可能違背使用者的還原決定 | distill 與 compare 比對前先看 revisions；被還原掉的內容沒有新依據就列為未解衝突（E48） | 第二輪主 Agent 已正確列為未解衝突 |
| organize 的 PATCH 欄位沒有列出 `sources`、`relations` | 補充＋停用時，被停用那筆的來源與關聯可能遺失 | skill 補上欄位與做法（E48） | 第二輪驗收 session 自行帶上，結果正確 |
| batch-distill 的範例日期寫死成 2026-12-09 | 照抄會選錯範圍 | 改成 `<YYYY-MM-DD>`，「今天」用 `date +%F` 取得（E48） | — |
| subagent 回覆轉送時 `<`、`>` 仍被轉義；萃取很慢（R2 約 223 秒、R3 約 874 秒） | 宿主行為 | 0.2.1 的結果檔已避開轉義；短對話由主 Agent 自己萃取（R16） | — |
| hands-load 寫 `GET v1/overview`，hands-organize 寫 `POST v1/overview` | 兩種寫法 API 都支援 | 不需修改 | — |

## 第三輪（hands 0.2.2）

第三輪確認跨 session 訊息的收錄，並讓 hands-organize 實際用 merge 整併兩筆互補的成果。merge 通過，render 的頁長沒有通過；hands 沒有回任何錯誤。

| 步驟 | skill | 驗收 session 的結果 | 開發 session 核對 |
|---|---|---|---|
| T1 render 與 list | — | 0.2.2。標頭寫「其他 session 傳來的訊息 2 則以 #N.k 標出」；第二輪與第三輪的要求分別是 `#75.1`、`#176.1`，都註明來源 session。list 的 `cross_session_messages` 為 2，`user_turns` 仍為 1。**第 1 頁 25,570 字、31,808 位元組，被宿主另存成檔案（不通過）** | 新版 render 讀真實紀錄，結果相同。頁長問題成立：宿主顯示「31.1KB」，等於 31,808 / 1024，上限以位元組計 |
| T2 merge 整併 | hands-organize（沒有委派） | 測試準備：用 Write＋`--file` 新增互補的兩筆流程：<br>• A `M01TCAKRPHKV0`：ruff check、修正後重跑、CI 理由<br>• B `M01TCAKT0HXXX`：ruff format、重新 git add、接著 ruff check<br>整理時用 9 組相近詞查找，群組只有 A、B。判斷兩筆各有對方沒有的有效內容，依 skill 用 `POST v1/merge` 建立 `M01TCANY9GTY5` | 新成果 r1：<br>• `derived_from` 指向 A、B<br>• 兩筆來源都沿用，locator 各自保留<br>• 內容依序 format → git add → check → 修正後重跑，保留 CI 理由<br>A、B 在 r2 停用（只改 status），原因「併入 M01TCANY9GTY5：…」，r1 仍讀得到。成果 10 筆（啟用 7、停用 3），沒有刪除；快照「資料版本 16」 |

- **同步**：每次保存後都是 `synced`。bare 遠端新增快照提交 `ae14ed1`、`8a628f3`、`6048f64`。
- **ClaudeX**：第三輪的工具呼叫只有 Bash、Write、Edit、Skill 與任務清單，`mcp__claudex__*` 為 0。
- **沒有涵蓋的部分**：T2 沒有委派 subagent（只有兩筆短成果），新的等待方式沒有實測。
- **驗收 session 自行加入的內容**：merge 內容多了一句提醒（修正後也要 `git add`）。A、B 原文都沒有這句，已標為推論。

## 第三輪發現與 0.2.3 的修正

| 發現 | 影響 | 修正 | 驗證 |
|---|---|---|---|
| render 一頁 25000 字，中文頁約 29–35KB，仍超過 Bash 工具約 30KB 的上限 | 第 1 頁被另存成檔案，subagent 要另外 Read | 每頁另以 UTF-8 位元組限制，預設 24000（`--max-bytes`）（E49） | test_render_default_page_fits_the_bash_tool_output_limit；真實紀錄分成 7 頁，每頁最多 24,493 位元組（含頁尾提示）；第四輪：第 1 頁與 subagent 讀的那一頁都完整顯示 |
| 壓縮摘要標示「壓縮前的原文無法取得」，但紀錄前面的原文都在 | 萃取者可能以為前文缺漏，或把模型寫的摘要當成唯一紀錄 | 依摘要前面有沒有原文分別標示，前面有原文時寫明「重疊時以原文為準」；extract、distill skill 說明兩種標示（E50） | test_compact_summary_label_depends_on_whether_original_text_is_present；第四輪：`#128` 與第二次壓縮的 `#247` 都標示正確 |
| merge 後新成果 r1 的修改原因只有固定的「整併既有成果」 | 從新成果看不出整併理由 | r1 寫成「整併既有成果：<change_reason>」（E51） | test_merge_is_atomic_and_traceable |
| skill 內引用其他 skill 的路徑是相對路徑 | 依賴目前目錄是專案根目錄 | 原因是驗收環境的渲染指令傳入相對路徑；正式安裝的預設值是絕對路徑，第四輪起驗收環境也改傳絕對路徑。另外讓安裝程式把路徑參數一律轉成絕對路徑（E52） | test_install_stores_relative_path_options_as_absolute_paths；第四輪：skill 內文與 subagent 讀的檔都是絕對路徑 |

## 第四輪（hands 0.2.3）

第四輪確認第三輪的修正，並實測委派 subagent 時新的等待方式。三個步驟都通過，hands 沒有回任何錯誤。

| 步驟 | skill | 驗收 session 的結果 | 開發 session 核對 |
|---|---|---|---|
| T1 render 與壓縮摘要 | — | 0.2.3。在 Bash 直接執行第 1 頁，宿主完整顯示，沒有另存成檔案。標頭寫「包含 1 段宿主壓縮摘要；這份紀錄前面仍有原文，重疊時以原文為準」，`#128` 的標示也一樣 | 各頁 CLI 輸出約 24.3–24.5KB（含頁尾提示與 CRLF），都低於約 30KB 的上限 |
| T2 沉澱偏好 | hands-distill（指定委派） | 萃取 subagent 先 Read 兩份指引，在 Bash 直接執行 render，用 Write 寫結果檔。它只讀了 1 頁：主 Agent 依主題給的起始 offset 就是 `#207.1` 所在的最後一頁。主 Agent 比對後新增偏好 `M01TCC5RDP03S`：<br>• 「依據」小節逐字收錄轉述<br>• 另外兩點標為推論 | preference、basis `user_directive`、domain 空白、r1；來源是本 session 的 `#207.1`；控制字元與 HTML 實體都是 0；快照「資料版本 17」（`33ee33b`） |
| T3 等待 subagent | — | 派出 subagent 後，只做不依賴結果的工作（查既有成果、寫筆記），然後告訴使用者正在等待並結束這一輪。完成通知送達後，宿主自動開始新的一輪，約 2 秒內接續 | 紀錄順序：<br>• 14:20:35 派出<br>• 14:21:26 這一輪結束<br>• 14:24:09 完成通知送達，接續保存<br>• 14:33:06 結束<br>主 session 15 個 Bash 指令，沒有 sleep、timeout、`tail -f` 或輪詢；subagent 的工具結果沒有被另存成檔案 |

- **ClaudeX**：主 session 與新的 subagent 都沒有 `mcp__claudex__*` 呼叫。
- **沒有涵蓋的部分**：這輪沒有做 merge，所以 merge 新成果第 1 版的修改原因（E51）只有單元測試。
- **驗收 session 自己的失誤**：它用 Python 定位紀錄頁時，取的是頁內第一個頁尾提示。第 6 頁內文剛好引用了第三輪的舊提示，腳本因此繞回去重讀，跑了約 60 次唯讀 render。這不是 subagent 的讀法，但暴露出下面的發現 2。

## 第四輪發現與 0.2.4 的修正

| 發現 | 影響 | 處理 | 驗證 |
|---|---|---|---|
| 每頁 CLI 輸出約 24,055 位元組（換成 LF 計），比 24000 多出頁尾提示；Windows 的 stdout 以 CRLF 換行，實際約 24.3–24.5KB | 仍在上限內 | 文件寫明位元組上限不含頁尾提示（E49） | — |
| 紀錄內文會引用舊的頁尾提示 | 照字面找第一個提示，會跳回舊的 offset | 頁尾寫明本頁起點；skills 說明以最後一行、起點相符的那一行為準（E53） | test_render_footer_names_the_page_start_offset |
| 宿主可能先在背景產生壓縮摘要、之後才套用：第二次壓縮的摘要條目時間是 14:21:20，套用時間是 14:27:14 | render 顯示條目時間，時間順序倒退；讀者也看不出摘要只涵蓋到 14:21 | 摘要比套用時間早一分鐘以上時，顯示套用時間並註明摘要產生時間（E54） | test_precomputed_compact_summary_shows_when_compaction_was_applied；真實紀錄的 `#247` 已正確 |
| 在 side session 中，結束這一輪等通知時，最後的訊息會被當成回報轉給上層 session | 上層可能誤以為已完成 | skill 已要求結束這一輪時告訴使用者正在等待，不需修改（R16） | 第四輪的等待訊息寫明「不是最終回報」 |
| subagent 仍慢：只讀 1 頁、產出 1 個候選，也要約 3.5 分鐘 | 宿主行為 | 短對話由主 Agent 自己萃取（R16） | — |

0.2.4 只改 render 的頁尾、壓縮摘要的時間顯示，以及 skills 的讀法說明，不涉及宿主行為。驗證方式是單元測試，加上用 0.2.4 的 CLI 讀驗收 session 的真實紀錄；沒有另做第五輪宿主驗收。

## 結論

四輪宿主驗收（hands 0.2.0–0.2.3）通過。各輪的發現都已修正，或記為宿主行為。

- **已在宿主驗證**：
  - skill 載入；委派 subagent，含結果檔交接與等待方式；
  - 沉澱、去重、補充升版；
  - 漸進式載入與計次、查無；
  - 查來源、還原、停用；
  - 批次沉澱與中斷接續；
  - 整理：補充＋停用、修正、merge；
  - render 的助手進度說明、跨 session 訊息、分頁、壓縮摘要標示；
  - 每次保存後同步到 bare 遠端。
- **只有自動測試或 CLI 實測**：
  - merge 新成果第 1 版的修改原因（E51）；
  - 安裝程式把路徑參數轉成絕對路徑（E52）；
  - 0.2.4 的顯示調整（E53、E54）；
  - 一個批次實際萃取多個 session。
- **方式的界線**：見「環境與方式」。驗收由依 brief 操作的 Agent session 執行；宿主會不會只憑觸發詞自動選中 hands skill，沒有驗證（R2）。
- **收尾**：驗收結束後，已刪除 repo 中 git-excluded 的測試 skills 與 ClaudeX 寫入工具 deny 設定（`.claude/`、`hostcheck/`）。隔離資料仍在開發 session 的 scratchpad，重開機可能被清除；結果以本文件為準。

## 與 ClaudeX 的觸發重疊（R2）

- 驗收 session 觀察到：
  - 「幫我沉澱這段對話」符合 claudex-memory 的觸發詞，ClaudeX MCP 指示也要求在沉澱時提出全域條目；
  - 查詢與還原的說法也接近 ClaudeX 的觸發詞。
- 本次驗收一律明確呼叫 hands-* skills，ClaudeX 寫入工具也在專案設定中 deny，所以沒有實際衝突。
- 第二至四輪的說法（沉澱習慣、批次沉澱 session、整理並合併重複的經驗、沉澱偏好）也符合 claudex-memory 的觸發詞，同樣都由 hands-* 處理。
- 使用者決定維持已確認的 S02 範例文字，另外提示可以說「用 hands …」或 `/hands-distill`。
