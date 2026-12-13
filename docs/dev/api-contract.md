# hands 本機 HTTP API 契約（API v1，工具 0.3.3）

這份是與程式一致的技術契約：`src/hands/api/app.py`、`src/hands/core/`。產品層級的規劃見 [../HTTP-API規劃.md](../HTTP-API規劃.md)；這裡記錄實作時採用的切分與欄位（工程決策 E24–E36）。

## 共通

- **位址：** `state/service.json` 的 `base_url`。預設 `http://127.0.0.1:48731`，被占用時由系統分配埠。只接受 Host 為 127.0.0.1／localhost／[::1] 的請求，其他回 403 `forbidden_host`。
- **呼叫方式：** skills 查詢時用 `hands call METHOD v1/<路徑> --stdin`，以 heredoc 送 UTF-8 JSON；寫入與含反斜線的請求先用 Write 工具寫成 UTF-8 檔案，再用 `--file <檔案>` 送出（E44）。這個指令會按需啟動服務並輸出回應 JSON。在 Windows Git Bash 下路徑不要加開頭斜線（E33）。
- **網頁畫面：** `GET /`、`/ui/app.css` 與 `/ui/js/<模組>.js` 是唯讀網頁畫面的靜態檔，路徑是固定清單（`hands.api.web.JS_MODULES`），清單以外回 404；不屬於 v1 契約，也不列在 OpenAPI。畫面只呼叫本文件的讀取 API：overview、find、get、revisions，頂部同步狀態用的 `GET v1/sync`（只讀，不觸發同步），設定視窗與左下角用的 `GET v1/about`，以及「已沉澱的對話」用的 `GET v1/sessions` 與 `GET v1/sessions/{agent_tool}/{session_id}`。讀全文用 `purpose: "maintenance"`，不計次（E59、E61、E63、E64）。
- **請求本文：** UTF-8 JSON 物件。多出的未知欄位一律回 `invalid_input`，並列出可用欄位。
- **文字欄位：** 除了 tab 與換行（CR 會正規化成換行），不接受其他 C0 控制字元與 U+007F；回 `invalid_input`，`details` 指出欄位與字碼（E42）。
- **成功回應：** `{"ok": true, ...}`。寫入類回應附 `sync` 摘要：`enabled`、`state`、`scheduled`、`pending_push`、`last_error`、`last_snapshot_data_version`。
- **錯誤回應：** `{"ok": false, "error": {"code", "message", "retryable", "details"?}}`。

| code | HTTP | 意義 | 可重試 |
|---|---|---|---|
| `invalid_input` | 400 | 欄位缺漏、格式或值無效；`details` 逐欄說明 | 否，修正後重送 |
| `not_found` | 404 | 成果、版本或批次不存在 | 否 |
| `version_conflict` | 409 | `expected_revision` 不是目前版本 | 否，重讀後重新判斷 |
| `request_id_conflict` | 409 | 同一 request_id 用在內容不同的請求 | 否，換新 ID |
| `duplicate_content` | 409 | 更新或整併後會與另一筆成果完全相同 | 否 |
| `forbidden_host`／`forbidden` | 403 | Host 不允許／管理權杖錯誤 | 否 |
| `busy` | 503 | SQLite 忙碌 | 是，同一 request_id 原樣重送 |
| `incompatible_database`、`setup_error`、`internal_error` | 500 | 工作庫不相容、安裝問題、未預期錯誤 | 否 |

### 重送識別（request_id）

所有寫入（新增、更新、還原、整併、建立批次）和任務用途的讀取都需要 request_id，格式為 8–200 字的 `[A-Za-z0-9._:-]`。

- 同一 ID 同內容：回放第一次的結果，並加上 `replayed: true`。
- 同一 ID 不同內容：回 `request_id_conflict`。
- 紀錄保存 30 天，服務重啟後仍有效（E07）。

### 成果欄位

用於新增、整併，以及更新時的 `changes`。

