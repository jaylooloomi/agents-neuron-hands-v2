# 已沉澱的對話（0.3.3）：設計

- 狀態：使用者在 2026-12-13 對第 2 節的 7 題回覆「全照建議」。
- 來由：使用者希望看到哪些對話已經沉澱過，避免重複沉澱；對話有新的資訊時，要能重新沉澱。0.3.2 把這題（frontendspec 第 13 節的 Q7）延到這一版。
- 工程決策：E64。

## 1. 現況

- **處理紀錄**：只有批次沉澱會記，寫在 `ops_session_progress`，每段對話一列。單次沉澱（hands-distill）不記。
- **判斷內容有沒有變**：批次沉澱建立工作時，只比對 fingerprint（紀錄檔的「大小-修改時間」），不同就重新處理。
- **正式環境的查核**（2026-12-13，只看數量）：
  - 6 段處理過的對話，之後紀錄檔都變了，大小都和記錄的不同。
  - 新增的內容大多是 Claude Code 自己寫的紀錄：`cost-state`、`tools-used`、`api-request-route`、`custom-title`、`last-prompt` 等。其中一段多了 3 則助手訊息。
  - 使用者的新訊息都是 0。照現在的規則，這 6 段全部會被當成有變動，下次批次沉澱會重做。
- **網頁**：只看成果。0.2.6 決定不含批次紀錄（[web-viewer-design](2026-12-12-web-viewer-design.md)）。

## 2. 決定

| 題 | 決定 |
|---|---|
| Q1 清單範圍 | 只列 hands 處理過的對話，單次沉澱和批次沉澱都算；不列還沒沉澱的對話 |
| Q2 怎樣算有新資訊 | 上次沉澱之後，對話裡有使用者的新訊息，或其他 session 傳來的訊息，才算；畫面顯示「有 N 則新訊息」。批次沉澱判斷要不要略過，也改用這個規則 |
| Q3 單次沉澱 | 沉澱完記一筆處理紀錄。開始前先查：沉澱過、之後也沒有新內容，就先告訴使用者，問要不要照做；有新訊息時，說明上次沉澱的時間與新訊息數 |
| Q4 重新沉澱讀哪些 | 只讀上次沉澱之後的新訊息，需要前文再回頭看；`sessions render` 加 `--after` |
| Q5 畫面位置 | 側欄加一組「沉澱紀錄」，裡面一項「已沉澱的對話」。中欄列對話，右欄看詳情 |
| Q6 顯示內容 | 標題、專案、最近一次沉澱的時間與方式、狀態、這段對話產生的成果；有新訊息時附一段可以複製的 prompt |
| Q7 同步 | 處理紀錄只存在這台電腦，不放進資料專案的快照 |

實作中途，使用者要求頂部的名稱改成「Neuron Hands」（frontendspec 13.1）。和 0.3.2 一樣只改畫面上的名稱：分頁標題、指令與 skills 都不變。

## 3. 名詞與規則

### 3.1 處理紀錄與沉澱點

- 處理紀錄：每段對話（`agent_tool` + `session_id`）只留最近一次，存在 `ops_session_progress`。
  - 批次沉澱：`last_job_id` 是批次工作，`result_json` 是那個 session 的結果。
  - 單次沉澱：`last_job_id` 是 NULL，`result_json` 另外記 `via: "distill"` 與標題。
  - 不改資料庫結構（schema 維持 3）。處理紀錄是運作資料：不增加資料版本，不觸發快照同步（Q7）。
- 沉澱點：這次處理開始讀紀錄時，紀錄檔到哪裡。由 fingerprint（`<大小>-<修改時間 ns>`）取得：
  - **位置**：大小，也就是當時檔案的結尾。
  - **時間**（`since`）：修改時間，換成 UTC 的 ISO 時間，到毫秒。
  - 沒有 fingerprint，或格式不對時，位置是空的，時間改用 `processed_at`。
- fingerprint 的來源：
  - 單次沉澱：步驟 1 的 `sessions current`。
  - 批次沉澱：`sessions list`。批次工作的 session 沒帶 fingerprint 時，由服務讀紀錄檔補上（第 4 節）。

