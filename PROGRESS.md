# 開發進度（hands v2）

這份紀錄供 context 壓縮或換 Agent 後接續，不是沉澱成果。

- 規格：以 `docs/` 的 planning 為準（交接版本：docs/ 頂層 MD 與 images/，commit 5c068b0）。
- 工程決策：[docs/dev/engineering-decisions.md](docs/dev/engineering-decisions.md)（E01–E65）。
- 驗收證據：[docs/dev/evidence/](docs/dev/evidence/README.md)。
- 風險清單：[docs/dev/risks.md](docs/dev/risks.md)。
- 分支：`feature/hands-v2`。使用者已授權（2026-12-10）：以規劃交接 commit 5c068b0 建立 main、推送兩個分支並開 PR；宿主驗收通過、證據寫好後由開發 Agent 合併。已合併到 main 的 PR（日期，merge commit）：
  - PR #1（2026-12-10，`bfa8d20`）：第一版，包含核心、API、CLI、快照同步、安裝與 skills。
  - PR #2（2026-12-11，`d6dba46`）：文件，正式環境安裝與 S07 的證據。
  - PR #3（2026-12-12，`469b52a`）：S07 操作說明、batch-distill 頁長說明、第一次定時執行的證據。
  - PR #4（2026-12-12，`2912ece`）：服務在 Windows 背景執行時不跳出主控台視窗。
  - PR #5（2026-12-12，`46bb64a`）：0.2.5，包含 R18 修正，以及 PR #4 的回歸測試與文件。
  - PR #6（2026-12-12，`f0d8cf0`）：文件，正式環境更新到 0.2.5 的結果與證據。
  - PR #7（2026-12-12，`d613129`）：文件，PROGRESS 開頭的分支說明補上 PR #4–#6。
  - PR #8（2026-12-12，`19a75d5`）：0.2.6，唯讀網頁畫面（`hands ui`）。
  - PR #9（2026-12-12，`b133424`）：文件，正式環境更新到 0.2.6 的結果與證據。
  - PR #10（2026-12-13，`c31e4b0`）：0.3.0，建議 prompt 欄位；網頁畫面只顯示 SQLite 的資料。
  - PR #11（2026-12-13，`104d435`）：文件，正式環境更新到 0.3.0 的結果與證據。
  - PR #12（2026-12-13，`7fc6ede`）：0.3.1，網頁畫面改版成三欄工作台；bootstrap 安裝前清掉 `build/lib`（E62）。
  - PR #13（2026-12-13，`16a100f`）：文件，正式環境更新到 0.3.1 的結果與證據。
  - PR #14（2026-12-13，`eb4c23a`）：文件，使用者確認 0.3.1 的複製按鈕可以複製。
  - PR #15（2026-12-13，`068f277`）：0.3.2，名稱改 First Hands，加上右上角、左下角與設定、說明視窗。
  - PR #16（2026-12-13，`a051c4f`）：文件，正式環境更新到 0.3.2 的結果與證據。
  - PR #17（2026-12-13，`d7434e9`）：0.3.3，已沉澱的對話；名稱改 Neuron Hands。
  - PR #18（2026-12-13，`a719837`）：文件，正式環境更新到 0.3.3 的結果與證據。
