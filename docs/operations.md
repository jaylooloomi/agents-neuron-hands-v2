# hands 操作與疑難排解

安裝見 [INSTALL.md](../INSTALL.md)，API 見 [dev/api-contract.md](dev/api-contract.md)。以下用 `hands` 代表管理 CLI：Windows 為 `~/.hands/runtime/Scripts/hands.exe`，macOS／Linux 為 `~/.hands/runtime/bin/hands`。

## 日常使用（skills）

skills 安裝在 `~/.claude/skills/hands-*`，新安裝或更新後要開新的對話才會載入。

| 想做的事 | 對 Agent 說（例） | skill |
|---|---|---|
| 沉澱目前或某段既有對話 | 「幫我沉澱這段對話中的工作經驗、操作習慣與流程，並告訴我新增或更新了什麼。」 | hands-distill |
| 依任務載入已保存的做法 | 「找出適用於「部署前檢查」的經驗、習慣與流程，說明做法及來源。」 | hands-load |
| 查來源、修正、停用、還原、標記驗證 | 「hands 裡那條部署流程的來源是哪段對話？」「把它還原到上一版」 | hands-adjust |
| 批次沉澱多個 session、接續上次批次 | 「用 hands 批次沉澱昨天在這個專案的對話」「繼續上次的批次沉澱」 | hands-batch-distill |
| 整理已保存成果（去重、整併、過時標記） | 「整理 hands 的成果，合併重複的經驗」 | hands-organize |
| 幫舊的流程與經驗補建議 prompt | 「幫舊的流程和經驗補建議 prompt」 | hands-organize |
| 檢查狀態、更新、同步問題 | 「檢查 hands 狀態」「更新 hands」 | hands-install |
| 用網頁瀏覽已保存的成果 | 「打開 hands 畫面」 | hands-load（執行 `hands ui`） |

hands-extract、hands-classify、hands-compare 是 subagent 用的指引，由主 Agent 委派時讀取，不需要直接呼叫。

如果同時裝了其他記憶工具，觸發詞可能互相搶。這時明確說「用 hands …」，或直接輸入 `/hands-distill`、`/hands-load` 等。

## 網頁畫面

`hands ui` 會在需要時啟動服務，再用預設瀏覽器打開畫面。網址是 `state/service.json` 的 `base_url`，預設 `http://127.0.0.1:48731/`；加 `--no-open` 只印網址。

- 只能看、不能改：要修正、停用、還原或標記驗證，用 hands-adjust。
- 版面分三欄：左邊依類型、領域瀏覽，點一下篩選，再點一次取消；中間是搜尋與結果清單，「共 N 筆結果」旁的四色數字是各類型的筆數，點了只看那一類；右邊是選取那一筆的詳情，分成全文、來源、歷史三個分頁。視窗較窄時，左邊收進「篩選」按鈕；再窄一點，清單與詳情分開顯示。
- 頂部右側是同步狀態（已同步、待推送等），只讀取狀態，不會觸發同步；工具版本用 `hands status` 查。按 Ctrl+K（Mac 是 ⌘K）跳到搜尋框。
- 建議 prompt 在詳情摘要卡的最後一列，按旁邊的複製圖示就能貼給 AI Agent；較長的先顯示 4 行，可以展開。瀏覽器不允許複製時，會選取整段文字，改按 Ctrl+C。標題下方的 ID 也可以複製，請 Agent 修改某一筆時用得到。
- 在畫面上看全文屬於維護讀取，不計任務使用次數。
- 只接受本機連線，頁面不從網路載入任何東西。
- 服務在執行時，網址可以加進書籤。重開機後服務不會自己啟動，要先執行 `hands ui` 或任何 hands 指令。

## 位置

| 項目 | 位置 |
|---|---|
| 設定 | `~/.hands/config.json`（資料專案路徑與遠端、skills 目錄、服務埠、同步參數） |
| 正式工作庫 | `~/.hands/data/hands.sqlite` |
| 結構升級前的備份 | `~/.hands/data/backup/`（不自動刪除） |
| 服務、同步、安裝狀態 | `~/.hands/state/`（service.json、sync-state.json、install-receipt.json、installed-skills.json、skill-updates/） |
| 記錄 | `~/.hands/logs/service.log`、`service-stderr.log` |
| render 快取 | `~/.hands/tmp/render-cache/`：`sessions render` 的轉換結果，內含對話文字。只在本機，3 天沒用到就自動刪除；也可以直接刪除 |
| 資料專案 | 預設 `D:/git/agents-neuron-hands-memory-v2`；快照在 `snapshots/hands.sqlite` 與 `snapshots/manifest.json` |

## 狀態與更新

```bash
hands status            # 工作庫筆數與資料版本、服務、同步、資料專案
hands status --json     # 完整細節
```

**更新：** 在工具專案執行 `git pull --ff-only`，再重跑 `python <工具專案>/scripts/bootstrap.py`。

