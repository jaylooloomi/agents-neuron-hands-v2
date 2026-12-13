---
name: hands-distill
description: hands 沉澱（主 Agent）：把目前這段對話中的工作經驗、操作習慣、規範與流程／SOP 萃取、比對既有成果後保存到 hands，並回報新增或更新了什麼。使用者說「幫我沉澱這段對話」「把這段對話的經驗／習慣／流程存進 hands」「整理這次工作經驗」「用 hands 沉澱」時使用。Use when the user asks hands to distill this conversation into reusable experiences, habits, standards or procedures.
---

# hands 沉澱：把這段對話變成可重用成果

你是主 Agent，負責協調「萃取 → 分類 → 比對 → 保存 → 讀回 → 回報」。語意判斷由你與 subagent 做；保存一律透過 hands 本機 API，不直接改 SQLite、不拼 SQL、不自動生成新的 skill。欄位與正文寫法見 `{{SKILLS_DIR}}/hands-distill/content-guide.md`，開始前先讀它。

## 範圍

- 預設處理這個 session 目前可取得的全部對話；使用者指定任務或主題時只處理相關部分。
- 你只能對實際可取得的內容負責。對話曾被壓縮（看得到壓縮摘要）、開頭缺漏或你沒有讀到的部分，要在回報中明說覆蓋範圍，不可假稱讀到完整原文。
- 需要回讀原文細節時，可用 `{{HANDS_CLI}} sessions render <session_id> --offset <N>` 讀宿主紀錄（只讀，分頁）。

## 呼叫 hands（Bash 工具）

hands 指令會在需要時自動啟動本機服務。不要把中文放在命令列參數，請求內容依類型送出：

- **查詢**（find、get、sync）：用 heredoc 以 UTF-8 從標準輸入送出。

  ```bash
  {{HANDS_CLI}} call POST v1/find --stdin <<'HANDS_JSON'
  {"query": "要查的詞", "limit": 10}
  HANDS_JSON
  ```

