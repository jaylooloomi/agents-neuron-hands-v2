---
name: hands-load
description: hands 載入（主 Agent）：依任務名稱或描述查找 hands 已保存的經驗、習慣、規範與流程，先看摘要、再選擇展開全文，說明做法、適用條件與來源；沒有相關成果就直接說。使用者說「找出適用於〔任務〕的經驗、習慣與流程」「載入 hands 裡相關的做法」「之前怎麼做的，查 hands」時使用；使用者說「打開 hands 畫面」「用網頁看 hands 的成果」時，開啟唯讀網頁畫面。Use when the user asks to look up saved hands experiences, habits or procedures for a task, or to open the hands web viewer.
---

# hands 載入：找出適用於目前任務的成果

依任務名稱（不足時補一句任務描述）查找已保存成果，採漸進式載入：先少量摘要，由你判斷哪些適用，再展開全文。不要一開始就載入所有成果，也不要硬載入不相關內容。只讀取，不修改任何成果。

## 呼叫 hands（Bash 工具）

hands 指令會在需要時自動啟動本機服務。請求內容用 heredoc 以 UTF-8 從標準輸入送出（不要把中文放在命令列參數）：

```bash
{{HANDS_CLI}} call POST v1/find --stdin <<'HANDS_JSON'
{"query": "任務名稱或關鍵詞", "limit": 10}
HANDS_JSON
```

| 用途 | 指令與內容 |
|---|---|
| 概覽（類型／領域分布，選用） | `{{HANDS_CLI}} call GET v1/overview` |
| 查找摘要 | `call POST v1/find`：`{"query", "kind", "domain", "limit", "offset"}`，皆選填；沒有 query 時依更新時間瀏覽 |
| 展開全文（任務用途，會計次） | `call POST v1/get`：`{"ids": [...], "purpose": "task", "request_id": "<見下>"}` |

查詢詞含反斜線 `\`（例如 Windows 路徑或錯誤訊息原文）時，不要用 heredoc：宿主的 Bash 工具可能把 `\\` 合併成 `\`。改用 Write 工具把 JSON 寫成 UTF-8 檔案到 `{{HANDS_TMP}}/`，再用 `--file <檔案>`。環境沒有 Bash、只有 PowerShell 時也用這個做法。

## 步驟

1. 確認任務線索：任務名稱是初始查詢線索，不是完整需求，也不決定適用範圍。名稱太模糊時，用一句任務描述補充（可請使用者說明），不要硬找。
2. 查找：先用任務名稱查；再依需要換詞（同義詞、工具或指令名、錯誤訊息原文、英文）、加 kind／domain 篩選或先看概覽。關鍵字不是唯一入口，標題、摘要、正文與建議 prompt 都會被搜尋。沒有命中（`no_match: true`）是正常結果。
3. 挑選：讀摘要與 `applies_when`，只挑真正適用於目前任務的成果；條件不符或只是部分相關的，說明原因後不展開。
4. 展開全文：把選中的 id 一次送給 get，`purpose: "task"`，`request_id` 例如 `load-<session_id 前 8 碼>-<時間>`。同一次載入若因逾時重送，沿用同一 request_id（不會重複計次）；之後真的要再載入，才用新的 request_id。
   - 本 session 已用 `purpose: "task"` 載入過的成果，直接引用對話中的內容，不要重複呼叫。
   - 正文雖然已在對話中（例如剛沉澱完，或只做過 maintenance 讀取），但這是第一次拿來做任務時，仍用 `purpose: "task"` 呼叫一次 get，讓使用次數正確。
5. 回報（繁體中文）：
   - 每筆成果：標題、id、版次；建議 prompt（有的話，原文放在程式碼區塊，方便複製）；適用的做法重點（保留關鍵指令與參數）；適用條件與限制；依據（`basis`）與驗證狀態（未驗證要說明）；來源（agent_tool、session_id、session_title）。
   - 成果之間有矛盾或已停用的項目要指出（停用的不會出現在任務載入結果的 items，會列在 `unavailable`）。
   - 沒有相關成果時直接說「hands 裡沒有適用的成果」，並簡述查過哪些詞。
6. 是否採用由使用者或目前任務決定；你提供成果，不自動改寫或擴大它們的適用範圍。成果有建議 prompt、而且確認適用於目前任務時，可以照這段 prompt 做：把〔參數〕換成實際值，不跳過它要求的確認步驟，也不超出成果的適用條件。

## 用網頁瀏覽成果

使用者想自己瀏覽 hands 存了哪些成果（例如說「打開 hands 畫面」「用網頁看 hands 的成果」）時，不用逐筆查詢，直接開啟唯讀網頁畫面：

```bash
{{HANDS_CLI}} ui
```

- 指令會在需要時啟動服務、印出網址（例如 `http://127.0.0.1:48731/`），並用預設瀏覽器打開；打不開時，請使用者手動開啟網址。
- 回報網址，並說明：畫面只能看、不能改，但可以複製建議 prompt；只能在這台電腦的瀏覽器開；要修正、停用或標記驗證，請用 hands-adjust。
- 在畫面上看全文屬於維護讀取，不計任務使用次數。

## 錯誤處理

- `retryable: true` 或 `service_unavailable`：同一請求原樣重試最多 3 次，仍失敗就如實回報，不宣稱已查到結果。
- `invalid_input`：依 `details` 修正後重送。
