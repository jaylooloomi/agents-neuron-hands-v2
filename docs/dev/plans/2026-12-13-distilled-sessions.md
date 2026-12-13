# 已沉澱的對話（0.3.3）：實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**目標：** 照 [設計](../specs/2026-12-13-distilled-sessions-design.md) 做到四件事：

- 網頁看得到哪些對話已經沉澱過，之後有沒有新訊息；
- 單次沉澱也記處理紀錄；
- 「有新資訊」改看新訊息，不看紀錄檔有沒有變；
- 重新沉澱只讀新的部分。

版本 0.3.3。

**架構：**

- **core**：
  - 新增 `transcripts.py`：對話紀錄的共用讀法與新訊息的數法；
  - 新增 `progress.py`：處理紀錄的記錄、清單與詳情；
  - `batches.py` 改用新規則。
- **API**：v1 新增 3 個端點。
- **CLI**：`sessions render --after`。
- **skills**：hands-distill、hands-batch-distill。
- **網頁**：新增模組 `sessions.js`；`main.js` 依網址切換成果與對話兩種模式。

**技術：** Python 3.14、FastAPI、SQLite（schema 3 不變）；原生 ES modules；pytest 與 `node --test`。

---

## 慣例

- 照 [0.3.2 計畫](2026-12-13-header-sidebar-panels.md) 的慣例：
  - 在 `feature/hands-v2` 提交，不推送；
  - 提交前用私人詞清單掃描暫存區，也檢查提交訊息；
  - 不用 `innerHTML` 等寫法、`style` 屬性與 `http(s)://` 字串。
- 測試的對話紀錄一律用 `tmp_path` 底下的 `CLAUDE_CONFIG_DIR`（`tests/conftest.py` 已自動隔離），內容是虛構的。
- 處理紀錄是運作資料：不呼叫 `_after_write`，不增加資料版本，不觸發同步。
- 每個任務先寫會失敗的測試，再實作，跑過相關測試後提交。

## 檔案

| 檔案 | 動作 | 內容 |
|---|---|---|
| `src/hands/core/transcripts.py` | 新 | 對話紀錄的共用讀法、`Marker`、`new_messages()`、找紀錄檔、專案資料夾 |
| `src/hands/cli/sessions.py` | 改 | 改從 `core.transcripts` 匯入；`render(..., after=None)`；轉換結果多 `marks`；`RENDER_FORMAT = 2` |
| `src/hands/cli/main.py` | 改 | `sessions --after`；印出 after 的說明 |
| `src/hands/core/progress.py` | 新 | `SessionStore`：`record()`、`list()`、`get()`、`status_of()` |
| `src/hands/core/service.py` | 改 | `self.sessions = SessionStore(self)` |
| `src/hands/core/batches.py` | 改 | 新的略過規則、補上 fingerprint、`previous` |
| `src/hands/api/app.py` | 改 | 3 個端點 |
| `skills/mainagent/distill/SKILL.md` | 改 | 開始前查、只讀新的部分、記處理紀錄 |
| `skills/mainagent/batch-distill/SKILL.md` | 改 | 新的略過規則、`previous` 與 `--after` |
| `src/hands/web/index.html` | 改 | 側欄「沉澱紀錄」、中欄的狀態下拉 |
| `src/hands/web/js/sessions.js` | 新 | 對話卡片、狀態下拉、對話詳情 |
| `src/hands/web/js/text.js`、`labels.js` | 改 | 純函式：網址解析、狀態說明、可複製的 prompt；狀態與方式的文字 |
| `src/hands/web/js/api.js`、`sidebar.js`、`main.js` | 改 | `listSessions`、`getSession`；側欄項目；兩種模式 |
| `src/hands/web/app.css` | 改 | 對話卡片、狀態標籤、詳情、模式切換 |
| `src/hands/api/web.py` | 改 | `JS_MODULES` 加 `sessions` |
| `scripts/mockup_fixture.py` | 改 | 示意的對話紀錄與處理紀錄（瀏覽器實測用） |
| `tests/test_transcripts.py` | 新 | 新訊息的數法 |
| `tests/test_session_progress.py` | 新 | 處理紀錄、清單、詳情、批次規則、API |
| `tests/test_render_after.py` | 新 | `render --after` |
| `tests/test_web_ui.py`、`tests/test_install.py` | 改 | 資產與允許的 API；安裝後的 skill 文字 |
| `tests/web/text.test.mjs` | 改 | 新的純函式 |