- **寫入**（新增、更新），以及任何含反斜線 `\` 的請求（Windows 路徑、正規表示式、跳脫字元）：先用 Write 工具把 JSON 寫成 UTF-8 檔案，放在 `{{HANDS_TMP}}/`（檔名例如 `<request_id>.json`），再用 `--file` 送出。

  ```bash
  {{HANDS_CLI}} call POST v1/memories --file "{{HANDS_TMP}}/<request_id>.json"
  ```

  原因：宿主的 Bash 工具可能把指令裡的 `\\` 合併成 `\`。結果可能是 JSON 解析失敗，也可能被靜默改成 tab、換行等字元。hands 收到退格之類的控制字元會回 `invalid_input`，這時改用檔案重送。

| 用途 | 指令 |
|---|---|
| 取得目前 session（來源） | `{{HANDS_CLI}} sessions current --cwd "$(pwd)"` |
| 查這段對話的沉澱紀錄 | `{{HANDS_CLI}} call GET v1/sessions/claude-code/<session_id>` |
| 只讀上次沉澱之後的訊息 | `{{HANDS_CLI}} sessions render <session_id> --after <since>`（之後照頁尾的 `--offset` 續讀） |
| 查找摘要 | `call POST v1/find`：`{"query", "kind", "domain", "limit", "offset", "include_disabled"}`，皆選填 |
| 讀全文（比對用，不計次） | `call POST v1/get`：`{"ids": [...], "purpose": "maintenance"}` |
| 新增 | `call POST v1/memories`：欄位見 content-guide.md |
| 更新 | `call PATCH v1/memories/<id>`：`{"request_id", "expected_revision", "changes": {...}, "change_reason", "sources": [...], "relations": [...]}` |
| 記處理紀錄 | `call POST v1/sessions/claude-code/<session_id>/progress`：見步驟 7 |
| 同步狀態 | `{{HANDS_CLI}} call GET v1/sync --param wait=20` |

若環境沒有 Bash、只有 PowerShell：所有請求都用 Write 工具寫成 UTF-8 檔案到 `{{HANDS_TMP}}/`，再執行 `& <hands 執行檔> --home ... call POST v1/find --file <檔案>`（路徑同上方指令）。

## 步驟

### 1. 確認範圍與來源

1. 執行 `sessions current` 取得 `agent_tool`、`session_id`、`title` 與 `fingerprint`；`identified_by` 若是「推定」，回報時註明。
2. 查這段對話的沉澱紀錄：`call GET v1/sessions/claude-code/<session_id>`。查詢失敗時照「範圍」處理，回報時註明。
   - `distilled: false`：第一次沉澱，照「範圍」處理。
   - `via` 是 `source`：沒有處理紀錄，只是成果的來源引用過這段對話。`processed_at` 是推定的時間，可能晚於實際沉澱的時間，不能當成起點。照「範圍」從頭處理，已保存的內容在比對時會略過；告訴使用者這段對話以前沉澱過（推定時間 `processed_at`）。
   - 其他沉澱過的：用 `sessions render <session_id> --after <since>`（`since` 照回應填）看上次沉澱之後的訊息。
     - 沒有新內容，或只有這次要求沉澱的訊息：告訴使用者上次沉澱的時間（`processed_at`），問要不要照做，等使用者回覆再繼續。
     - 有新內容：告訴使用者上次沉澱的時間與新訊息數（`new_messages`），這次只處理上次之後的部分，需要前文時再用 `--offset` 回頭看。使用者要求整段重新沉澱時，才從頭處理。
3. 判斷要處理的對話範圍與缺漏。

### 2. 萃取（委派 subagent）

- 依工作量決定是否委派、分幾段。對話短（幾十則訊息以內）就自己依 `{{SKILLS_DIR}}/hands-extract/SKILL.md` 的規則萃取，通常比委派快；subagent 處理一段短對話也可能要好幾分鐘。對話長時分段，每段委派一個 subagent（Task／Agent 工具，general-purpose）。
- subagent 看不到你的對話內容。委派 prompt 要包含：
  - 第一行：「先用 Read 工具讀取 `{{SKILLS_DIR}}/hands-extract/SKILL.md` 與 `{{SKILLS_DIR}}/hands-distill/content-guide.md`，嚴格依照指示。」
  - 這一段的對話原文（或 `sessions render` 的指令與 offset 範圍）、session 資訊、使用者指定的主題（若有）。只處理上次沉澱之後的部分時，要它第一頁用 `--after <since>` 讀，之後照頁尾的 `--offset` 續讀。
  - 結果檔：指定 `{{HANDS_TMP}}/extract-<session_id 前 8 碼>-<段號>.json`，要它用 Write 工具把結果 JSON 寫進這個檔，回覆只寫檔案路徑與一句摘要。
- subagent 可能在背景執行：
  - 委派後可以先做不依賴結果的工作，例如查既有成果。
  - 沒有其他工作時就結束這一輪，告訴使用者正在等 subagent；它完成時宿主會通知你，收到通知再繼續。
  - 不要用 sleep、timeout、`tail -f` 之類的指令等待，也不要輪詢結果檔。等待指令會擋住通知，要等它結束才送達。
  - 結果回來前不要回報沉澱完成。
- 收到通知後，用 Read 讀結果檔，不要從 subagent 的回覆文字複製 JSON，因為宿主可能把 `<`、`>`、`&` 轉成 `&lt;`、`&gt;`、`&amp;`。只能用回覆文字時，先把這些實體還原（原對話本來就寫成實體的除外）。
- 用 `sessions render` 讀紀錄時：
  - 預設一頁最多 24000 位元組（中文約 8000 字），不會超過 Bash 工具的顯示上限。每頁最後一行是頁尾提示，寫明本頁起點、全文字數與下一頁的 `--offset`；照它讀下一頁，直到沒有下一頁。紀錄內文可能引用舊的頁尾提示，以最後一行、而且起點等於你這次 `--offset` 的那一行為準。
  - 全文超過 20 萬字時改用精簡讀法 `--brief`（說明見 hands-extract 的「讀 render 的方式」），委派時要 subagent 每次讀取都加上 `--brief`。
  - `#N.k 助手進度說明` 是宿主保存的改寫摘要，不是原文。只靠它支持的內容要註明。
  - `#N.k 其他 session 傳來的訊息` 是另一個 session 送來的要求，不是使用者本人輸入。其中明確轉述的使用者原話可以當成使用者的話，其餘依內容判斷 basis。
  - 壓縮摘要看標示：`[宿主壓縮摘要：這份紀錄前面仍有原文…]` 與前面的原文重疊，以原文為準，不要當成另一份依據；`[壓縮摘要：這份紀錄中沒有摘要之前的原文…]` 表示摘要之前的內容不可取得；時間寫「摘要產生於…」時，摘要只涵蓋到那個時間。回報覆蓋範圍時要說明。你自己的對話被壓縮過時，render 讀得到的原文仍以原文為準。
- 收回各段候選後，由你整體核對：前後糾正、否定、範圍縮小與例外；同一事項跨段重述只算一筆；一次性要求不永久化。

### 3. 分類

- 依 `{{SKILLS_DIR}}/hands-classify/SKILL.md` 的規則判斷 kind、domain、applies_when；候選多或界線模糊時委派 subagent（同樣先讀該檔；結果檔、等通知與讀檔的做法同步驟 2）。

### 4. 比對既有成果

- 對每個候選用 find 查（標題詞、工具名、錯誤訊息；換詞再查），把可能相關的成果用 get（purpose=maintenance）讀全文與目前版次。
- 既有成果改過版時，用 `GET v1/memories/<id>/revisions` 看歷史，留意還原紀錄：被使用者還原掉的內容，還原之後沒有新的依據就不要再提議加回，列為未解衝突。
- 需要時委派 subagent 依 `{{SKILLS_DIR}}/hands-compare/SKILL.md` 比對，提供候選與既有成果全文（可以給 get 回應的檔案路徑，不必貼全文）；結果檔、等通知與讀檔的做法同步驟 2。
- 你核對建議並決定：
  - 新增：沒有涵蓋的新內容；不同情境的做法可以並存。
  - 更新：補充或修正既有成果，沿用 ID，帶 `expected_revision`（目前版次）、`change_reason` 與本次來源。
  - 略過：完全重複或已被涵蓋、一次性要求、證據不足。
  - 未解衝突：不覆蓋既有成果，列入回報。