- 測試：`.venv/Scripts/python.exe -m pytest -q`，最近一次 312 項（含程式審查回歸測試 8 項，見 E37–E41；宿主驗收回歸測試 11 項，見 E42–E43、E46–E47、E49–E50、E52–E54；超大紀錄回歸測試 7 項，見 E56–E57；主控台視窗回歸測試 5 項，見 E58；網頁畫面測試 33 項，見 E59–E61；建議 prompt 測試 15 項，見 E60；find 各類型數量與未指定領域 7 項、Node 純函式測試 1 項（執行 25 個 Node 測試），見 E61；bootstrap 4 項，見 E62；名稱、右上角與左下角 24 項，Node 測試增加到 39 個，見 E63；已沉澱的對話 80 項，Node 測試增加到 52 個，見 E64；介面語言 13 項，Node 測試增加到 88 個，見 E65）：全部通過（2026-12-13，`feature/hands-v2` 的 0.3.4）。`test_server_lifecycle` 在 CPU 被其他工作占滿時會失敗，0.3.2 也一樣（見「目前失敗與風險」）。
- 工具版本：main 與正式環境是 0.3.3（schema 3，API v1；PR #17，`d7434e9`，見「下一步」9）。`feature/hands-v2` 是 0.3.4（介面語言），使用者同意推送、開 PR（見「下一步」10）。
- 最後更新：2026-12-13。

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
| S01 | 一句話安裝；兩專案分開；已有資料保留、無則 clone、未初始化才建庫；CLI 按需啟動、已運行沿用；四項驗收；重跑保留 | 第一階段 | scripts/bootstrap.py、cli/install.py、cli/service.py、INSTALL.md | test_install.py。隔離環境真實 bootstrap 六個情境：全新 8.9 秒、重跑全沿用、異常停止自動重啟、0.1.0→0.2.0 升級、從快照還原 8.5 秒（[evidence](docs/dev/evidence/2026-12-10-isolated-e2e.md)） | ✅（正式環境已安裝，見 [real-install](docs/dev/evidence/2026-12-10-real-install.md)） |
| S02 | 安裝回報與 README 提供兩段範例 prompt，只列已支援操作 | 第一階段 | install.py `EXAMPLE_PROMPTS`、README.md | test_fresh_install_*；每次實際安裝回報都有輸出 | ✅ |
| S03 | 舊 session 觸發沉澱；主 Agent 委派 subagent；Python 查詢與保存；缺漏回報；不生成 skill | 第一階段 | skills distill、extract、classify、compare；core；cli sessions | API 與 CLI 已實測。宿主驗收通過：委派 subagent 萃取與比對、結果檔交接、新增、去重、補充升版，含反斜線與 `<…>` 的內容逐字保存；第四輪確認新的等待方式：派出 subagent 後結束這一輪，由完成通知喚醒接續（[evidence](docs/dev/evidence/2026-12-10-host-acceptance.md)） | ✅ |
| S04 | 工作完成、對話結束、壓縮前自動觸發 | 後續 | — | 起步維持手動，不接 hooks | — |
| S05 | 依任務名稱漸進式載入：摘要 → 選擇 → 全文；手動 load skill | 第一階段（手動） | skill load；find／get | test_search.py、test_core_read.py。宿主驗收第一輪通過：find 後以 purpose=task 讀全文（use_count 0 → 1）、無關任務直接回報查無 | ✅ |
| S06 | 異常如實回報、有限重試；人工查來源、修正、停用、單筆還原，保留版本 | 後續 | core revisions／restore；API；skill adjust | test_followups.py；隔離環境 CLI 實測：歷史、修正、還原到第 1 版、還原後來源回到該版。宿主驗收：第一輪 hands-adjust 查來源與歷史、還原到第 1 版得到第 3 版；第二輪整理時停用一筆並寫明原因 | ✅ |
| S07 | 夜間排程啟動宿主 Agent 執行批次沉澱或整理 | 後續 | 宿主排程（Claude 桌面版本機排程）；skill batch-distill 的無人值守規則 | 使用者決定（2026-12-11）：桌面版排程 `hands-nightly-batch`，每天 02:00，處理前一天所有專案，每次最多 10 個 session。建立後用「立即執行」觸發一次：4 個 session 完成、1 個略過，新增 133 筆、更新 6 筆，沒有失敗或未解衝突，快照已推送到私有遠端；開發 session 另外核對了批次、來源、版本與遠端快照。2026-12-12 02:04 排程第一次自動執行，處理 1 個 session、新增 19 筆（[evidence](docs/dev/evidence/2026-12-11-s07-schedule.md)） | ✅ |
| S08 | 批次沉澱：日期、專案或多 session；逐 session 進度、中斷接續、避免重複 | 後續 | cli sessions list／render；batch API；skill batch-distill | test_followups.py；隔離環境 CLI 實測：建立批次、done／failed、接續、新批次自動略過已處理 session。宿主驗收第二輪通過：依日期與專案列出、建立批次、指定 session 標為 skipped、中斷後從 open 批次接續、完成後批次 completed（實際萃取多個 session 只在 CLI 實測） | ✅ |
| S09 | 整理已保存成果：去重、補充、合併、修正、過時標記，保留來源與版本 | 後續 | merge API；skill organize | test_followups.py（原子性、失敗不寫入）；隔離環境 CLI 實測整併。宿主驗收第二輪通過補充＋停用、修正與並存；第三輪通過 merge：互補的兩筆整併成一筆，derived_from、來源、停用原因與版本都正確 | ✅ |