## 任務 1：對話紀錄的共用讀法（`core/transcripts.py`）

- [ ] 寫 `tests/test_transcripts.py`（用 `write_transcript` 的寫法產生 `.jsonl`）：
  - `is_user_message`：一般訊息算；`isMeta`、壓縮摘要、sidechain、空白、`<` 開頭、工具結果（content 只有 `tool_result`）都不算。
  - `counts_as_new`：使用者訊息與其他 session 的訊息算；助手訊息、`cost-state`、`custom-title` 等不算。
  - `new_messages`：
    - 依位置：先寫 3 則，取 fingerprint，再加 2 則使用者訊息與 3 列宿主紀錄，結果 `count == 2`，`basis == "offset"`，`last_at` 是最後一則的時間；
    - 只加宿主紀錄時是 0；
    - 檔案變小時（重寫成較短的內容）改依時間，只數時間晚於沉澱點的訊息，`basis == "time"`；
    - 沒有位置、也沒有時間：`count is None`、`basis == "unknown"`；
    - JSON 有空白（`"type": "user"`）與沒有空白（`"type":"user"`）都數得到。
  - `marker`：`"123-1765603531123000000"` 換成位置 123 與 `2025-12-13T05:25:31.123Z`；格式不對時用傳入的時間。
  - `valid_session_id`：UUID 可以；`../x`、`a/b`、`a.b`、空字串、129 字都不行。
  - `session_index` 與 `locate`：找得到各專案資料夾裡的紀錄；不是 `claude-code`、ID 不合格式或找不到時回 `None`。
  - `project_dir`：取前面幾行的第一個 `cwd`；沒有時回 `None`。
- [ ] 跑 `.venv/Scripts/python.exe -m pytest tests/test_transcripts.py -q`，確認失敗（模組不存在）。
- [ ] 新增 `src/hands/core/transcripts.py`：
  - 從 `cli/sessions.py` 搬來 `projects_root`、`encode_project`、`entries`（原 `_entries`）、`text_of`、`cross_session`，名稱去掉底線，行為不變。
  - 新增 `is_user_message`、`counts_as_new`。`counts_as_new` 等於「不是 sidechain、`type == "user"`，而且是其他 session 的訊息或 `is_user_message`」。
  - 新增：

    ```python
    SESSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")

    @dataclass(frozen=True)
    class Marker:
        offset: int | None  # 沉澱點的位置（當時檔案的大小）
        since: str | None   # 沉澱點的時間（UTC ISO，到毫秒）

    def parse_fingerprint(value) -> tuple[int, int] | None: ...   # "<大小>-<修改時間 ns>"
    def fingerprint_of(path: Path) -> str: ...                    # 與 sessions list 相同的格式
    def iso_from_ns(ns: int) -> str: ...
    def marker(fingerprint, fallback_time) -> Marker: ...
    def valid_session_id(value) -> bool: ...
    def session_index() -> dict[str, Path]: ...                   # 各專案資料夾的 <id>.jsonl
    def locate(agent_tool, session_id, index=None) -> Path | None: ...
    def project_dir(path: Path, max_lines: int = 200) -> str | None: ...
    def new_messages(path: Path, mark: Marker) -> dict: ...       # {"count", "last_at", "basis"}
    ```

  - `new_messages` 的讀法：
    - 位置可用（`mark.offset <= 檔案大小`）時，從位置往後讀，每一行都算數；
    - 否則從頭讀，只數 `timestamp` 晚於 `mark.since` 的訊息；
    - 兩者都沒有時回 `{"count": None, "last_at": None, "basis": "unknown"}`；
    - 二進位模式逐行讀，先篩 `b'"user"' in line`，再 `json.loads`；解析失敗的行略過；
    - 時間用 `datetime.fromisoformat` 比較，不比字串；
    - 結果依 `(路徑, 大小, 修改時間 ns, offset, since)` 快取：用 `threading.Lock` 保護，最多 512 筆，滿了就清空。
