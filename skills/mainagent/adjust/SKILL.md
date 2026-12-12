---
name: hands-adjust
description: hands 調整（主 Agent）：依使用者要求查 hands 成果的來源與歷史、修正內容、停用或重新啟用、還原到某一版、標記驗證狀態；每次修改都保留版本與原因。使用者說「這條經驗的來源是哪段對話」「修正 hands 裡的某個流程」「停用這條成果」「還原到上一版」「這個做法我驗證過了」時使用。Use when the user asks to inspect sources/history of a hands memory, correct it, disable/enable it, restore a revision, or mark verification.
---

# hands 調整：查來源、修正、停用、還原

一次處理一筆成果（整批還原尚未提供）。所有修改都透過 hands API，保留完整版本與修改原因；不刪除任何資料、不直接改資料庫。欄位寫法見 `{{SKILLS_DIR}}/hands-distill/content-guide.md`。

## 呼叫 hands（Bash 工具）

查詢用 heredoc 送 UTF-8 JSON：

```bash
{{HANDS_CLI}} call POST v1/find --stdin <<'HANDS_JSON'
{"query": "成果標題或關鍵詞", "include_disabled": true}
HANDS_JSON
```

修正、停用、還原等寫入請求，以及任何含反斜線 `\` 的請求，先用 Write 工具寫成 UTF-8 檔案到 `{{HANDS_TMP}}/`，再用 `--file` 送出，例如 `{{HANDS_CLI}} call PATCH v1/memories/<id> --file "{{HANDS_TMP}}/<request_id>.json"`。原因：宿主的 Bash 工具可能把 `\\` 合併成 `\`。

| 用途 | 指令與內容 |
|---|---|
| 找成果（含已停用） | `call POST v1/find`：`{"query": "...", "include_disabled": true}` |
| 讀目前內容與來源（不計次） | `call POST v1/get`：`{"ids": ["<id>"], "purpose": "maintenance"}` |
| 版本歷史 | `{{HANDS_CLI}} call GET v1/memories/<id>/revisions` |
| 某一版完整內容 | `{{HANDS_CLI}} call GET v1/memories/<id>/revisions/<版次>`（欄位放在回應的 `content` 物件裡，跟 get 的 `items` 結構不同） |
| 修正／停用／啟用／標記驗證 | `call PATCH v1/memories/<id>`：`{"request_id", "expected_revision", "changes": {...}, "change_reason", "sources": [...]}` |
| 單筆還原 | `call POST v1/memories/<id>/restore`：`{"request_id", "expected_revision", "revision": <要還原的版次>, "change_reason"}` |
| 讀來源對話原文 | `{{HANDS_CLI}} sessions render <session_id> --offset 0` |
| 目前 session（作為修改依據） | `{{HANDS_CLI}} sessions current --cwd "$(pwd)"` |

## 步驟

1. 找到目標：使用者給 id 就直接讀；否則用 find（`include_disabled: true`）找。有多筆可能時列出 id、標題、狀態請使用者指定，不要猜。
2. 讀目前內容（get maintenance）；需要時讀版本歷史。
3. 依要求操作：
   - **查來源**：列出目前版本的來源（agent_tool、session_id、session_title、locator）與各版本的修改原因；使用者要看原文時用 `sessions render` 讀取並引用相關段落。
   - **修正**：只改需要改的欄位；正文修改時同步檢查 summary、keywords、applies_when 是否也要改。`change_reason` 寫使用者給的新依據與改了什麼。`sources` 附上目前 session（locator 寫使用者提出修正的位置），讓這次修改可追溯。建議 prompt 也用 `changes.suggested_prompt` 修正；正文的步驟或指令改了，順便檢查 prompt 要不要一起改。建議 prompt 不能清空（給 `null` 會被拒絕）；舊的流程或經驗還沒有 prompt 時，可以照 content-guide.md 補上。
   - **停用／重新啟用**：`changes: {"status": "disabled"}` 或 `"active"`，`change_reason` 寫原因（例如「已被新流程取代：<新成果 id>」）。停用的成果不會出現在任務查找與載入，但資料與歷史都保留。
   - **單筆還原**：先列出版本歷史讓使用者確認要還原的版次（不確定就問）。還原會以該版內容建立新版本，啟用／停用狀態維持目前值；需要時另外送一次啟用。加入建議 prompt 欄位以前的版本沒有 prompt，還原後 prompt 會是空的，要先告訴使用者。
   - **標記驗證**：只有使用者明確表示已在實際使用中驗證，才把 `verification_status` 改為 `verified`；使用者回報失敗或反例時改為 `disputed`，並把結果補進正文的「實際結果」。
4. `request_id` 依 content-guide.md 規則；`expected_revision` 用剛讀到的目前版次。
5. 讀回核對後回報：id、標題、舊版次 → 新版次、改了哪些欄位、原因；同步狀態用 `{{HANDS_CLI}} call GET v1/sync --param wait=20` 查，分開說本機保存與遠端同步。

## 錯誤處理

- `version_conflict`：成果已被其他操作改過。重新讀取、向使用者說明差異後再決定，不可直接覆蓋。
- `result: no_change`：內容已經是要求的樣子，照實回報。
- `duplicate_content`：修改後會與另一筆成果相同，建議改用內容整理（整併）。
- `retryable: true` 或 `service_unavailable`：同一 request_id 原樣重試最多 3 次，仍失敗就如實回報。