### 3.2 新訊息

- 和 `sessions list` 的「使用者輪數」用同一個定義：`type` 是 `user`、不是 sidechain、不是 `isMeta`、不是壓縮摘要，而且文字不是空的、不以 `<` 開頭。
- 另外加上其他 session 傳來的訊息（`isMeta` 而且內文是 `<cross-session-message>`）。
- 怎麼數：
  - 紀錄檔目前的大小 ≥ 沉澱點的位置：從那個位置往後讀，數新訊息。紀錄檔只會往後加，所以這樣讀到的就是沉澱之後新增的內容。
  - 沒有位置，或檔案變小了（被改寫）：從頭讀，只數 `timestamp` 晚於沉澱點時間的訊息。
- 讀檔時先用字串篩出含 `"user"` 的行，再解析 JSON。很大的紀錄檔，也只需要讀沉澱點之後的部分。
- 結果依「路徑、大小、修改時間、沉澱點」快取在服務的記憶體裡。紀錄檔沒變，就不重讀。

### 3.3 狀態

| 狀態 | 條件 | 畫面 |
|---|---|---|
| `new_messages` | 新訊息 ≥ 1 | 有 N 則新訊息 |
| `no_new` | 新訊息 0 | 沒有新訊息 |
| `file_missing` | 這台電腦找不到紀錄檔。Claude Code 會刪除一段時間沒用的對話紀錄（`cleanupPeriodDays`） | 紀錄檔已不在 |
| `unknown` | 不是 Claude Code 的對話、session ID 不是一般格式，或檔案讀不了 | 無法判斷 |

- 找紀錄檔：在 `<CLAUDE_CONFIG_DIR>/projects/` 的各專案資料夾裡，找 `<session_id>.jsonl`。
- session ID 必須符合 `^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$`，不能有路徑字元。不符合時不找檔案，狀態是 `unknown`。

### 3.4 成果來源裡有、但沒有處理紀錄的對話

- 0.3.3 以前用單次沉澱的對話，只出現在成果的來源（`sources`）裡，沒有處理紀錄。
- 這種對話也列出，方式是「依成果來源推定」。時間用最後一次引用這段對話的成果版本建立時間，狀態依這個時間判斷。
- 正式環境目前沒有這種對話：來源的 6 段都有處理紀錄。

## 4. 核心（core）

業務規則都在 core，API 與 CLI 不重複實作。

- **`core/transcripts.py`（新）**：Claude Code 對話紀錄的共用讀法。
  - 從 `cli/sessions.py` 搬來：`projects_root`、`encode_project`、逐行讀、取文字、其他 session 的訊息。
  - 新增：
    - 使用者訊息的判斷（`sessions list` 也改用它）；
    - 找紀錄檔；
    - 數沉澱點之後的新訊息；
    - 讀專案資料夾（前幾行的 `cwd`）。
  - `cli/sessions.py` 改成從這裡匯入。
- **`core/progress.py`（新）**：`SessionStore`。
  - `record`：單次沉澱的處理紀錄。用 `request_id` 防重送。驗證欄位：
    - `session_title` 500 字內；
    - `fingerprint` 200 字內；
    - `result` 20KB 內，`created` 與 `updated` 是成果 ID 清單。
  - `list`：處理紀錄與 3.4 的對話合在一起，依時間由新到舊，可以依狀態篩選與分頁。
  - `get`：一段對話的詳情，附上引用它的成果清單。沒有處理紀錄也沒有來源時，回 `distilled: false`，不算錯誤，給單次沉澱開始前檢查用。