- [ ] `cli/sessions.py` 刪掉搬走的函式，改成 `from ..core.transcripts import ...`。`_summary` 的使用者輪數改用 `is_user_message`，其他 session 的訊息仍另外計數，輸出不變。
- [ ] 跑 `tests/test_transcripts.py`、`tests/test_cli.py`、`tests/test_render_large.py`、`tests/test_host_fixes.py`，全部通過。
- [ ] 提交：「核心：對話紀錄的共用讀法與新訊息的數法（0.3.3）」。

## 任務 2：處理紀錄（`core/progress.py`）

- [ ] 寫 `tests/test_session_progress.py` 的第一部分（直接用 `core` fixture）：
  - `record`：
    - 新建後，`ops_session_progress` 有一列：`last_job_id` 是 NULL，`result_json` 含 `via: "distill"` 與標題；
    - 同一 `request_id`、同樣內容重送，回 `replayed: True`，不多寫；內容不同時是 `RequestConflict`；
    - 欄位錯誤是 `InvalidInput`：多餘的欄位、標題超過 500 字、`fingerprint` 超過 200 字、`result` 超過 20KB、`created` 不是字串清單；
    - 資料版本不變，`on_change` 沒有被呼叫。
  - `list`：
    - 合併三種來源：批次的處理紀錄、單次沉澱、只出現在成果來源裡的對話；
    - 標題的優先順序：單次沉澱記的標題、批次項目的標題、來源的標題；
    - `memories` 是引用這段對話的成果數（不同成果才算，各版本合計）；
    - 依 `processed_at` 由新到舊；來源推定的時間是最後一次引用它的成果版本時間；
    - 狀態：有新訊息、沒有新訊息、紀錄檔已不在、無法判斷（session ID 不合格式；`agent_tool` 不是 `claude-code`）各一段；`counts` 正確；
    - `status` 篩選、`limit` 與 `offset`、`next_offset`；`status` 不是 4 種之一時是 `InvalidInput`。
  - `get`：
    - 有紀錄時，`memory_list` 列出引用它的成果（`id`、`title`、`kind`、`status`、`revision`），也回傳 `file`、`project_dir`、`fingerprint`、`since`；
    - 沒有紀錄時回 `distilled: False`，不丟錯；
    - 回應不含紀錄檔的完整路徑。
- [ ] 跑測試，確認失敗。
- [ ] 新增 `src/hands/core/progress.py`：

  ```python
  STATUSES = ("new_messages", "no_new", "file_missing", "unknown")

  def status_of(agent_tool, session_id, mark, index) -> dict:
      """{"status", "new_messages", "last_message_at", "path"}：path 只給 core 內部用，不放進 API 回應。"""

  class SessionStore:
      def __init__(self, core): ...
      def record(self, agent_tool, session_id, payload) -> dict: ...  # {"session": 詳情, "replayed": bool}
      def list(self, *, status=None, limit=50, offset=0) -> dict: ...  # {"items", "total", "counts", "next_offset"}
      def get(self, agent_tool, session_id) -> dict: ...  # {"session": {...}}
  ```

  - `status_of`：`agent_tool` 不是 `claude-code` 或 ID 不合格式是 `unknown`；找不到檔案是 `file_missing`；讀檔發生 `OSError`，或 `new_messages` 回 `count is None`，是 `unknown`。
  - 讀取時一次查出兩組資料：
    - 處理紀錄：`LEFT JOIN ops_batch_jobs`（工作標題）與 `ops_batch_items`（項目標題）；
    - 來源：`sources` JOIN `memory_sources` 與 `memory_revisions`，取不同成果的數量，以及最後一次引用的時間。
  - 同一段對話合成一列：
    - `via`：有 `last_job_id` 是 `batch`；`result_json.via == "distill"` 是 `distill`；只有來源是 `source`；
    - 沉澱點：`transcripts.marker(fingerprint, processed_at)`；來源推定的是 `Marker(None, 最後引用時間)`。
  - 一次請求只建一次 `session_index()`。專案資料夾依路徑快取。
  - `record` 的寫入：
    - 用 `core._write_lock` 與 `db.write_txn`；
    - 防重送：`core._replay(conn, request_id, "session_record", hash)`、`core._remember(...)`；
    - 寫入用 `INSERT ... ON CONFLICT(agent_tool, session_id) DO UPDATE`。