| 欄位 | 新增時 | 規則 |
|---|---|---|
| `title` | 必填 | 單行，≤200 字 |
| `summary` | 必填 | ≤1000 字 |
| `keywords` | 必填 | 1–30 個，每個 ≤100 字 |
| `kind` | 必填 | `experience`／`preference`／`standard`／`procedure` |
| `domain` | 選填 | 領域代碼或名稱，`null` 表示未指定；新內容不能用已停用的領域 |
| `content_md` | 必填 | Markdown，≤100000 字 |
| `applies_when` | 必填 | ≤4000 字 |
| `basis` | 必填 | `user_directive`／`observation`／`inference` |
| `verification_status` | 選填 | `unverified`（預設）／`verified`／`disputed` |
| `suggested_prompt` | 流程、經驗必填；偏好、規範選填 | 建議 prompt：遇到相同情況時可以直接交給 AI Agent 的指令。≤2000 字，可多行；有帶值就不能空白，偏好與規範可以給 `null` 表示沒有；更新時可以修改，但不能給 `null` 清空（E60） |
| `status` | 只能在更新時改 | `active`／`disabled` |

- `sources`（新增時必填 1–50 個）：`{agent_tool, session_id, session_title?, agent_name?, locator?}`。`agent_tool` 是小寫代碼，例如 `claude-code`。
- `relations`（選填）：`{type: "derived_from", to: <成果 id>}`。

## 讀取

| 方法與路徑 | 請求 | 回應重點 |
|---|---|---|
| `GET v1/health` | — | `version`、`api_version`、`pid`、`schema_version`、`data_version`、`db_ok`、`cache`、`sync` |
| `GET v1/domains` | — | `items[{id, code, name, status}]` |
| `GET v1/about` | — | `about`：`version`、`api_version`、`schema_version`、`data_version`、`home`（HANDS_HOME）；`storage`：`home_bytes`（HANDS_HOME 底下的檔案，不含 `runtime/`）、`disk_total_bytes`、`disk_free_bytes`，讀不到時是 `null`；`data_repo`：`path`、`branch`、`remote{host, owner, name}`、`commit_name`（提交快照用的 Git 名稱，沒有 Git 身分時是 hands-sync），沒有設定資料專案時是 `null`。遠端只拆成主機、帳號與儲存庫名稱，不回傳網址與帳密；遠端是本機路徑時 `host`、`owner` 是 `null`。每次請求即時計算（E63） |
| `GET／POST v1/overview` | `{include_disabled?}` | `total`、`by_kind`、`by_domain`；含停用時另有 `by_status` |
| `GET／POST v1/find` | `{query?, kind?, domain?, domain_unassigned?, limit?(1–50，預設 10), offset?, include_disabled?}`；`domain_unassigned: true` 只找沒有領域的成果，不能與 `domain` 同時使用（E61） | `items`（摘要欄位：id、title、summary、keywords、kind、domain、applies_when、status、current_revision、updated_at、score）、`total`、`next_offset`、`no_match`、`kind_counts`（四種類型各有幾筆：同樣的關鍵字、領域與停用條件，但不套用 `kind`，E61）、`domain_unassigned` |
| `POST v1/get` | `{ids[1–50], purpose: "task"\|"maintenance", request_id?}` | `items`（全文＋`suggested_prompt`＋目前版本來源＋關聯）、`not_found`、`unavailable`（停用，任務用途不回傳）、`counted`、`already_counted` |
| `GET v1/memories/{id}/revisions` | — | `current_revision`；`items[{revision, title, status, change_reason, created_at, changed_fields, sources}]` |
| `GET v1/memories/{id}/revisions/{rev}` | — | `content`（該版完整內容；加欄位以前的版本，`suggested_prompt` 是 `null`）、`sources`（該版來源）、`is_current`、`change_reason` |

補充規則：

- **find 的排序：** 沒有 `query` 時依更新時間由新到舊排序；有 `query` 時依相關度、使用次數、更新時間排序（E12）。
- **get 的計次：** 只有 `purpose: "task"` 且帶 `request_id` 的讀取會計次，每個 (request_id, 成果) 只計一次（E08）。維護讀取、find、overview、版本歷史都不計次。
- **建議 prompt（E60）：** find 的摘要不含 `suggested_prompt`。要用 prompt 就先用 get 讀全文，任務用途才會計次。

## 寫入

| 方法與路徑 | 請求 | 成功回應 |
|---|---|---|
| `POST v1/memories` | 成果欄位＋`request_id`、`sources`、`relations?`、`change_reason?` | 201 `result: created`；內容與既有成果完全相同時 200 `result: duplicate`（附既有 id，不新增） |
| `PATCH v1/memories/{id}` | `{request_id, expected_revision, changes?, change_reason, sources?, relations?}`，至少一項變更 | `result: updated`（新版次、`changed_fields`、`sources_added`）或 `result: no_change` |
| `POST v1/memories/{id}/restore` | `{request_id, expected_revision, revision, change_reason, sources?}` | `result: restored`（新版次、`restored_from`、`changed_fields`）或 `no_change` |
| `POST v1/merge` | `{request_id, memory: <成果欄位＋sources?、relations?>, replaces[{id, expected_revision}], change_reason}` | 201 `result: merged`（新 id、`disabled[{id, revision}]`、`relations_added`）；新成果第 1 版的修改原因為「整併既有成果：<change_reason>」 |