- 既有設定、資料與你修改過的 skills 都會保留；修改過的 skill 的新版另存在 `state/skill-updates/`。
- 資料結構需要升級時，會先備份再遷移。
- 0.3.0 把資料庫升到第 3 版（成果多一個建議 prompt 欄位）。升級後 0.2.x 會拒絕開啟這個資料庫；要退回舊版，只能用 `data/backup/` 裡升級前的備份。
- 更新期間會短暫關閉服務並重新啟動。

## 快照同步

每次成功保存後，服務會在約 1 秒後合併做一次一致快照，接著只提交 `snapshots/` 的兩個檔案並推送到資料專案遠端。

- 本機保存與遠端同步是兩件事：推送失敗不會撤銷本機保存。
- 推送失敗時記為待補推，以 30 秒起、最長 15 分鐘的間隔自動重試；服務下次啟動時也會補做。
- 批次進度與載入計次不增加資料版本，不會單獨觸發同步。

```bash
hands sync              # 立即安排同步並等待結果（預設 30 秒）
```

| `last_error_code` | 意義 | 處理 |
|---|---|---|
| `offline` | 連不到遠端 | 本機已保存；網路恢復後會自動補推，或執行 `hands sync` |
| `auth` | 遠端拒絕認證 | 在終端機確認 `git -C <資料專案> push` 能成功（Git 認證由使用者設定，hands 不會代輸入） |
| `remote_missing` | 遠端倉庫不存在或無權限 | 檢查 `config.json` 的 `memory_remote` 與資料專案的 origin |
| `remote_diverged` | 遠端有本機沒有的提交（例如另一台電腦寫入） | 第一階段只支援單機寫入：hands 不強制推送、不自動合併。先決定以哪一邊為準，再手動處理 |
| `push_failed` | 其他推送錯誤 | 看 `hands status --json` 的 `last_error` 原文 |

## 服務

服務在任何 hands 指令需要時自動啟動，監聽 127.0.0.1，平常不需要手動管理。

```bash
hands service status
hands service stop          # 會先完成待處理的同步
hands service stop --force  # 服務沒有回應時
```

- 預設埠 48731，被占用時自動改用其他埠。實際位址寫在 `state/service.json`，CLI 會自己讀取。
- 服務異常結束時，下一個 hands 指令會自動重新啟動它。
- 不會設定開機自啟。

## 備份與還原

- **資料專案的快照就是備份：** 每個資料版本都有一個 Git 提交，可以用 `git log snapshots/manifest.json` 查歷史。
- **換電腦或重裝：** 新環境沒有本機工作庫時，安裝會從資料專案的最新快照還原，並驗證 sha256 與完整性。
- **需要用快照取代本機工作庫時**（例如本機檔案損壞）：
  1. 執行 `hands service stop`。
  2. 把 `~/.hands/data/hands.sqlite`（連同 `-wal`、`-shm`）移到別處保存，不要刪除。
  3. 重跑 bootstrap，會從快照還原。

  這會失去本機尚未同步的變更，先用 `hands status` 確認同步狀態。
- **單筆內容回到舊版：** 用 hands-adjust（「把某某成果還原到第 N 版」）。這會建立新版本，不刪除歷史。

## 批次沉澱與整理

**批次沉澱（hands-batch-distill）：**

- 依日期或專案列出 session（`hands sessions list --since 2026-12-09 --cwd <專案>`），建立批次後逐一處理，每個 session 的進度都會保存。
- 中斷後說「繼續上次的批次沉澱」，會從未完成的 session 接續。
- 已處理且內容沒變的 session 會自動略過。

**整理（hands-organize）：**

- 只處理已保存的成果，不重讀對話。
- 整併會新增一筆整併成果並停用原成果，保留來源與版本，不刪除資料。
- 過時標記需要具體依據；無人值守時只回報，不停用。

## 排程（S07）

hands 不會自己建立排程。要定時批次沉澱，讓宿主定時開一個 Agent session 執行 hands-batch-distill（或 hands-organize）：

| 選項 | 適用 | 限制 |
|---|---|---|
| Claude 桌面版的本機排程（建議） | 平常開著桌面版 | App 要開著、電腦要醒著才會準時執行；App 關著時，下次開啟會補跑，超過 7 天的錯過執行會略過 |
| Windows 工作排程器＋`claude -p` | 本機無人值守、電腦整夜開機 | 需要 CLI 已登入；每次執行會消耗用量 |
| 雲端排程 | — | 雲端 Agent 連不到本機 `~/.hands` 與服務，不適用 |

### 桌面版排程的建議設定

在桌面版側邊欄的 Scheduled 建立排程，或請 Agent 代為建立。每次執行都是新的 session，看不到建立時的對話，所以 prompt 要自成一體，寫明：

