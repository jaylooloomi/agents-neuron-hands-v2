# 開發進度（hands v2）

這份紀錄供 context 壓縮或換 Agent 後接續，不是沉澱成果。

- 規格：以 `docs/` 的 planning 為準（交接版本：docs/ 頂層 MD 與 images/，commit 5c068b0）。
- 工程決策：[docs/dev/engineering-decisions.md](docs/dev/engineering-decisions.md)（E01–E52）。
- 驗收證據：[docs/dev/evidence/](docs/dev/evidence/README.md)。
- 風險清單：[docs/dev/risks.md](docs/dev/risks.md)。
- 分支：`feature/hands-v2`。使用者已授權（2026-12-10）：以規劃交接 commit 5c068b0 建立 main、推送兩個分支並開 PR；宿主驗收通過、證據寫好後由開發 Agent 合併。
- 測試：`.venv/Scripts/python.exe -m pytest -q`，最近一次 121 項全數通過（含程式審查回歸測試 8 項，見 E37–E41；宿主驗收回歸測試 9 項，見 E42–E43、E46–E47、E49–E50、E52）。
- 工具版本：0.2.3（schema 2，API v1）。
- 最後更新：2026-12-10。

## 交付對照（S01–S09）

狀態圖例：

| 符號 | 意義 |
|---|---|
| ✅ | 已實作且有證據 |
| 🟡 | 已實作、待真實宿主驗收 |
| ⛔ | 受阻 |
| ⏸ | 待使用者決定 |
| — | 不在目前範圍 |

| ID | 已確認要求（摘要） | 階段 | 模組 | 證據 | 狀態 |
|---|---|---|---|---|---|
| S01 | 一句話安裝；兩專案分開；已有資料保留、無則 clone、未初始化才建庫；CLI 按需啟動、已運行沿用；四項驗收；重跑保留 | 第一階段 | scripts/bootstrap.py、cli/install.py、cli/service.py、INSTALL.md | test_install.py。隔離環境真實 bootstrap 六個情境：全新 8.9 秒、重跑全沿用、異常停止自動重啟、0.1.0→0.2.0 升級、從快照還原 8.5 秒（[evidence](docs/dev/evidence/2026-12-10-isolated-e2e.md)） | ✅（正式環境安裝：使用者決定宿主驗收通過後進行） |
| S02 | 安裝回報與 README 提供兩段範例 prompt，只列已支援操作 | 第一階段 | install.py `EXAMPLE_PROMPTS`、README.md | test_fresh_install_*；每次實際安裝回報都有輸出 | ✅ |
| S03 | 舊 session 觸發沉澱；主 Agent 委派 subagent；Python 查詢與保存；缺漏回報；不生成 skill | 第一階段 | skills distill、extract、classify、compare；core；cli sessions | API 與 CLI 已實測。宿主驗收第一、二輪通過：委派 subagent 萃取與比對、結果檔交接、新增、去重、補充升版，含反斜線與 `<…>` 的內容逐字保存（[evidence](docs/dev/evidence/2026-12-10-host-acceptance.md)） | ✅ |
| S04 | 工作完成、對話結束、壓縮前自動觸發 | 後續 | — | 起步維持手動，不接 hooks | — |
| S05 | 依任務名稱漸進式載入：摘要 → 選擇 → 全文；手動 load skill | 第一階段（手動） | skill load；find／get | test_search.py、test_core_read.py。宿主驗收第一輪通過：find 後以 purpose=task 讀全文（use_count 0 → 1）、無關任務直接回報查無 | ✅ |
| S06 | 異常如實回報、有限重試；人工查來源、修正、停用、單筆還原，保留版本 | 後續 | core revisions／restore；API；skill adjust | test_followups.py；隔離環境 CLI 實測：歷史、修正、還原到第 1 版、還原後來源回到該版。宿主驗收：第一輪 hands-adjust 查來源與歷史、還原到第 1 版得到第 3 版；第二輪整理時停用一筆並寫明原因 | ✅ |
| S07 | 夜間排程啟動宿主 Agent 執行批次沉澱或整理 | 後續 | 只提供範本（docs/operations.md） | 不建立任何排程。使用者決定（2026-12-10）：宿主驗收通過後再決定排程細節 | ⏸ |
| S08 | 批次沉澱：日期、專案或多 session；逐 session 進度、中斷接續、避免重複 | 後續 | cli sessions list／render；batch API；skill batch-distill | test_followups.py；隔離環境 CLI 實測：建立批次、done／failed、接續、新批次自動略過已處理 session。宿主驗收第二輪通過：依日期與專案列出、建立批次、指定 session 標為 skipped、中斷後從 open 批次接續、完成後批次 completed（實際萃取多個 session 只在 CLI 實測） | ✅ |
| S09 | 整理已保存成果：去重、補充、合併、修正、過時標記，保留來源與版本 | 後續 | merge API；skill organize | test_followups.py（原子性、失敗不寫入）；隔離環境 CLI 實測整併。宿主驗收第二輪通過補充＋停用、修正與並存；第三輪通過 merge：互補的兩筆整併成一筆，derived_from、來源、停用原因與版本都正確 | ✅ |

## 委託完成條件（開發執行約定 §6）