寫入的共同保證：

- 每次寫入都在單一交易內完成。
- 成功保存後遞增 `data_version`、讓快取失效，並安排快照同步。
- 同步失敗不會撤銷本機保存，同步狀態另外查。

各寫入的語意：

- **更新：** 每一版都保存當時全部有效來源（沿用上一版的來源，再加上這次新增的來源）。只新增來源也會產生新版本。
- **還原（E30）：** 以指定版本的內容欄位建立新版本。啟停狀態維持目前值；來源集合沿用該版的來源；修改原因記為「還原至第 N 版：…」。加欄位以前的版本沒有 `suggested_prompt`，還原後是 `null`。
- **整併（E31）：**
  - 在同一交易內完成三件事：新增整併成果、建立 derived_from 到每筆原成果並沿用原成果的來源、讓原成果升版並停用（原因記為「併入 <新 id>：…」）。
  - 任何一筆原成果版本不符、已停用或不存在時，整筆不寫入。

## 批次沉澱進度（S08）

| 方法與路徑 | 請求 | 回應 |
|---|---|---|
| `POST v1/batches` | `{request_id, title, scope?, items[1–500]{agent_tool, session_id, session_title?, fingerprint?}, skip_processed?(預設 true)}` | 201，批次全貌 |
| `GET v1/batches?limit=` | — | `items[{id, title, state, counts, created_at, updated_at}]` |
| `GET v1/batches/{id}` | — | `state`（open／completed）、`counts`、`next`（下一個待處理項目）、`items[...]`；待處理、處理中或失敗、而且以前處理過的項目附 `previous`（E64） |
| `PATCH v1/batches/{id}/items` | `{agent_tool, session_id, status, result?, error?, fingerprint?}` | `job`（state、counts、next）與 `item` |

- **單項狀態：** `pending`／`running`／`done`／`failed`／`skipped`。設為 `running` 時嘗試次數加一；`failed` 必須附 `error`；`done` 會寫入這段對話的處理紀錄（見下一節）。
- **補 fingerprint（E64）：** 項目沒帶 fingerprint、服務找得到紀錄檔時，由服務補上（`<大小>-<修改時間 ns>`），處理完記下的沉澱點才準。
- **自動略過（`skip_processed`，預設 true；E64 修訂）：** 建立批次時，處理過的 session：
  - 沒有 fingerprint（服務也找不到紀錄檔），或和處理紀錄的相同：標為 `skipped`，`result.reason` 是 `already_processed`。
  - 不同：數沉澱點之後的新訊息。0 則才略過，`result.reason` 是 `no_new_messages`，附 `since`；有新訊息、找不到紀錄檔或無法判斷時排進待處理。
  - 新訊息在進入寫入交易前先數好；交易內確認處理紀錄沒有在這段時間被改過，才依這個結果略過。
  - `skip_processed: false` 時都排進待處理。
- **`previous`（E64）：** `{processed_at, since, via}`，`via` 是 `batch` 或 `distill`；只在成果來源裡、沒有處理紀錄的對話不附。重新處理時用 `hands sessions render <session_id> --after <previous.since>`，只讀上次沉澱之後的訊息。
- **不觸發同步：** 進度屬運作資料，不增加 `data_version`，也不觸發同步（E32）。

## 已沉澱的對話（0.3.3，E64）

| 方法與路徑 | 請求 | 回應 |
|---|---|---|
| `GET v1/sessions?status=&limit=&offset=` | `status`：`new_messages`／`no_new`／`file_missing`／`unknown`，不給或 `all` 是全部；`limit` 1–200（預設 50） | `items[...]`（依最近一次處理時間由新到舊）、`total`（篩選後的數量）、`counts`（`all` 與各狀態的數量）、`next_offset` |
| `GET v1/sessions/{agent_tool}/{session_id}` | — | `session`：清單項目的欄位，加上 `distilled: true`、`project_dir`、`file{modified_at, size_bytes}`（找不到或讀不了是 `null`）、`fingerprint`、`memory_list[{id, title, kind, status, revision}]`。沒有處理紀錄、成果來源也沒有這段對話時，回 200 `{agent_tool, session_id, distilled: false}`，不算錯誤 |
| `POST v1/sessions/{agent_tool}/{session_id}/progress` | `{request_id, session_title?, fingerprint?, result?{created[成果 ID], updated[成果 ID], skipped?, conflicts?, coverage?, note?}}` | 201，內容同詳情的 `session`，另有 `replayed`；同一 `request_id` 重送回 200 |