- **無人值守**：不詢問使用者，用 hands-batch-distill 的「無人值守（排程觸發）時」規則。
- **範圍**：前一天（Bash：`date -d yesterday +%F`）、所有專案（`sessions list --all-projects`）；先接續 open 的批次。
- **預算**：每次最多處理幾個 session（例如 10），其餘留到下次接續。
- **略過**：
  - user_turns 為 0 的 session：其他排程或自動執行的對話（例如其他記憶工具每小時的排程提煉），以及本排程自己的執行。不略過的話，它們會占滿預算；
  - 含測試資料的對話，例如開發或驗收 hands 時的 session（列出 session_id）；
  - 其他對話中為了測試而編的範例內容。
- **衝突與過時**：只列入回報，不覆蓋、不停用既有成果。
- **回報**：處理範圍、每個 session 的結果、未完成項目、同步狀態。

注意：

- 排程沿用建立它那個 session 的工作資料夾，執行時也會載入該資料夾的 CLAUDE.md。
- 權限依排程儲存的模式；沒有儲存時，用 Claude Code 設定的預設模式。預設模式會詢問權限時，第一次在 App 按「Run now」核准需要的工具，之後的執行會沿用。
- 失敗通知：App 的桌面通知（依 App 的通知設定）。每次執行的最後一則訊息是回報，可在 Scheduled 的執行紀錄查看。
- 用量：每次執行都會消耗用量，並隨前一天的對話量增加。第一次執行處理 4 個 session、約 1.08 萬筆紀錄，輸出約 43 萬 tokens。可以用每次的 session 上限控制用量。

這台電腦實際採用的設定、第一次執行的結果與用量，見 [evidence/2026-12-11-s07-schedule.md](dev/evidence/2026-12-11-s07-schedule.md)。

### Windows 工作排程器範本

需要 CLI 已登入，目前沒有採用。旗標已對照本機 claude.exe 2.1.322 的 `--help`，但沒有實際執行過：

```powershell
# 範本：未建立。<專案目錄>、時間、範圍、session 上限都需依使用者決定填入。
$claude = "$env:USERPROFILE\.local\bin\claude.exe"
$prompt = '用 hands 批次沉澱昨天在這個專案的對話，最多處理 10 個 session；遇到需要判斷的衝突只列入回報、不要覆蓋既有成果。'
$action = New-ScheduledTaskAction -Execute $claude -Argument "-p `"$prompt`" --max-budget-usd 3" -WorkingDirectory '<專案目錄>'
$trigger = New-ScheduledTaskTrigger -Daily -At 2:00am
# Register-ScheduledTask -TaskName 'hands-nightly-batch' -Action $action -Trigger $trigger   ← 使用者同意後才執行
```

hands-batch-distill 與 hands-organize 都有「無人值守時」規則：只處理預先定義的範圍，衝突與過時判斷只回報不修改。

## 疑難排解

| 症狀 | 原因與處理 |
|---|---|
| `hands call` 回報 `API 路徑無效` | 在 Git Bash 下請寫 `v1/find`，不要加開頭斜線（Git Bash 會把 `/v1/...` 改寫成 Windows 路徑；新版 CLI 也會自動還原） |
| 請求中的中文變成亂碼或 `invalid_input` | 不要把中文放在命令列參數；用 heredoc＋`--stdin`，或寫成 UTF-8 檔案用 `--file` |
| `invalid_input` 的訊息提到控制字元（例如 U+0008） | 指令中的反斜線被宿主的 Bash 工具合併了（`\\b` 變成退格）：用 Write 工具把請求寫成 UTF-8 檔案，改用 `--file` 重送 |
| `version_conflict` | 成果已被其他操作修改：重新讀取、比對後再送，不要直接覆蓋 |
| 網頁畫面打不開，或顯示「hands 服務沒有在執行」 | 服務沒有在執行（例如剛重開機）：執行 `hands ui`，會先啟動服務再打開畫面；畫面已經開著的話，重新整理即可 |
| `request_id_conflict` | 同一個 request_id 被用在不同內容：新的請求請換新的 ID |
| `busy`（503） | 資料庫暫時忙碌：用同一個 request_id 原樣重送 |
| 安裝回報資料專案「無法辨識」 | 目標路徑已有其他內容：hands 不會覆蓋，請改用 `--memory-dir` 指定其他位置或自行整理該目錄 |
| 安裝回報 `incompatible_database` | 工作庫是較新版本的工具建立的：先更新工具，不要用舊工具覆蓋 |
| 出現標題是 `…\Scripts\python.exe` 的空白黑色視窗 | PR #4 之前的版本在 Windows 背景啟動服務時會配到看得見的主控台。關掉視窗會停止服務，下一個 hands 指令會自動重新啟動。更新到含 PR #4 的版本後，服務改用 pythonw.exe，不再出現 |
| skill 沒有被觸發 | 新安裝或更新後要開新對話；仍不觸發時直接輸入 `/hands-distill` 等 |
| 其他錯誤 | `~/.hands/logs/service.log`、`service-stderr.log`，以及 `hands status --json` |
