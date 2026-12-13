# 驗收證據

這裡的證據都在 Windows 10 開發機上實際執行取得：

- 隔離的 HANDS_HOME、CLAUDE_CONFIG_DIR、skills 目錄；
- 本機 bare Git 遠端；
- 合成的測試資料與測試對話。

全程沒有使用正式資料遠端、真實私人對話或使用者的 `~/.claude/skills`。

例外：宿主驗收在使用者的 Claude 桌面 app 進行，CLAUDE_CONFIG_DIR 無法隔離。改用專案層 skills 指向隔離的 HANDS_HOME，並用專案設定擋住 ClaudeX 的寫入工具（見 host-acceptance）。

正式環境安裝（real-install）與 S07 是在使用者的實際環境執行，使用正式資料遠端與 `~/.claude/skills`。S07 依使用者決定沉澱真實對話，所以證據只記數量與識別碼，不記對話內容與成果標題。網頁畫面的瀏覽器實測依使用者同意，用正式工作庫的唯讀快照（隔離的 HANDS_HOME、另一個埠、關閉同步），證據只記數量與查詢用的關鍵字，不記成果標題或內容。建議 prompt 的遷移演練依使用者核准的設計，也用正式工作庫的唯讀快照，證據只記筆數與檢查結果；它的瀏覽器實測只用合成資料。既有成果補建議 prompt 是依使用者同意在正式環境寫入，證據同樣只記數量與識別碼。三欄工作台的瀏覽器實測用合成的範例資料，另外用正式工作庫的唯讀快照檢查長內容，證據只記識別碼與數量。名稱、右上角與左下角（0.3.2）的瀏覽器實測只用合成的範例資料；正式環境只讀了工作目錄的大小與同步狀態的欄位。

指令透過 Git Bash 執行，這是 Windows 上 Claude Code Bash 工具使用的 shell。