## 委託完成條件（開發執行約定 §6）

| # | 條件 | 證據 | 狀態 |
|---|---|---|---|
| 1 | 乾淨環境安裝、按需啟動、重跑保留、範例；README 可重現 | test_install.py；隔離環境 bootstrap 六情境；README、INSTALL、operations；正式環境照 INSTALL.md 安裝通過（[real-install](docs/dev/evidence/2026-12-10-real-install.md)） | ✅ |
| 2 | 真實 Claude Code 宿主驗證 skill 路徑與手動沉澱 | 新的桌面 session 驗收。第一輪（0.2.0）通過：skill 載入、委派 subagent 萃取與比對、新增、去重、補充升版、task 載入計次、查無、查來源與還原、同步到 bare 遠端。第二輪（0.2.1）通過：第一輪三個宿主問題的修正、批次沉澱與接續、整理。第三輪（0.2.2）通過：跨 session 訊息收錄、merge 整併。第四輪（0.2.3）通過：頁長與壓縮摘要標示的修正、委派 subagent 時新的等待方式。第四輪的小發現已在 0.2.4 修正，只改顯示與 skills 的讀法說明，以單元測試與真實紀錄驗證（E53、E54）（[evidence](docs/dev/evidence/2026-12-10-host-acceptance.md)） | ✅ |
| 3 | 搜尋摘要、讀全文、來源與版次；避免重複；修訂保留舊版與原因；不同情境不覆蓋；同一交易 | test_core_write.py、test_core_read.py、test_followups.py | ✅ |
| 4 | 繁中與英文錯誤訊息搜尋；關鍵字非唯一入口；更新後無過時快取；計次正確不灌高 | test_search.py、test_cache.py、test_core_read.py | ✅ |
| 5 | 版本衝突、無效輸入、失敗交易、並行寫入、重試邊界；重送持久化與重啟 | test_core_write.py、test_concurrency.py（多執行緒＋多程序）、test_followups.py | ✅ |
| 6 | 隔離 Git 遠端驗證快照、manifest、還原、補推；push 失敗不撤銷保存 | test_sync.py 11 項；隔離環境快照還原與 manifest 核對 | ✅ |
| 7 | 後續已確認能力按階段補齊真實驗收 | S06、S08、S09（含 merge）已在宿主驗收通過。S07：桌面版排程已建立；依使用者決定，以手動觸發一次當驗收，實際沉澱前一天的真實對話並同步到私有遠端（[evidence](docs/dev/evidence/2026-12-11-s07-schedule.md)）；2026-12-12 02:04 已依排程自動執行一次 | ✅ |
| 8 | 可安裝的程式與 skills、測試結果、操作說明、與程式一致的規格、風險清單 | 分支內容；[api-contract](docs/dev/api-contract.md)；[operations](docs/operations.md)；[risks](docs/dev/risks.md)；[evidence](docs/dev/evidence/README.md) | ✅ |

## 使用者決定（2026-12-10 至 2026-12-13）