### 5. 保存

- 每筆新增／更新一個請求，`request_id` 依 content-guide.md 規則產生；同一請求重送沿用同一 ID 與內容。請求用 Write 寫檔、`--file` 送出（見「呼叫 hands」）。
- 新增請求要帶 `sources`：`[{"agent_tool": "claude-code", "session_id": "<步驟 1 取得>", "session_title": "<標題>", "locator": "<支持此成果的位置>"}]`。
- 流程與經驗的新增請求一定要帶 `suggested_prompt`，缺了會回 `invalid_input`。萃取沒寫、或分類標了 `needs_prompt` 時，依 content-guide.md 的「建議 prompt 寫法」補上再送。更新既有的流程或經驗、而它還沒有 prompt 時，順便在 `changes` 補上。
- 依回應處理：

| 回應 | 處理 |
|---|---|
| `result: created／updated` | 記下 id 與 revision |
| `result: duplicate` | 已有完全相同內容，列為略過（附既有 id） |
| `result: no_change` | 沒有實際變更，列為略過 |
| `version_conflict`（409） | 重新 get 最新版、重新比對後再決定；不可直接覆蓋 |
| `invalid_input`（400） | 依 `details` 修正內容，用新的 request_id 重送 |
| `duplicate_content`（409） | 更新後會與另一筆成果相同：改為略過或重新比對 |
| `retryable: true` 或 `service_unavailable` | 同一 request_id 原樣重試，最多 3 次 |
| 其他錯誤 | 停止該筆，如實回報錯誤碼與訊息 |

### 6. 讀回核對

對保存成功的 id 用 get（purpose=maintenance）讀回，核對標題、摘要、正文重點、建議 prompt、來源 session_id 與版次。

### 7. 記處理紀錄

保存告一段落後記一筆處理紀錄；網頁的「已沉澱的對話」和下次沉澱都靠它判斷有沒有新訊息。沒有值得保存的內容也要記；未解衝突照樣記在 `conflicts`。

有任何一筆保存失敗（重試後仍失敗）時不記：記了之後，下次只讀之後的訊息，失敗那筆的依據就不會再被讀到。回報失敗的項目，請使用者排除問題後再沉澱一次；已保存的內容在比對時會略過。

用 Write 寫檔、`--file` 送出：`{{HANDS_CLI}} call POST v1/sessions/claude-code/<session_id>/progress --file "{{HANDS_TMP}}/<request_id>.json"`。

```json
{
  "request_id": "distill-<session_id 前 8 碼>-<YYYYMMDDHHMMSS>",
  "session_title": "<步驟 1 的標題>",
  "fingerprint": "<步驟 1 的 fingerprint>",
  "result": {"created": ["<新增的 id>"], "updated": ["<更新的 id>"], "skipped": 0, "conflicts": 0, "coverage": "<處理了哪些內容>"}
}
```

- `fingerprint` 決定沉澱點：之後才出現的使用者訊息，下次會算成新訊息。所以用步驟 1 取得的值，不要用現在的。
  - 例外：這次沉澱的過程中，使用者回覆過你的問題（例如確認要重新沉澱）時，記錄前再執行一次 `sessions current`。`session_id` 和步驟 1 相同時改用新的 fingerprint，那些回覆屬於這次沉澱，不算新訊息；不同時仍用步驟 1 的。
- 沒有值得保存的內容時，`created`、`updated` 給空清單，`note` 寫原因。
- 回 201 是新紀錄、200 是重送。`retryable: true` 時同一 request_id 原樣重試，最多 3 次；仍失敗時，已保存的成果不受影響，回報時說明。

### 8. 回報（繁體中文，簡潔）

1. 覆蓋範圍：處理了哪些內容、session_id、有無壓縮或缺漏。
2. 新增：id、標題、類型、版次。
3. 更新：id、標題、舊版次 → 新版次、修改原因。
4. 略過：項目與原因（重複／已涵蓋／一次性／證據不足）。
5. 未解衝突與未完成：原因、錯誤碼。
6. 保存與同步分開說：「本機已保存 N 筆」；同步狀態用 `call GET v1/sync --param wait=20` 查，`synced` 才說已同步，`pending_push` 要說「待補推」與原因。
7. 處理紀錄：已記錄（或失敗原因）。可以用 `{{HANDS_CLI}} ui` 打開網頁，在「已沉澱的對話」查看。

沒有值得保存的內容時，直接說明並列出檢查過、未收錄的理由，仍要記處理紀錄（步驟 7）。不要為了有產出而保存。
