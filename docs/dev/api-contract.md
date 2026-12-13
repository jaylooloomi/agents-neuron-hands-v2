# hands 本機 HTTP API 契約（API v1，工具 0.3.2）

這份是與程式一致的技術契約：`src/hands/api/app.py`、`src/hands/core/`。產品層級的規劃見 [../HTTP-API規劃.md](../HTTP-API規劃.md)；這裡記錄實作時採用的切分與欄位（工程決策 E24–E36）。

## 共通

- **位址：** `state/service.json` 的 `base_url`。預設 `http://127.0.0.1:48731`，被占用時由系統分配埠。只接受 Host 為 127.0.0.1／localhost／[::1] 的請求，其他回 403 `forbidden_host`。
- **呼叫方式：** skills 查詢時用 `hands call METHOD v1/<路徑> --stdin`，以 heredoc 送 UTF-8 JSON；寫入與含反斜線的請求先用 Write 工具寫成 UTF-8 檔案，再用 `--file <檔案>` 送出（E44）。這個指令會按需啟動服務並輸出回應 JSON。在 Windows Git Bash 下路徑不要加開頭斜線（E33）。
- **網頁畫面：** `GET /`、`/ui/app.css` 與 `/ui/js/<模組>.js` 是唯讀網頁畫面的靜態檔，路徑是固定清單（`hands.api.web.JS_MODULES`），清單以外回 404；不屬於 v1 契約，也不列在 OpenAPI。畫面只呼叫本文件的讀取 API：overview、find、get、revisions，頂部同步狀態用的 `GET v1/sync`（只讀，不觸發同步），以及設定視窗與左下角用的 `GET v1/about`。讀全文用 `purpose: "maintenance"`，不計次（E59、E61、E63）。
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
| `GET v1/batches/{id}` | — | `state`（open／completed）、`counts`、`next`（下一個待處理項目）、`items[...]` |
| `PATCH v1/batches/{id}/items` | `{agent_tool, session_id, status, result?, error?, fingerprint?}` | `job`（state、counts、next）與 `item` |

- **單項狀態：** `pending`／`running`／`done`／`failed`／`skipped`。設為 `running` 時嘗試次數加一；`failed` 必須附 `error`；`done` 會記錄該 session 已處理。
- **自動略過：** 建立批次時，已處理過且 fingerprint 未變的 session 直接標為 `skipped`，`result.reason` 為 `already_processed`。
- **不觸發同步：** 進度屬運作資料，不增加 `data_version`，也不觸發同步（E32）。

## 同步與管理

| 方法與路徑 | 說明 |
|---|---|
| `GET v1/sync?wait=&data_version=` | 同步狀態：`state`（synced／scheduled／running／pending_push／snapshot_failed／behind）、`local_data_version`、`last_snapshot_data_version`、`pending_push`、`last_error_code`（offline／auth／remote_missing／remote_diverged／push_failed）、`remote_host`（資料專案 origin 的主機名稱，例如 `github.com`；不含網址、帳密與連接埠；本機路徑或讀不到時是 `null`，E63）等；`wait`（≤60 秒）會等到快照涵蓋指定資料版本且這一輪推送結束 |
| `POST v1/sync` | 立即安排快照並重試待補推 |
| `POST v1/admin/shutdown` | 需要 `X-Hands-Token`（`state/service.json` 的 token）；管理 CLI 使用 |
