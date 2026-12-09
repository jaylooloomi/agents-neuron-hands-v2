# 開發進度（hands v2）

供 context 壓縮或換 Agent 後接續。規格以 `docs/` 的 planning 為準（交接版本：docs/ 頂層 MD 與 images/，commit 5c068b0），工程決策見 [docs/dev/engineering-decisions.md](docs/dev/engineering-decisions.md)。這份紀錄不是沉澱成果。

- 分支：`feature/hands-v2`（本機 commits；主分支合併、推送工具程式碼需使用者另行授權）
- 測試：`.venv/Scripts/python.exe -m pytest -q`
- 最後更新：2026-12-10

## 交付對照（S01–S09）

狀態：✅ 已實作且有證據｜🟡 已實作、待真實宿主驗收｜⏳ 進行中｜⛔ 受阻｜⏸ 待使用者決定｜— 不在目前範圍

| ID | 已確認要求（摘要） | 階段 | 模組 | 驗收方式 | 證據 | 狀態 |
|---|---|---|---|---|---|---|
| S01 | 一句話安裝；兩專案分開；已有資料保留、無則 clone、未初始化才建庫；CLI 按需啟動、已運行沿用；四項驗收；重跑保留 | 第一階段 | scripts/bootstrap.py、cli/install.py、cli/service.py、INSTALL.md | 乾淨隔離環境安裝＋重跑＋快照還原＋異常停止；真實 bootstrap | test_install.py 5 項、test_cli.py；隔離環境真實 bootstrap 9.4 秒完成（見 evidence） | ✅（正式環境安裝待使用者同意） |
| S02 | 安裝回報與 README 提供兩段範例 prompt，只列已支援操作 | 第一階段 | install.py `EXAMPLE_PROMPTS`、README.md | 安裝回報輸出 | test_fresh_install_*（examples 斷言） | ✅ |
| S03 | 舊 session 觸發沉澱；主 Agent 委派 subagent；Python 查詢與保存；缺漏回報；不生成 skill | 第一階段 | skills/mainagent/distill、subagent/extract、classify、compare；core；cli sessions | 真實宿主以已知內容測試對話驗收 | skill 已寫；宿主驗收受阻（CLI 未登入） | 🟡 |
| S04 | 工作完成／對話結束／壓縮前自動觸發 | 後續 | — | — | 起步維持手動、不接 hooks | — |
| S05 | 依任務名稱漸進式載入：摘要 → 選擇 → 全文；手動 load skill | 第一階段（手動） | skills/mainagent/load；find／get | 真實宿主查詢已保存成果與查無結果 | skill 已寫；API 驗收 test_search.py、test_core_read.py | 🟡 |
| S06 | 異常如實回報、有限重試；人工查來源、修正、停用、單筆還原，保留版本 | 後續（已確認方向） | core revisions／restore、adjust skill | API 測試＋宿主 | 進行中 | ⏳ |
| S07 | 夜間排程啟動宿主 Agent 執行批次沉澱或整理 | 後續 | 只提供範本 | 需決定排程工具、時間、範圍、預算 | 不建立任何排程 | ⏸ |
| S08 | 批次沉澱：日期／專案／多 session，逐 session 進度、中斷接續、避免重複 | 後續 | cli sessions list／render、batch 追蹤 API、batch-distill skill | API 測試＋宿主 | sessions list／render 已完成；批次追蹤進行中 | ⏳ |
| S09 | 整理已保存成果：去重、補充、合併、修正、過時標記，保留來源版本 | 後續 | merge API、organize skill | API 測試＋宿主 | 進行中 | ⏳ |

## 委託完成條件（開發執行約定 §6）

| # | 條件 | 證據 | 狀態 |
|---|---|---|---|
| 1 | 乾淨環境安裝、按需啟動、重跑保留、範例；README 可重現 | test_install.py、隔離環境真實 bootstrap；README 待補 | ⏳ |
| 2 | 真實 Claude Code 宿主驗證 skill 路徑與手動沉澱 | 原生 CLI 登入過期，無法執行 `claude -p`；已確認桌面宿主提供 CLAUDE_CODE_SESSION_ID、背景服務在 Bash 工具結束後存活 | ⛔ |
| 3 | 搜尋摘要、讀全文、來源與版次；避免重複；修訂保留舊版與原因；不同情境不覆蓋；同一交易 | test_core_write.py、test_core_read.py | ✅ |
| 4 | 繁中與英文錯誤訊息搜尋；關鍵字非唯一入口；更新後無過時快取；計次正確不灌高 | test_search.py、test_cache.py、test_core_read.py | ✅ |
| 5 | 版本衝突、無效輸入、失敗交易、並行寫入、重試邊界；重送持久化與重啟 | test_core_write.py、test_concurrency.py（多執行緒＋多程序） | ✅ |
| 6 | 隔離 Git 遠端驗證快照、manifest、還原、補推；push 失敗不撤銷保存 | test_sync.py 11 項、test_install.py | ✅ |
| 7 | 後續已確認能力按階段補齊真實驗收 | S06／S08／S09 進行中；S07 待決定 | ⏳ |
| 8 | 可安裝的程式與 skills、測試結果、操作說明、與程式一致的規格、風險清單 | 程式與 skills 已在分支；操作文件與風險清單待補 | ⏳ |

## 待使用者決定或協助

1. **真實宿主驗收需要 CLI 登入**：請在終端機執行 `C:\Users\User\.local\bin\claude.exe auth login`（Agent 不能代為登入）。或改用桌面 Code 分頁開一個隔離測試 session。
2. **正式環境安裝**：隔離驗證後才使用正式設定（會 clone 資料專案到 D:/git、安裝 skills 到 ~/.claude/skills、首次推送空快照到 hands-memory-v2 遠端）。需使用者同意時機。
3. **與既有 ClaudeX skills 的觸發重疊**：使用者環境已有 claudex-memory，其觸發詞含「幫我沉澱」「記下來」，可能搶走 S02 範例 prompt。推薦：保留已確認的範例文字，安裝回報與 README 加註「若同時裝有其他記憶工具，可明確說『用 hands …』或輸入 /hands-distill」。
4. **S07 排程**：排程工具、時間、範圍與預算未定；目前不建立任何排程。

## 目前失敗與風險

- 無測試失敗（95 項通過）。
- Starlette 提示 TestClient 改用 httpx2 的棄用警告，不影響功能。

## 下一步

1. S06／S09／S08 的核心操作、API 與 skills（含測試）。
2. README、docs/dev/api-contract.md、docs/operations.md、風險與宿主限制清單、驗收證據。
3. CLI 登入後：以 `claude -p` 在隔離測試專案做真實宿主驗收（已知內容的測試對話、沉澱、再沉澱去重、修訂、查詢、查無結果）。