| # | 條件 | 證據 | 狀態 |
|---|---|---|---|
| 1 | 乾淨環境安裝、按需啟動、重跑保留、範例；README 可重現 | test_install.py；隔離環境 bootstrap 六情境；README、INSTALL、operations | ✅ |
| 2 | 真實 Claude Code 宿主驗證 skill 路徑與手動沉澱 | 新的桌面 session 驗收。第一輪（0.2.0）通過：skill 載入、委派 subagent 萃取與比對、新增、去重、補充升版、task 載入計次、查無、查來源與還原、同步到 bare 遠端。第二輪（0.2.1）通過：第一輪三個宿主問題的修正、批次沉澱與接續、整理。第三輪（0.2.2）通過：跨 session 訊息收錄、merge 整併。頁長與壓縮摘要標示的新發現已在 0.2.3 修正（E49–E52），第四輪確認中（[evidence](docs/dev/evidence/2026-12-10-host-acceptance.md)） | 🟡 |
| 3 | 搜尋摘要、讀全文、來源與版次；避免重複；修訂保留舊版與原因；不同情境不覆蓋；同一交易 | test_core_write.py、test_core_read.py、test_followups.py | ✅ |
| 4 | 繁中與英文錯誤訊息搜尋；關鍵字非唯一入口；更新後無過時快取；計次正確不灌高 | test_search.py、test_cache.py、test_core_read.py | ✅ |
| 5 | 版本衝突、無效輸入、失敗交易、並行寫入、重試邊界；重送持久化與重啟 | test_core_write.py、test_concurrency.py（多執行緒＋多程序）、test_followups.py | ✅ |
| 6 | 隔離 Git 遠端驗證快照、manifest、還原、補推；push 失敗不撤銷保存 | test_sync.py 11 項；隔離環境快照還原與 manifest 核對 | ✅ |
| 7 | 後續已確認能力按階段補齊真實驗收 | S06、S08、S09（含 merge）已在宿主驗收通過。S07：使用者決定宿主驗收通過後再定 | 🟡 |
| 8 | 可安裝的程式與 skills、測試結果、操作說明、與程式一致的規格、風險清單 | 分支內容；[api-contract](docs/dev/api-contract.md)；[operations](docs/operations.md)；[risks](docs/dev/risks.md)；[evidence](docs/dev/evidence/README.md) | ✅ |

## 使用者決定（2026-12-10）

| 事項 | 決定 | 說明 |
|---|---|---|
| 真實宿主驗收 | 開新的桌面 session 驗收，不登入 CLI | 已啟動驗收 session；這個資料夾備有 git-excluded 的測試 skills 與 ClaudeX 寫入工具 deny 設定 |
| 推送工具程式碼 | 以規劃交接 commit 5c068b0 建立 main，推送 main 與 `feature/hands-v2`，開 PR | 工具倉庫是公開倉庫；推送前已檢查檔案內容與 commit 訊息，沒有 token 或私人 email |
| 合併 PR | 宿主驗收通過、證據寫好後，由開發 Agent 合併 | 合併後 GitHub 預設分支才有程式，一句話安裝才能用 |
| 正式環境安裝 | 宿主驗收通過後再裝 | 照 INSTALL.md 從 GitHub 安裝，所以排在 PR 合併之後。寫入位置：clone 資料專案到 D:/git、skills 到 ~/.claude/skills、首次推送初始快照到私有的 hands-memory-v2 遠端 |
| 與 ClaudeX 的觸發重疊（R2） | 維持已確認的 S02 範例文字 | 保留「用 hands …」或 `/hands-distill` 的提示（安裝回報、README、operations）；宿主驗收時觀察實際觸發 |
| S07 排程 | 宿主驗收通過後再決定 | 屆時決定排程工具、時間、範圍、預算與失敗通知；範本見 operations.md。在那之前不建立任何排程 |

## 目前失敗與風險

- 沒有失敗的測試。
- Starlette 提示 TestClient 改用 httpx2 的棄用警告，不影響功能。
- 風險與宿主限制見 [docs/dev/risks.md](docs/dev/risks.md)（R1–R16）。

## 下一步

1. 第四輪宿主驗收（0.2.3）結束後，核對隔離工作庫與對話紀錄，結果補進 [host-acceptance](docs/dev/evidence/2026-12-10-host-acceptance.md)。第一至三輪已通過；第四輪涵蓋：
   - render 每頁都直接在 Bash 顯示，不被另存成檔案；壓縮摘要的新標示；
   - 委派 subagent 萃取時，主 Agent 依新的等待方式（沒有其他工作就結束這一輪等通知）。

   驗收用的隔離資料暫存在 session scratchpad，重開機可能被清除；被清除時依 host-observations 的步驟 1 重建：

   | 項目 | 位置 |
   |---|---|
   | 測試專案 | `C:/Users/User/AppData/Local/Temp/claude/s/859437876749/scratchpad/host-acceptance/project`（9 個專案層 skills、ClaudeX 寫入工具 deny 設定） |
   | HANDS_HOME | `…/host-acceptance/hands-home` |
   | 本機 bare 遠端 | `…/host-acceptance/remote/agents-neuron-hands-memory-v2.git` |
2. 驗收通過後，依序：
   - 刪除 git-excluded 的 `.claude/` 與 `hostcheck/`，避免之後在這個資料夾開的 session 載入測試用 skills；
   - 合併 PR；
   - 照 INSTALL.md 做正式環境安裝，核對安裝回報與首次同步。
3. 各輪的 skills 調整已在 0.2.1–0.2.3 完成（E44、E45、E48、E50）；第四輪若有新發現再調整。
4. 請使用者決定 S07 排程細節。
