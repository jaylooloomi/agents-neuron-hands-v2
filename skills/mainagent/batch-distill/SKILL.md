---
name: hands-batch-distill
description: hands 批次沉澱（主 Agent）：依日期、專案或指定的多個 Claude Code session，逐一萃取、比對並保存經驗、習慣、規範與流程；按 session 記錄進度，中斷後可接續；處理過、之後沒有新訊息的對話自動略過，有新訊息時只處理新的部分。使用者說「批次沉澱昨天的對話」「把這個專案最近的 session 都沉澱」「繼續上次的批次沉澱」時使用，也可由預先定義的排程觸發。Use when the user asks hands to batch-distill multiple past sessions or resume a batch.
---

# hands 批次沉澱：多個 session 逐一沉澱，可中斷接續

批次沉澱是單次沉澱的批次入口：每個 session 都照 `{{SKILLS_DIR}}/hands-distill/SKILL.md` 的萃取、分類、比對、保存規則處理（開始前先讀它與 content-guide.md），這裡只多了選取範圍與進度管理。只處理使用者授權且實際讀得到的紀錄。

## 指令（Bash 工具）

| 用途 | 指令 |
|---|---|
| 列出 sessions | `{{HANDS_CLI}} sessions list --since <YYYY-MM-DD> --until <YYYY-MM-DD> --cwd "<專案目錄>"`（日期依使用者指定，「今天」用 `date +%F` 取得；`--all-projects` 列出所有專案；`--limit N`） |
| 讀某個 session（分頁） | `{{HANDS_CLI}} sessions render <session_id> --offset 0`（預設一頁最多 24000 位元組；依每頁最後一行的頁尾提示續讀，紀錄內文可能引用舊的提示；很大的 session 加 `--brief`；只讀某個時間之後的訊息用 `--after <時間>` 取代 `--offset 0`） |
| 建立批次工作 | `call POST v1/batches`：`{"request_id", "title", "scope": {...}, "items": [{"agent_tool": "claude-code", "session_id", "session_title", "fingerprint"}], "skip_processed"}`（`session_title`、`fingerprint` 可省略，fingerprint 由服務補上；`skip_processed` 預設 true） |
| 查看批次（接續用） | `{{HANDS_CLI}} call GET v1/batches`、`{{HANDS_CLI}} call GET v1/batches/<批次 id>` |
| 更新單一 session 進度 | `call PATCH v1/batches/<批次 id>/items`：`{"agent_tool", "session_id", "status": "running|done|failed|skipped", "result": {...}, "error": "..."}` |