- [ ] `core/service.py` 的 `__init__` 加 `self.sessions = SessionStore(self)`。
- [ ] 跑測試，全部通過後提交：「核心：處理紀錄的記錄、清單與詳情（0.3.3）」。

## 任務 3：批次的新規則（`core/batches.py`）

- [ ] 在 `tests/test_session_progress.py` 加：
  - 處理過、fingerprint 不同，但之後只多了宿主紀錄：`skipped`，`result.reason == "no_new_messages"`。
  - 處理過、之後有 2 則新訊息：`pending`。`get` 的項目附 `previous`：`processed_at`、`since`（等於 marker 的時間）、`via`。
  - 處理過、fingerprint 不同，但服務找不到紀錄檔：`pending`，不略過（既有的 `test_batch_progress_resume_and_skip_processed` 的 s2 就是這種情形）。
  - 沒帶 fingerprint、找得到紀錄檔：服務補上 fingerprint，格式是 `<大小>-<ns>`；這段沒處理過，所以是 `pending`。
  - 沒帶 fingerprint 的重送：`request_id` 與內容相同，仍是重送，不會因為補上的 fingerprint 不同而衝突。
  - `skip_processed: false`：照舊全部 `pending`，有處理紀錄的也附 `previous`。
  - 項目標成 `done` 以後不再附 `previous`；處理紀錄的 fingerprint 是補上的那個。
- [ ] 跑測試，確認失敗。
- [ ] 改 `BatchStore.create`：
  - `payload_hash` 用使用者送來的內容計算，在補上 fingerprint 之前算好。
  - 進入寫入鎖之前：
    - 讀出全部處理紀錄；
    - 建 `session_index()`；
    - 沒帶 fingerprint 而且找得到紀錄檔的，用 `transcripts.fingerprint_of()` 補上；
    - 有處理紀錄、fingerprint 也不同的，用 `progress.status_of()` 先算好狀態。
  - 交易內：
    - 沒有 fingerprint，或和處理紀錄相同：照舊略過；
    - 其餘看先算好的狀態：只有 `no_new` 略過，`reason` 是 `no_new_messages`；其他排進待處理；
    - 處理紀錄在這段時間被改過（fingerprint 或 `processed_at` 和先讀的不同）時，排進待處理。
- [ ] 改 `BatchStore.get`：狀態是 `pending`、`running`、`failed`，而且有處理紀錄的項目，加 `previous`。
- [ ] 跑 `tests/test_session_progress.py` 與既有的批次測試（`tests/test_core_write.py`、`tests/test_followups.py` 裡的批次部分），全部通過後提交：「核心：批次沉澱改看新訊息，並補上 fingerprint（0.3.3）」。

## 任務 4：API

- [ ] 在 `tests/test_session_progress.py` 用 `fastapi.testclient.TestClient(create_app(core, ...))` 加：
  - `GET /v1/sessions`：`ok`、`items`、`counts`；`status=bad` 回 400，錯誤碼 `invalid_input`。
  - `GET /v1/sessions/claude-code/<id>`：有紀錄與沒有紀錄（`distilled: false`）各一。
  - `POST /v1/sessions/claude-code/<id>/progress`：新建回 201，重送回 200 而且 `replayed: true`。
- [ ] 跑測試，確認失敗。
- [ ] `api/app.py` 加三個端點，寫法和批次的端點相同，業務規則都在 core。
- [ ] 跑測試，全部通過後提交：「API：已沉澱的對話與單次沉澱的處理紀錄（0.3.3）」。

## 任務 5：`sessions render --after`

- [ ] 寫 `tests/test_render_after.py`：
  - 6 則訊息，時間各差 1 分鐘：
    - `after=第 3 則的時間`，第一頁從 `#4` 開始，頁首說明前面還有 `#1–#3`；
    - 翻頁的 `next_offset` 照舊可用。
  - 時間比最後一則晚：空頁，`after_found` 是 False，註明沒有新的訊息。
  - `--brief` 也可以用，`#N` 編號和完整讀法相同。
  - 同時給 `offset > 0` 時，以 `offset` 為準。
  - 快取：`RENDER_FORMAT` 是 2。沒有 `marks` 的舊快取會重新轉換。
  - CLI：`hands sessions render <id> --after <時間>` 的輸出含「從 … 之後」的說明。