| 事項 | 決定 | 說明 |
|---|---|---|
| 真實宿主驗收 | 開新的桌面 session 驗收，不登入 CLI | 四輪通過；驗收用的 git-excluded 測試 skills 與 ClaudeX 寫入工具 deny 設定已在驗收後刪除 |
| 推送工具程式碼 | 以規劃交接 commit 5c068b0 建立 main，推送 main 與 `feature/hands-v2`，開 PR | 工具倉庫是公開倉庫；推送前已檢查檔案內容與 commit 訊息，沒有 token 或私人 email |
| 合併 PR | 宿主驗收通過、證據寫好後，由開發 Agent 合併 | 已合併（`bfa8d20`）；GitHub 預設分支有程式後，一句話安裝才能用 |
| 正式環境安裝 | 宿主驗收通過後再裝 | 已在 PR 合併後照 INSTALL.md 安裝：工具專案與資料專案在 D:/git、skills 在 ~/.claude/skills，初始快照已推送到私有的 hands-memory-v2 遠端（[real-install](docs/dev/evidence/2026-12-10-real-install.md)） |
| 與 ClaudeX 的觸發重疊（R2） | 維持已確認的 S02 範例文字 | 保留「用 hands …」或 `/hands-distill` 的提示（安裝回報、README、operations）；宿主驗收時觀察實際觸發 |
| S07 排程（2026-12-11） | Claude 桌面版本機排程；每天 02:00；前一天、所有專案；每次最多 10 個 session；衝突與過時只寫進回報 | 不需登入 CLI。App 要開著、電腦要醒著，錯過時下次開 App 補跑；完成時用 App 的桌面通知。排程 `hands-nightly-batch` 已建立，手動執行一次通過（[evidence](docs/dev/evidence/2026-12-11-s07-schedule.md)） |
| 文件 PR（2026-12-11） | 開 PR，由開發 Agent 合併 | 只含 PROGRESS 與 evidence 的更新；PR #2 已合併（`d6dba46`） |
| S07 操作說明與 skill 修正（2026-12-12） | 推送並合併；正式安裝先不更新 | 以 PR #3 合併。當時正式安裝維持 PR #1 的版本（程式相同，只差文件與 batch-distill 一行說明）；之後的安裝狀態見「下一步」3 |
| 0.2.5 交付（2026-12-12） | 推送、開 PR 合併，並更新正式安裝 | 內容是 R18 修正，以及 PR #4 的回歸測試與文件。以 PR #5 合併（`46bb64a`），正式環境同日更新到 0.2.5（[evidence](docs/dev/evidence/2026-12-12-update-0.2.5.md)） |
| 網頁畫面（2026-12-12） | 做一個簡單的唯讀網頁畫面，快速看到沉澱了哪些成果；只看成果，不含批次紀錄 | 由 hands 服務提供，用 `hands ui` 開啟（E59，[設計](docs/dev/specs/2026-12-12-web-viewer-design.md)）。使用者同意推送、合併並更新正式安裝；以 PR #8 合併（`19a75d5`），正式環境同日更新到 0.2.6（[evidence](docs/dev/evidence/2026-12-12-update-0.2.6.md)） |
| 建議 prompt（2026-12-12） | 流程與經驗多一個「建議 prompt」欄位，新增時必填，遇到相同情況時讓 AI Agent 直接參考；網頁畫面只顯示 SQLite 裡的資料，頂部只留成果筆數；版面小改，清單與篩選維持現狀 | 0.3.0，E60，[設計](docs/dev/specs/2026-12-12-suggested-prompt-design.md)。skills 不在 SQLite，所以畫面不顯示。已在 `feature/hands-v2` 實作，通過測試、遷移演練與瀏覽器實測（[evidence](docs/dev/evidence/2026-12-13-suggested-prompt.md)）；使用者同意推送、合併並更新正式安裝；以 PR #10 合併（`c31e4b0`），正式環境在 2026-12-13 更新到 0.3.0（[evidence](docs/dev/evidence/2026-12-13-update-0.3.0.md)） |
| 既有成果補建議 prompt（2026-12-13） | 先看 3 筆樣本；同意寫法後，照這個寫法補完全部 | 依 hands-organize 的「補建議 prompt」，111 筆啟用中的流程與經驗都已補上，每筆多一個版本（[evidence](docs/dev/evidence/2026-12-13-backfill-prompts.md)） |
| 網頁畫面改版（2026-12-13） | 照設計圖完整復刻三欄工作台；frontendspec 第 9 節的 8 個決定全部照建議；同意下載 34 個指定的 Lucide 圖示 | 0.3.1，E61、E62（[規格](docs/dev/specs/frontendspec.md)、[evidence](docs/dev/evidence/2026-12-13-three-column-ui.md)）。使用者看過並排截圖後同意通過，並同意推送、開 PR，再同意合併並更新正式環境（2026-12-13） |
| 名稱、右上角與左下角（2026-12-13） | 名稱改成「First Hands」；右上角加上「GitHub 已同步」、設定與帳號，左下角加上介面語言、深淺色、設定、說明與本機儲存，照三張參考圖；frontendspec 第 13 節的 7 題全部照建議；同意下載 Lucide 4 個圖示與 Octicons 的 GitHub 標誌 | 0.3.2，E63（[規格](docs/dev/specs/frontendspec.md) 第 13 節、[evidence](docs/dev/evidence/2026-12-13-header-sidebar-panels.md)）。Q7「已沉澱的對話」延到下一版。使用者看過並排截圖後同意通過，並同意推送、開 PR，再同意合併並更新正式環境（2026-12-13） |
| 已沉澱的對話（2026-12-13） | 列出 hands 處理過的對話（單次與批次沉澱），標出上次沉澱之後有沒有新訊息；有新訊息時只沉澱新的部分；hands-distill 也記處理紀錄；處理紀錄只留在這台電腦、不同步；設計的 7 題全部照建議 | 0.3.3，E64（[設計](docs/dev/specs/2026-12-13-distilled-sessions-design.md)、[evidence](docs/dev/evidence/2026-12-13-distilled-sessions.md)）。批次沉澱的略過規則一起改成看新訊息。使用者看過截圖後同意通過，並同意推送、開 PR，再同意合併並更新正式環境（2026-12-13） |
| 名稱改成 Neuron Hands（2026-12-13） | 頂部名稱由「First Hands」改成「Neuron Hands」 | 和 0.3.3 一起交付，只改畫面；窄畫面的頂部一起調整（[frontendspec](docs/dev/specs/frontendspec.md) 14.5） |
| 介面語言（2026-12-13） | 介面支援繁體中文、英文、日文、韓文；只翻介面，資料照 SQLite 存的內容顯示；設計的 7 題全部照建議 | 0.3.4，E65（[設計](docs/dev/specs/2026-12-13-ui-language-design.md)、[evidence](docs/dev/evidence/2026-12-13-ui-language.md)）。使用者看過截圖後同意通過，並同意推送、開 PR（2026-12-13） |
| 標題旁的版本號（2026-12-13） | 版本號也顯示在標題的地方 | 和 0.3.4 一起交付：「Neuron Hands v2」旁顯示工具版本，未滿 900px 收起（[frontendspec](docs/dev/specs/frontendspec.md) 15.6） |
| 側欄可以拖拉（2026-12-13） | 左側選單的分隔線可以左右拖拉 | 和 0.3.4 一起交付：寬版三欄才有，248–400px，按兩下回到預設，記在這個瀏覽器（15.5）。原先打算最窄 200px，實測繁體中文的標籤放不下，最窄改成預設寬度 |
| 已沉澱的對話移到上方（2026-12-13） | 「已沉澱的對話」移到側欄上方 | 和 0.3.4 一起交付：放在「成果庫」下面（15.7）。使用者在另一個對話提出，同意轉給開發 Agent |