| 檔案 | 內容 |
|---|---|
| [2026-12-10-isolated-e2e.md](2026-12-10-isolated-e2e.md) | 真實 bootstrap 在隔離環境的六個情境：全新安裝、重跑、異常停止、0.1.0→0.2.0 升級（schema 遷移、skills 保留）、後續能力（歷史／還原／整併／批次）、新環境從快照還原 |
| [2026-12-10-real-install.md](2026-12-10-real-install.md) | 正式環境安裝：PR 合併後照 INSTALL.md 從 GitHub 安裝，核對私有資料遠端、設定、skills，並確認沒有建立排程或開機自啟 |
| [2026-12-11-s07-schedule.md](2026-12-11-s07-schedule.md) | S07 夜間排程：桌面版排程 `hands-nightly-batch` 的設定；手動觸發一次，實際沉澱前一天的真實對話（4 個 session，新增 133、更新 6），核對批次、來源、版本與私有遠端的快照；這次執行的用量；2026-12-12 第一次定時執行（1 個 session，新增 19），以及超大紀錄檔讀取太慢的觀察（R18） |
| [2026-12-12-render-large-session.md](2026-12-12-render-large-session.md) | R18 修正（0.2.5）：在 1.97 GB 的真實紀錄上比較 0.2.4 與 0.2.5 的讀取時間；render 快取、同一輪翻頁沿用同一份轉換、精簡讀法的效果 |
| [2026-12-12-windowless-service.md](2026-12-12-windowless-service.md) | 服務在 Windows 背景執行時跳出主控台視窗：原因、兩種啟動旗標的對照實測、PR #4 的修正與回歸測試，以及正式環境的查核 |
| [2026-12-12-update-0.2.5.md](2026-12-12-update-0.2.5.md) | 正式環境更新到 0.2.5：依 hands-install 的步驟 pull 並重跑安裝，以及安裝回報、服務、skills 與 render 的查核 |
| [2026-12-12-web-viewer.md](2026-12-12-web-viewer.md) | 網頁畫面（0.2.6）：打包檢查，以及用正式工作庫的唯讀快照在隔離環境做的瀏覽器實測 |
| [2026-12-12-update-0.2.6.md](2026-12-12-update-0.2.6.md) | 正式環境更新到 0.2.6：依 hands-install 的步驟 pull 並重跑安裝，以及安裝回報、服務、網頁畫面與 skills 的查核；在新的對話驗證「打開 hands 畫面」 |
| [2026-12-13-suggested-prompt.md](2026-12-13-suggested-prompt.md) | 建議 prompt（0.3.0）：自動測試、用正式工作庫唯讀快照做的 schema 2→3 遷移演練，以及用合成資料在隔離環境做的瀏覽器實測 |
| [2026-12-13-update-0.3.0.md](2026-12-13-update-0.3.0.md) | 正式環境更新到 0.3.0：依 hands-install 的步驟 pull 並重跑安裝；資料庫先備份再升到第 3 版；服務、工作庫、同步、網頁畫面與 skills 的查核 |
| [2026-12-13-backfill-prompts.md](2026-12-13-backfill-prompts.md) | 既有成果補建議 prompt：依 hands-organize 先給 3 筆樣本，使用者同意後補完 111 筆；草稿的檢查與抽查、逐筆寫入，以及寫入後的查核 |
| [2026-12-13-three-column-ui.md](2026-12-13-three-column-ui.md) | 網頁畫面改版成三欄工作台（0.3.1）：自動測試、和設計圖並排比對、各種寬度與深色模式、互動、用正式工作庫唯讀快照檢查長內容、任務使用次數，打包檢查發現的舊檔問題與 bootstrap 的修正（E62），以及 PR 審查指出的捲到底自動載入問題 |
| [2026-12-13-update-0.3.1.md](2026-12-13-update-0.3.1.md) | 正式環境更新到 0.3.1：依 hands-install 的步驟 pull 並重跑安裝；安裝前清掉 `build/lib`，舊的 `app.js` 不再出現；服務、工作庫、同步、網頁檔與網頁畫面的查核 |
| [2026-12-13-header-sidebar-panels.md](2026-12-13-header-sidebar-panels.md) | 名稱、右上角與左下角（0.3.2）：自動測試、和三張參考圖並排比對、12 種寬度的頂部、互動與 Esc 的順序、讀取失敗時的顯示；隔離環境的資料專案用 github.com 的示意網址，推送網址指向本機 bare 遠端；修正 0.3.1 同步狀態讀不到時顯示「null」的問題 |
| [2026-12-13-update-0.3.2.md](2026-12-13-update-0.3.2.md) | 正式環境更新到 0.3.2：依 hands-install 的步驟 pull 並重跑安裝；服務、工作庫、同步、新的 API（`remote_host`、`v1/about`）、網頁檔與網頁畫面的查核 |
| [2026-12-13-distilled-sessions.md](2026-12-13-distilled-sessions.md) | 已沉澱的對話（0.3.3）：示意資料（12 段虛構的對話，涵蓋四種狀態）、自動測試、瀏覽器實測、驗收時發現並修正的問題，以及名稱改成 Neuron Hands 之後 18 種寬度的頂部；PR #17 自動審查的兩項與修正；skills 的改動未經宿主驗證 |
| [2026-12-13-update-0.3.3.md](2026-12-13-update-0.3.3.md) | 正式環境更新到 0.3.3：依 hands-install 的步驟 pull 並重跑安裝；服務、skills、工作庫、同步、`v1/sessions`、網頁檔與網頁畫面的查核；審查後的改動在示意資料上的畫面 |
| [2026-12-13-ui-language.md](2026-12-13-ui-language.md) | 介面語言（0.3.4）：自動測試、語言的決定與切換、字型與換行、四種語言的版面量測（整頁、頂部每 10px、側欄、資訊卡）、開發中加的側欄拖拉、版本號與已沉澱的對話的位置，以及未驗證的項目 |
| [2026-12-10-host-observations.md](2026-12-10-host-observations.md) | 在 Claude Code 桌面宿主內觀察到的事實（環境變數、背景服務存活、Git Bash 路徑改寫）與宿主驗收的準備 |
| [2026-12-10-host-acceptance.md](2026-12-10-host-acceptance.md) | 真實宿主驗收（新的桌面 session）：skill 載入、委派 subagent、沉澱、去重、修訂、載入計次、查無、查來源與還原；四輪（0.2.0–0.2.3）通過；各輪發現的宿主問題與 0.2.1–0.2.4 的修正；batch-distill（含中斷接續）、organize（含 merge）、等待 subagent |

自動測試：`.venv/Scripts/python.exe -m pytest -q`，最近一次 299 項（含程式審查回歸測試 8 項，見 E37–E41；宿主驗收回歸測試 11 項，見 E42–E43、E46–E47、E49–E50、E52–E54；超大紀錄回歸測試 7 項，見 E56–E57；主控台視窗回歸測試 5 項，見 E58；網頁畫面測試 33 項，見 E59–E61；建議 prompt 測試 15 項，見 E60；find 各類型數量與未指定領域 7 項、Node 純函式測試 1 項（執行 25 個 Node 測試），見 E61；bootstrap 4 項，見 E62；名稱、右上角與左下角 24 項，Node 測試增加到 39 個，見 E63；已沉澱的對話 80 項，Node 測試增加到 52 個，見 E64）：全部通過（2026-12-13，合併 0.3.3 之後）。`test_server_lifecycle` 在 CPU 被其他工作占滿時會失敗，0.3.2 也一樣（見 distilled-sessions）。

宿主驗收的界線：自動測試與 CLI 端到端執行不等於「Claude Code 實際載入 skill、委派 subagent、依 skill 完成沉澱與載入」的宿主驗收。那部分見 host-acceptance，其中也寫明這次驗收方式本身的界線。