- **`core/batches.py`**：
  - 建立工作時，對有處理紀錄的 session：
    - 沒帶 fingerprint，或和處理紀錄的相同：照舊略過；
    - 不同：數新訊息（Q2）。0 則就略過，原因是 `no_new_messages`；有新訊息、找不到紀錄檔或無法判斷時，排進待處理。
    - 找不到紀錄檔也排進待處理，不略過：呼叫端剛用 `sessions list` 看到這個檔案，服務卻找不到，可能是兩邊的 `CLAUDE_CONFIG_DIR` 不同。略過會靜靜漏掉內容；排進待處理時，讀不到會標成失敗，看得到原因。
  - 新訊息在進入寫入交易之前先數好，不在持有寫入鎖時讀檔。
  - 沒帶 fingerprint 的 session，找得到紀錄檔就由服務補上 fingerprint。這樣處理完記下的沉澱點才準。
  - 讀取工作時，待處理、處理中或失敗、而且以前處理過的 session，附上 `previous: {processed_at, since, via}`，給技能決定從哪裡開始讀（Q4）。

## 5. API（v1，只新增）

| 方法與路徑 | 用途 | 網頁用 |
|---|---|---|
| `GET v1/sessions?status=&limit=&offset=` | 已沉澱的對話清單。`limit` 預設 50、最多 200 | 是 |
| `GET v1/sessions/{agent_tool}/{session_id}` | 一段對話的詳情與引用它的成果；沒有紀錄時回 `distilled: false` | 是 |
| `POST v1/sessions/{agent_tool}/{session_id}/progress` | 單次沉澱的處理紀錄。新建回 201，重送回 200 | 否 |

清單的每一項：

- `agent_tool`、`session_id`、`title`、`project`（專案資料夾的名稱）；
- `processed_at`、`via`（`batch`、`distill` 或 `source`），以及 `job`（批次工作的 `id` 與 `title`）；
- `result`：`created`、`updated` 換成數量，`skipped`、`conflicts` 照錄；另外附 `coverage` 與 `note`（沒有值得保存的內容時的說明）；
- `memories`：引用這段對話的成果數；
- `status`、`new_messages`、`last_message_at`（最後一則新訊息的時間）、`since`。

清單另外回傳：

- `total`：篩選後的數量；
- `counts`：`all` 與各狀態的數量；
- `next_offset`。

詳情多回傳：

- `distilled`、`project_dir`；
- `file`：`modified_at` 與 `size_bytes`；
- `fingerprint`；
- `memory_list`：每筆是 `id`、`title`、`kind`、`status`、`revision`。

回應不含紀錄檔的完整路徑。

## 6. CLI：`sessions render --after <時間>`

- 從第一則時間晚於 `--after` 的訊息開始。`sessions` 已經有給 `list` 用的 `--since`（日期），所以另取名字，避免兩種意思混在一起。`#N` 編號不變，前文可以用 `--offset 0` 讀。
- 實作方式：轉換時記下每則訊息標題在全文裡的位置與時間（`marks`），存進快取。`RENDER_FORMAT` 從 1 升到 2，讓舊快取失效。
- 沒有更新的訊息時，回傳空頁，並註明「上次之後沒有新的訊息」。
- 和 `--offset` 一起給時，以 `--offset` 為準，翻頁照常。

## 7. skills

- **hands-distill**：
  - 步驟 1 取得 session 後，查 `GET v1/sessions/claude-code/<session_id>`。
  - 沉澱過時，用 `sessions render --after <since>` 看新的部分：
    - 除了這次要求沉澱的訊息，沒有新內容：告訴使用者上次沉澱的時間，問要不要照做，等回覆。
    - 有新內容：告訴使用者上次的時間與新訊息數，這次只處理新的部分，需要前文時再回頭看。使用者要求整段重新沉澱時，從頭讀。
  - 保存後記處理紀錄（`POST .../progress`），fingerprint 用步驟 1 取得的。沒有值得保存的內容也記，`result` 註明。全部失敗時不記。
  - 例外：沉澱過程中使用者回覆過問題（例如確認要重新沉澱）時，記錄前再取一次 `sessions current`，`session_id` 相同就用新的 fingerprint。那些回覆屬於這次沉澱；用步驟 1 的值會讓它們變成「有 1 則新訊息」，下次重新沉澱又要再問一次。
  - 回報時提到可以在網頁的「已沉澱的對話」查看。