## 目前失敗與風險

- `test_server_lifecycle` 在 CPU 被其他工作占滿時會失敗（2026-12-13，0.3.2 與 0.3.3 都一樣，見 [evidence](docs/dev/evidence/2026-12-13-distilled-sessions.md)；CPU 沒有被占滿時會通過，見 [update-0.3.3](docs/dev/evidence/2026-12-13-update-0.3.3.md)）：測試讀到 `service.json` 就馬上連線，服務這時可能還沒開始監聽。CLI 會等健康檢查成功，不受影響。要修的話，測試改成和 CLI 一樣，等健康檢查成功再繼續。其他測試都通過。
- S07 首次執行的用量：輸出約 43 萬 tokens、快取讀取約 5,000 萬 tokens（4 個 session、約 1.08 萬筆紀錄，全部用 Opus 5.5）。用量隨前一天的對話量增加，上限是每次 10 個 session（[evidence](docs/dev/evidence/2026-12-11-s07-schedule.md)）。
- 推送到遠端的快照，常比批次的最後一筆進度早一步：批次進度屬於運作表（R5），要等下一次成果變更才會進入遠端快照。兩次執行都觀察到，下一次執行時都已補上。成果本身一致，只影響從遠端還原後接續該批次的情況。
- 超大對話紀錄（R18）：0.2.4 的 render 每讀一頁都從頭解析整個紀錄檔，1.97 GB 的紀錄讀一頁要 11.8 秒，2026-12-12 的定時執行因此改用自己的讀法。0.2.5 已修正，做法是快取轉換結果並提供精簡讀法（[evidence](docs/dev/evidence/2026-12-12-render-large-session.md)）。
- Starlette 提示 TestClient 改用 httpx2 的棄用警告，不影響功能。
- 正式資料的成果都是「未驗證」（verification_status = unverified）：
  - 這是規格要求的狀態，不是缺陷。依 [Schema 規劃](docs/Schema規劃.md)，「已驗證」的判準不由 AI 自動升格，要由使用者在實際用過後，用 hands-adjust 標記。
  - §6 的完成條件驗證的是工具本身的行為，不要求每筆成果都已驗證。
  - 標記方式：只有使用者明確表示已在實際使用中驗證，hands-adjust 才把成果改為 verified（見 skills/mainagent/adjust 的「標記驗證」）。值域檢查見 test_core_write.py。