- [ ] 跑測試，確認失敗。
- [ ] 改 `cli/sessions.py`：
  - `_convert` 寫每則訊息的標題列時，記下它在 `lines` 的序號與原始 `timestamp`。組成全文時算出字元位置，存進 `marks: [[位置, 時間], ...]`。開頭的標題也算進位置。
  - `RENDER_FORMAT = 2`。`_usable` 另外要求有 `marks`。
  - `render(..., after=None)`：`after` 有值、`offset == 0` 時，找第一個時間晚於 `after` 的 mark 當起點。回傳多 `after`、`after_offset`、`after_found`。
- [ ] 改 `cli/main.py`：
  - 加 `--after`，說明是「render：從這個時間（ISO）之後的第一則訊息開始」。
  - 印出時，在頁首加一行「（從 <after> 之後的第一則訊息開始；前面的內容可以用 --offset 0 讀）」；沒有新訊息時印「（<after> 之後沒有新的訊息）」。
- [ ] 跑測試，全部通過後提交：「CLI：sessions render --after，只讀上次沉澱之後的訊息（0.3.3）」。

## 任務 6：skills

- [ ] `skills/mainagent/distill/SKILL.md`：
  - 指令表加兩列：查這段對話的沉澱紀錄（`call GET v1/sessions/claude-code/<session_id>`）；記處理紀錄（`call POST v1/sessions/claude-code/<session_id>/progress --file ...`）。
  - 步驟 1 之後加「查沉澱紀錄」：照設計 7 節。
  - 保存之後加「記處理紀錄」：
    - `request_id` 用 `distill-<session_id 前 8 碼>-<時間>`；
    - `fingerprint` 用步驟 1 取得的；
    - `result` 是 `created`、`updated`、`skipped`、`conflicts`、`coverage`。
  - 回報加一句：可以在網頁的「已沉澱的對話」查看。
- [ ] `skills/mainagent/batch-distill/SKILL.md`：
  - 步驟 3 的略過規則改成新的說法；
  - 步驟 4 遇到有 `previous` 的 session，要 subagent 讀紀錄時加 `--after <previous.since>`；
  - 可以只用 session ID 建立工作，fingerprint 由服務補上。
- [ ] `tests/test_install.py`：安裝後的 hands-distill 含 `v1/sessions/claude-code/`；hands-batch-distill 含 `--after`。
- [ ] 跑 `tests/test_install.py`，通過後提交：「skills：單次沉澱記處理紀錄，重新沉澱只讀新的部分（0.3.3）」。

## 任務 7：網頁

- [ ] `tests/web/text.test.mjs` 加：
  - `parseRoute`：
    - `""` 與 `"M01ABC"` 是成果；
    - `"sessions"` 是對話清單；
    - `"sessions/claude-code/<id>"` 是選了對話；
    - 編碼過的字元可以還原；壞掉的編碼回成果模式。
  - `sessionHash`：與 `parseRoute` 可以互換。
  - `describeSessionStatus`：4 種狀態的文字、色調、圖示，例如「有 3 則新訊息」。
  - `sessionPrompt`：有標題、沒有標題兩種；只在有新訊息時回傳文字，其他狀態回 `null`。
  - `sessionLabel`：沒有標題時用「session」加上 ID 前 8 碼。
- [ ] `tests/test_web_ui.py`：
  - 資產清單有 `sessions.js`；
  - 頁面允許的 API 多 `sessions`；
  - `sessions.js` 也不用禁止的寫法；
  - 頁面有 `nav-sessions` 與 `session-status`。