清單項目：`agent_tool`、`session_id`、`title`、`project`（專案資料夾的名稱）、`processed_at`、`via`（`batch`／`distill`／`source`）、`job`（批次的 `{id, title}`，其他是 `null`）、`result`（`created`、`updated` 換成數量，另有 `skipped`、`conflicts`、`coverage`、`note`）、`memories`（引用這段對話的成果數）、`status`、`new_messages`、`last_message_at`（最後一則新訊息的時間）、`since`。

- **處理紀錄：** 每段對話只留最近一次。批次沉澱在項目標為 `done` 時寫入；單次沉澱用 `POST .../progress`。成果來源有這段對話、但沒有處理紀錄時也列出，`via` 是 `source`，時間用最後一次引用它的成果版本建立時間。
- **依成果來源推定（`via: source`）：** 成果的新版本會沿用原有的來源，所以推定的時間可能晚於實際沉澱的時間。這個時間只用來估計新訊息，不當成起點：批次項目不附 `previous`，hands-distill 也從頭讀，網頁的 prompt 改成重新沉澱整段對話（PR #17 審查後）。
- **沉澱點：** fingerprint 記下的位置（當時的檔案大小）與時間（修改時間，也就是 `since`，UTC 到毫秒）。沒有 fingerprint 或格式不對時，時間改用 `processed_at`。
- **新訊息：** 沉澱點之後的使用者訊息，以及其他 session 傳來的訊息。使用者訊息和 `sessions list` 的使用者輪數用同一個定義；工具結果與宿主附加的訊息不算。紀錄檔沒有變小時，從沉澱點的位置往後讀；沒有位置或檔案變小時，從頭讀並比時間。
- **狀態：**
  - `new_messages`：新訊息 1 則以上。
  - `no_new`：沒有新訊息。
  - `file_missing`：在 `<CLAUDE_CONFIG_DIR>/projects/` 的專案資料夾裡找不到 `<session_id>.jsonl`。
  - `unknown`：不是 `claude-code` 的對話、session ID 不符合 `^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$`（不找檔案），或紀錄檔讀不了。
- **欄位限制：** `session_title` 500 字內，`fingerprint` 200 字內；`result` 20KB 內，`created`、`updated` 必須是成果 ID 清單，`skipped`、`conflicts` 是 0 以上的整數，`coverage`、`note` 2000 字內。
- **回應不含紀錄檔的路徑：** 只有專案資料夾（紀錄裡的 `cwd`）。
- **只在這台電腦：** 處理紀錄屬運作資料，不增加 `data_version`，也不觸發快照同步。
- **CLI `hands sessions render <session_id> --after <時間>`：** 不是 HTTP API，但重新沉澱時和這些端點一起用。從 offset 0 讀時，改從第一則時間晚於 `--after`（ISO，例如 `since`）的訊息開始；`#N` 編號不變，前文用 `--offset 0` 讀；之後沒有訊息時回空頁，並印出「之後沒有新的訊息」。和 `--offset` 一起給時以 `--offset` 為準。

## 同步與管理

| 方法與路徑 | 說明 |
|---|---|
| `GET v1/sync?wait=&data_version=` | 同步狀態：`state`（synced／scheduled／running／pending_push／snapshot_failed／behind）、`local_data_version`、`last_snapshot_data_version`、`pending_push`、`last_error_code`（offline／auth／remote_missing／remote_diverged／push_failed）、`remote_host`（資料專案 origin 的主機名稱，例如 `github.com`；不含網址、帳密與連接埠；本機路徑或讀不到時是 `null`，E63）等；`wait`（≤60 秒）會等到快照涵蓋指定資料版本且這一輪推送結束 |
| `POST v1/sync` | 立即安排快照並重試待補推 |
| `POST v1/admin/shutdown` | 需要 `X-Hands-Token`（`state/service.json` 的 token）；管理 CLI 使用 |