- 風險與宿主限制見 [docs/dev/risks.md](docs/dev/risks.md)（R1–R21）。

## 下一步

1. 已完成：宿主驗收四輪通過（[host-acceptance](docs/dev/evidence/2026-12-10-host-acceptance.md)）；PR #1 已合併；正式環境已安裝並完成首次同步（[real-install](docs/dev/evidence/2026-12-10-real-install.md)）；S07 排程已建立並手動執行一次（[s07](docs/dev/evidence/2026-12-11-s07-schedule.md)）。
2. 排程每天 02:00 自動執行（2026-12-12 已執行一次）：在 App 側邊欄的 Scheduled 查看執行紀錄與每次的回報。
3. 已合併到 main 的 PR：
   - PR #3：S07 的操作說明與 batch-distill 頁長說明；
   - PR #4：服務在 Windows 背景執行時不跳出主控台視窗（E58，[evidence](docs/dev/evidence/2026-12-12-windowless-service.md)）；
   - PR #5：0.2.5，包含 R18 修正，以及 PR #4 的回歸測試與文件。

   正式環境已在 2026-12-12 更新到 0.2.5（[evidence](docs/dev/evidence/2026-12-12-update-0.2.5.md)）：
   - 工具專案在 main `46bb64a`。
   - skills 已更新（batch-distill、distill、extract）。
   - 服務以 pythonw.exe 執行，快照已同步。
4. R18 的修正（快取轉換結果、精簡讀法）已安裝到正式環境。第一次用到它的定時執行是 2026-12-13 02:00，可以在 App 側邊欄的 Scheduled 查看那次的回報。
5. 網頁畫面（0.2.6，E59）已以 PR #8 合併到 main（`19a75d5`），並通過測試與瀏覽器實測（[evidence](docs/dev/evidence/2026-12-12-web-viewer.md)）。正式環境已在 2026-12-12 更新到 0.2.6（[evidence](docs/dev/evidence/2026-12-12-update-0.2.6.md)）：說「打開 hands 畫面」或執行 `hands ui`，就會打開畫面。已在新的對話驗證：說這句話會叫用 hands-load，並用預設瀏覽器打開畫面。
6. 建議 prompt（0.3.0，E60）已以 PR #10 合併到 main（`c31e4b0`），並通過測試、遷移演練與瀏覽器實測（[evidence](docs/dev/evidence/2026-12-13-suggested-prompt.md)）。正式環境已在 2026-12-13 更新到 0.3.0（[evidence](docs/dev/evidence/2026-12-13-update-0.3.0.md)）：
   - 資料庫先備份，再升到第 3 版；升級後，0.2.x 不能再開這個資料庫（R20）。
   - 待做：在宿主驗證沉澱時寫 prompt、載入時先列出 prompt。下一次 02:00 的定時執行也會照新規則沉澱。
   - 已完成（2026-12-13）：使用者看過 3 筆樣本後同意寫法，111 筆啟用中的流程與經驗都已補上建議 prompt（[evidence](docs/dev/evidence/2026-12-13-backfill-prompts.md)）。複製按鈕已在 0.3.1 由使用者確認可以複製（見 7）。
7. 網頁畫面改版成三欄工作台（0.3.1，E61）：使用者在 2026-12-13 提供設計圖，要求完整復刻；規格見 [frontendspec.md](docs/dev/specs/frontendspec.md)，第 9 節的 8 個決定全部照建議。
   - 已以 PR #12 合併到 main（`7fc6ede`），通過測試與瀏覽器實測（[evidence](docs/dev/evidence/2026-12-13-three-column-ui.md)）。正式環境已在 2026-12-13 更新到 0.3.1（[evidence](docs/dev/evidence/2026-12-13-update-0.3.1.md)）。
   - 後端：find 回傳各類型數量、可篩「未指定領域」；網頁靜態檔改成固定清單。
   - 打包檢查發現 setuptools 會把已刪除的 `web/app.js` 從 `build/lib` 再打包進去，正式環境的 runtime 也有這個舊檔；bootstrap 改成安裝前先清掉（E62）。更新正式環境時已清掉，runtime 不再有這個檔案。
   - 合併前，PR #12 的自動審查指出捲到底自動載入的兩個問題：換篩選時沿用舊清單的位置、下一頁失敗時不停重送。已修正並實測（`257d05a`）；GitHub 上的兩則審查意見沒有回覆。
   - 使用者看過和設計圖的並排截圖，同意通過，並同意推送、開 PR、合併與更新正式環境（2026-12-13）。使用者在正式環境用自己的瀏覽器試按複製按鈕，確認可以複製（2026-12-13；內建瀏覽器不允許寫入剪貼簿，所以由使用者試）。