- [ ] 跑 `node --test tests/web/*.test.mjs` 與 `tests/test_web_ui.py`，確認失敗。
- [ ] 實作：
  - `labels.js`：`SESSION_STATUS`（文字、色調、圖示：`refresh-cw`、`circle-check`、`cloud-off`、`circle-question-mark`）、`SESSION_VIA`。
  - `text.js`：上面 5 個純函式。
  - `api.js`：`listSessions({ status, offset })`、`getSession(agentTool, sessionId)`。
  - `sessions.js`：
    - `renderSessionCards(items, { append, selected })`、`markSessionSelected(key)`；
    - `renderSessionFilter(counts, status)`：狀態下拉的選項與數量；
    - `renderSessionDetail(session, { onMemory })`：照設計 8 節。複製用 `dom.js` 的 `copyButton` 與 `copyText`。
  - `sidebar.js`：`renderSessionsNav({ count, current })`。
  - `index.html`：
    - 側欄的最後加「沉澱紀錄」一組（`#nav-sessions`）；
    - 中欄加狀態下拉 `#session-status`，平常隱藏；
    - 兩種模式的標題都放在 `.pane-title`。
  - `main.js`：
    - `state.mode` 是 `memories` 或 `sessions`；`hashchange` 交給 `route()`；
    - 對話清單有自己的序號、下一頁與自動載入，和成果清單分開，不互相蓋掉；
    - 在搜尋框打字，或點成果庫、類型、領域時，回到成果模式；
    - 啟動時讀一次 `GET v1/sessions?limit=1` 取得數量，放進側欄。
  - `app.css`：
    - `#app[data-mode="sessions"]` 時，隱藏成果的搜尋、篩選與類型數字，顯示狀態下拉；
    - 對話卡片、狀態標籤（沿用 `pill` 的色調）、詳情的資訊列與成果清單；深淺色都要。
  - `api/web.py`：`JS_MODULES` 加 `"sessions"`。
- [ ] 跑 `node --test tests/web/*.test.mjs`、`tests/test_web_ui.py` 與 `tests/test_web_js.py`，全部通過後提交：「網頁：已沉澱的對話（0.3.3）」。

## 任務 8：瀏覽器實測與截圖

- [ ] `scripts/mockup_fixture.py` 加一個選項：在指定的 `CLAUDE_CONFIG_DIR` 寫 6 段示意對話。內容是虛構的，涵蓋：
  - 批次處理、之後沒有新訊息（只加宿主紀錄）；
  - 批次處理、之後有 3 則新訊息；
  - 單次沉澱、之後沒有新訊息；
  - 紀錄檔已不在；
  - 只出現在成果來源裡；
  - session ID 不合格式。

  處理紀錄用 API 建立：批次工作與 `POST .../progress`。
- [ ] 在 scratchpad 的隔離環境啟動服務：`HANDS_HOME` 與 `CLAUDE_CONFIG_DIR` 都在 scratchpad，同步接本機 bare 遠端。
- [ ] 內建瀏覽器實測：
  - 側欄數量；清單、狀態篩選；
  - 詳情的每種狀態；複製 prompt 的按鈕（剪貼簿要由使用者試）；
  - 點成果回到成果模式；上一頁與下一頁；
  - 寬版自動選第一段；窄版的返回清單；
  - 深淺色；讀取失敗（停掉服務）；
  - 頂部名稱是 Neuron Hands，375 寬也放得下；
  - console 沒有錯誤；頁面只呼叫允許的 API。
- [ ] 無頭 Chrome 截圖：
  - 寬 1920 的淺色與深色；
  - 1280 的詳情（有新訊息、紀錄檔已不在）；
  - 1024 的抽屜；375 的清單與詳情。
- [ ] 截圖只傳給使用者，不放進 repo。

## 任務 9：文件與版本

- [ ] `pyproject.toml` 與 `src/hands/__init__.py` 改成 0.3.3。
- [ ] `docs/dev/api-contract.md`：3 個端點、`GET v1/batches/{id}` 項目的 `previous`、`sessions render --after`、頁面允許的 API。
- [ ] `docs/dev/engineering-decisions.md`：E64。
- [ ] `docs/dev/specs/frontendspec.md`：第 14 節，指向設計文件，列出畫面的重點。
- [ ] `docs/dev/evidence/2026-12-13-distilled-sessions.md` 與 `docs/dev/evidence/README.md`。
- [ ] `PROGRESS.md`：
  - 決定表多兩列：已沉澱的對話，以及名稱改成 Neuron Hands；
  - 下一步加第 9 項：宿主驗收要在新的對話裡做；
  - 補記 PR #16。
- [ ] 跑全部 pytest 與 Node 測試，通過後提交：「文件：0.3.3 的 API 契約、E64、證據與版本號」。