- **hands-batch-distill**：
  - 略過的規則改寫成：處理過、之後沒有新訊息的 session 自動略過；Claude Code 自己寫的紀錄不算新訊息。
  - 有 `previous` 的 session，萃取時加 `--after <previous.since>`，只處理新的部分。使用者要求全部重做時（`skip_processed: false`），從頭讀。
  - 可以只指定 session ID 建立工作，fingerprint 由服務補上。網頁複製的 prompt 就是這樣用。
- 技能的改動要在新的對話裡實際跑過才算宿主驗收。跑過之前，文件標明「未驗證」。

## 8. 畫面

沿用 frontendspec 第 5、6 節的規則：唯讀、嚴格 CSP、文字一律用 `textContent`、不用 `innerHTML`、不寫死 `http://`。

- **側欄**：成果的分組之後加一組「沉澱紀錄」，裡面一項「已沉澱的對話」，圖示用 `clock`，數字是 `counts.all`。
- **網址**：
  - `#sessions`：對話清單；
  - `#sessions/<agent_tool>/<session_id>`：選了一段對話；
  - 其他：照舊是成果。
  - 點「成果庫」、類型、領域，或在搜尋框打字，就回到成果。
- **中欄**：
  - 標題「已沉澱的對話」。
  - 成果的搜尋與篩選換成狀態下拉，例如「有新訊息（2）」。
  - 顯示「共 N 段對話」。
  - 卡片：標題（沒有標題時，顯示 session ID 的前 8 碼）；專案、最近沉澱的時間與方式；狀態標籤。
- **右欄**：
  - 標題、狀態，以及 session ID（可以複製）。
  - 資訊列：專案、最近一次沉澱（時間與方式；批次附工作標題）、涵蓋範圍、這次的結果（新增 N、更新 M）、紀錄檔（最後修改時間與大小，或「已不在」）。
  - 狀態說明：
    - 有新訊息：「上次沉澱之後有 N 則新訊息（最後一則在〔時間〕）」，加上可以複製的 prompt：
      `用 hands 批次沉澱這個 session 上次沉澱之後的新內容：<session_id>（<標題>）`
    - 沒有新訊息：「上次沉澱之後沒有新訊息，不需要重新沉澱。」
    - 紀錄檔已不在：「找不到這段對話的紀錄檔（Claude Code 可能已刪除），無法重新沉澱；已保存的成果不受影響。」
  - 「這段對話產生的成果（N）」：成果連結，附類型標籤；停用的成果標「停用」。點了回到成果，打開那一筆。
- **寬版**：第一次進清單時，自動選第一段對話，和成果一樣。
- **窄版**：一欄，清單與詳情切換，有「返回清單」。
- **讀取中、沒有資料與錯誤**：「讀取中…」；「還沒有沉澱過的對話。」；錯誤訊息照 API 回的中文。
- **分頁標題**：`已沉澱的對話｜hands 成果瀏覽`，選了對話時是 `<標題>｜hands 成果瀏覽`。

## 9. 不做

- 不列還沒沉澱的對話（Q1）。
- 不自動重新沉澱，不新增排程。
- 處理紀錄不同步到資料專案（Q7）。
- 不列批次工作本身，只在對話的詳情附上工作標題。
- 不改資料庫結構。網頁仍然只能看。

## 10. 測試與驗收

- pytest：
  - 新訊息的數法：依位置、依時間、其他 session 的訊息、`isMeta`、壓縮摘要、sidechain、`<` 開頭、檔案變小、找不到檔案、不合格式的 ID；
  - 處理紀錄的驗證與防重送；
  - 清單的合併、標題的來源、成果數、狀態數量、篩選與分頁；
  - 批次的新規則與補上 fingerprint；
  - `render --after` 與快取失效；
  - API 的連接；
  - 網頁只呼叫允許的 API；
  - 處理紀錄不增加資料版本。
- Node：`text.js` 的新純函式。
- 瀏覽器：隔離環境，用示意的對話紀錄與處理紀錄，涵蓋 4 種狀態與 3 種方式；寬版與窄版、深淺色、讀取失敗。截圖給使用者驗收。
- 宿主驗收：新的對話裡實際跑單次沉澱與批次沉澱（7 節）。跑過之前標明未驗證。