8. 名稱、右上角與左下角（0.3.2，E63）：使用者在 2026-12-13 給三張參考圖，frontendspec 第 13 節的 7 題全部照建議，並要求名稱改成「First Hands」。
   - 已以 PR #15 合併到 main（`068f277`），通過測試與隔離環境的瀏覽器實測（[evidence](docs/dev/evidence/2026-12-13-header-sidebar-panels.md)）。正式環境已在 2026-12-13 更新到 0.3.2（[evidence](docs/dev/evidence/2026-12-13-update-0.3.2.md)）。
   - 實作時另外修正 0.3.1 的一個問題：同步狀態讀不到時，頂部多顯示「null」。
   - 使用者看過並排截圖後同意通過，並同意推送、開 PR，再同意合併並更新正式環境（2026-12-13）。合併前，PR #15 的自動審查沒有提出問題。
   - 正式環境的畫面顯示「GitHub 已同步」與帳號的第一個字；新的 API 不回傳網址與帳密。
   - 下一版（0.3.3）：見 9。
9. 已沉澱的對話（0.3.3，E64）：使用者在 2026-12-13 要能看出哪些對話已經沉澱過，對話有新資訊時只沉澱新的部分；設計的 7 題全部照建議（[設計](docs/dev/specs/2026-12-13-distilled-sessions-design.md)）。實作途中，使用者要求名稱改成「Neuron Hands」。
   - 已以 PR #17 合併到 main（`d7434e9`），通過測試與隔離環境的瀏覽器實測（[evidence](docs/dev/evidence/2026-12-13-distilled-sessions.md)）。正式環境已在 2026-12-13 更新到 0.3.3（[evidence](docs/dev/evidence/2026-12-13-update-0.3.3.md)）。
   - 使用者看過截圖後同意通過，並同意推送、開 PR，再同意合併並更新正式環境（2026-12-13）。
   - 合併前，PR #17 的自動審查提出兩項，都已修正（`e84260f`）：依成果來源推定的對話改成整段重新沉澱，沒有照建議沿用推定的時間（原因見 E64）；有任何一筆保存失敗時，hands-distill 不記處理紀錄，hands-batch-distill 標 failed。修正沒有再經自動審查。
   - 正式環境的 6 段對話都有處理紀錄，都沒有新訊息。
   - 待做（未驗證）：在新的對話驗證 hands-distill 開始前查處理紀錄、結束時記處理紀錄，hands-batch-distill 的新略過規則與 `--after`，以及審查後的兩條規則。
10. 介面語言（0.3.4，E65）：使用者在 2026-12-13 要求介面支援繁體中文、英文、日文、韓文，只翻介面，資料照 SQLite 存的內容顯示；設計的 7 題全部照建議（[設計](docs/dev/specs/2026-12-13-ui-language-design.md)）。
   - 已在 `feature/hands-v2` 完成，通過測試與隔離環境的瀏覽器實測（[evidence](docs/dev/evidence/2026-12-13-ui-language.md)）。
   - 使用者看過截圖後同意通過，並同意推送、開 PR（2026-12-13）。合併與更新正式環境，要使用者另外同意。
   - 實測時另外修正 0.3.3 就有的頂部問題：繁體中文接 GitHub 遠端時，600px 擠成三列，900px 右邊的按鈕超出視窗。
   - 開發中使用者另外要求三項，一起放在 0.3.4：名稱旁顯示工具版本、側欄寬度可以拖拉、「已沉澱的對話」移到「成果庫」下面（frontendspec 15.5–15.7）。
   - PR #19 的自動審查提出一項：瀏覽器不能存網站資料時，切換語言沒有作用。已修正（選擇改放在網址的 `?lang=`），在設定成封鎖網站資料的 Chrome 實測通過。
   - 未驗證：英、日、韓文由開發 Agent 翻譯，沒有母語者校對；已沉澱的對話的英、日、韓文 prompt，在 Claude Code 裡有沒有叫用對的 skill，沒有實測。