請求內容的送法同 hands-distill 的「呼叫 hands」：
- 查詢與進度更新可以用 heredoc：`{{HANDS_CLI}} call PATCH v1/batches/<批次 id>/items --stdin <<'HANDS_JSON'` … `HANDS_JSON`。
- 成果的新增與更新，以及任何含反斜線 `\` 的請求，先用 Write 工具寫成 UTF-8 檔案到 `{{HANDS_TMP}}/`，再用 `--file` 送出（宿主的 Bash 工具可能把 `\\` 合併成 `\`）。

## 步驟

1. **確認範圍**：日期、專案或指定 session。預設排除目前這個仍在進行的對話（它可以另外用 hands-distill 沉澱）。
2. **列出並確認**：用 `sessions list` 取得清單（含 session_id、標題、第一句提示、修改時間、fingerprint）。超過 10 個或範圍不明時，先把數量與清單摘要給使用者確認；使用者有指定預算（數量或時間）就照預算分批。
3. **建立批次工作**：把清單送到 `POST v1/batches`（`fingerprint` 照 list 的值帶入）。
   - 處理過、之後沒有新訊息的 session 會自動標為 skipped；Claude Code 自己寫進紀錄的內容（例如工具輸出、摘要）不算新訊息。
   - 處理過、但之後有新訊息的 session 會留著，項目附 `previous`（上次沉澱的時間 `processed_at`、沉澱點 `since` 與方式 `via`）。
   - 只在成果來源裡、沒有處理紀錄的 session（網頁標「依成果來源推定」）不附 `previous`，從頭讀；已保存的內容在比對時會略過。
   - 使用者只給 session ID 時（例如從網頁「已沉澱的對話」複製的 prompt），不必先 `sessions list`：items 只帶 `agent_tool` 與 `session_id`，fingerprint 由服務補上。
   - 使用者要求全部重新沉澱時，帶 `"skip_processed": false`，每個 session 都從頭讀。
4. **逐一處理**（依批次的 `next` 欄位）：
   1. PATCH 該 session 為 `running`。
   2. 委派 subagent 萃取：prompt 第一行「先用 Read 工具讀取 `{{SKILLS_DIR}}/hands-extract/SKILL.md` 與 `{{SKILLS_DIR}}/hands-distill/content-guide.md`，嚴格依照指示」，並告訴它用 `{{HANDS_CLI}} sessions render <session_id> --offset <N>` 逐頁讀完該 session（一頁最多 24000 位元組，依每頁最後一行頁尾的 `--offset` 提示繼續），來源為 `{"agent_tool": "claude-code", "session_id": "<該 session>", "session_title": "<標題>"}`。紀錄中有壓縮摘要時，覆蓋範圍要註明。
      - 項目有 `previous` 時，只處理上次沉澱之後的部分：要 subagent 第一頁用 `{{HANDS_CLI}} sessions render <session_id> --after <previous.since>` 讀，之後照頁尾的 `--offset` 續讀；需要前文時再用 `--offset` 回頭看。覆蓋範圍寫明「上次沉澱（<previous.processed_at>）之後」。建立工作時帶了 `"skip_processed": false` 的，從頭讀。
      - 指定結果檔 `{{HANDS_TMP}}/extract-<session_id 前 8 碼>.json`，要它用 Write 工具寫入，回覆只寫路徑與一句摘要。
      - 委派前先用 `{{HANDS_CLI}} sessions render <session_id> --max-chars 200` 看頁尾的全文字數。這只印 200 字；很大的紀錄第一次轉換要十幾秒，之後的讀取會用快取。全文超過 20 萬字時：
        1. 再加上 `--brief` 看精簡後的全文字數，並要 subagent 每次讀取都加上 `--brief`。
        2. 精簡後仍超過 20 萬字時，依 offset 範圍分給多個 subagent，每段約 20 萬字。每個 subagent 從範圍起點讀到跨過終點的那一頁為止，結果檔加上段號。
        3. 每段的覆蓋範圍都要註明。
      - subagent 可能在背景執行：等待方式見 hands-distill 步驟 2，不要用 sleep 或 timeout 等待。收到完成通知後用 Read 讀結果檔，不要從回覆文字複製 JSON。
   3. 依 hands-distill 的步驟 3–6 分類、比對（查既有成果，包括本批前面剛保存的）、保存、讀回；來源一律是該 session。
   4. 成功：每一筆都保存了，或依比對略過、列為未解衝突時，PATCH `done`，`result` 帶 `{"created": [...], "updated": [...], "skipped": <數>, "conflicts": <數>, "coverage": "..."}`。沒有值得保存的內容也算 done（`result` 註明）。
   5. 失敗：萃取失敗，或有任何一筆保存失敗（重試後仍失敗）時，PATCH `failed`，`error` 寫明失敗的項目與已保存的 id。不要標 `done`：`done` 會記下沉澱點，之後只讀新的訊息，失敗那筆的依據就不會再被讀到。繼續下一個 session，不要因單一失敗中止整批；接續時會重新處理失敗的項目，已保存的內容在比對時略過。
5. **接續**：使用者說繼續時，用 `GET v1/batches` 找到 state 為 open 的批次。清單沒有 `next`，要再讀 `GET v1/batches/<批次 id>` 取得 `next`，從那裡接著處理。running 代表上次中斷，重新處理即可；保存有重送識別與精確去重保護。
6. **回報**：每個 session 的結果（新增／更新／略過／失敗原因）、總計、仍未完成的項目與接續方式；同步狀態用 `{{HANDS_CLI}} call GET v1/sync --param wait=20` 查，本機保存與遠端同步分開說。

## 無人值守（排程觸發）時

只處理排程預先定義的範圍與預算；不詢問使用者，遇到需要判斷的衝突只列入回報、不覆蓋既有成果。
