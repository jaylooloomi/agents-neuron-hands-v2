# 唯讀網頁畫面：設計

- 日期：2026-12-12
- 狀態：使用者已確認設計（2026-12-12）
- 預計版本：0.2.6
- 實作計畫：[../plans/2026-12-12-web-viewer.md](../plans/2026-12-12-web-viewer.md)

## 目的

讓使用者用瀏覽器快速看到 hands 已沉澱的成果（經驗、偏好與習慣、規範與標準、流程）。

依使用者決定：
- 只看成果，不含批次沉澱紀錄；
- 畫面只能看、不能改。

## 做法

由 hands 本機服務直接提供網頁，畫面只呼叫既有的 v1 讀取 API。

比較過、未採用的做法：
- **匯出單一 HTML 檔**：不用改服務，但內容是匯出當下的快照，之後新增的成果要重新匯出才看得到。
- **獨立的前端程式**（例如 React）：要多一套建置工具和一個要管理的程式，對簡單的畫面太重。

## 畫面

> 0.3.1 起版面改為三欄工作台，見 [frontendspec](frontendspec.md)。本節保留 0.2.6 的設計；唯讀、安全與不計次的規則照舊。

畫面文字用繁體中文。時間一律以本機時間顯示絕對日期與時刻，例如 2026-12-12 21:05。

1. **頂部**：工具版本、成果數（啟用／停用）、資料版本、同步狀態。（0.3.0 起只顯示成果數，見[建議 prompt 設計](2026-12-12-suggested-prompt-design.md)。）
2. **統計**：
   - 列出四種類型與各領域的數量。
   - 點類型或領域就套用篩選，再點一次取消。
   - 「未指定」領域只顯示數量，不能篩選，因為 find 沒有「未指定領域」這個條件。
3. **搜尋與篩選**：關鍵字、類型、領域，以及「包含停用」。關鍵字停止輸入 300 毫秒後才查詢。
4. **清單**：
   - 沒有關鍵字時由新到舊排列；有關鍵字時依相關度。
   - 每筆顯示標題、類型、領域、摘要（最多兩行）、更新時間與版本；停用的成果加上標示。
   - 一次 50 筆，底部有「載入更多」。
5. **詳情**：點一筆後顯示
   - 類型、領域、狀態、驗證狀態、依據、版本、建立與更新時間、任務使用次數；
   - 摘要、適用情境、關鍵字；
   - 全文（見「全文顯示」）；
   - 來源：對話標題（沒有標題時顯示 session ID）、宿主與位置；
   - 相關成果：「整併自」與「已整併進」，點了開啟那一筆；
   - 版本歷史：每一版的版本號、時間、狀態、修改原因，以及改了哪些欄位。
6. **網址**：選取的成果會寫進網址的 `#<ID>`，可以用瀏覽器的上一頁，也可以加進書籤。
7. **版面**：視窗寬度 900px 以上時，左邊清單、右邊詳情；較窄時上下排列。深淺色跟隨系統設定。
8. **錯誤**：
   - API 回錯誤時，顯示它的 message。
   - 連不上服務時，提示「hands 服務沒有在執行，請執行 hands ui」。

### 顯示用標籤

| 欄位 | 值與標籤 |
|---|---|
| kind | experience 經驗、preference 偏好與習慣、standard 規範與標準、procedure 流程 |
| basis | user_directive 使用者要求、observation 實際觀察、inference AI 推論 |
| verification_status | unverified 未驗證、verified 已驗證、disputed 有爭議 |
| status | active 啟用、disabled 停用 |
| derived_from 關聯 | 本筆指向他筆：整併自；他筆指向本筆：已整併進 |

### 全文顯示

content_md 以簡單的 Markdown 排版。

- **支援的語法**：標題、段落、清單（依縮排最多三層）、引言、表格、程式碼區塊、行內程式碼、粗體。
- **連結**：只顯示文字和網址，不做成可以點的連結。
- **其他語法**：照原文顯示。
- **安全**：所有內容都用 `textContent` 建立節點，不使用 `innerHTML`；成果裡的 HTML 只會當成文字顯示。

## 資料來源（只用既有 API）

| 用途 | 請求 |
|---|---|
| 頂部狀態 | `GET /v1/health`；`GET /v1/overview?include_disabled=true`（取 by_status）。0.3.0 起不再呼叫 health |
| 統計 | `GET /v1/overview?include_disabled=<是否勾選包含停用>` |
| 清單 | `GET /v1/find?q=&kind=&domain=&include_disabled=&limit=50&offset=` |
| 詳情 | `POST /v1/get`，內容 `{"ids": [id], "purpose": "maintenance"}`；`GET /v1/memories/{id}/revisions` |

- **讀全文一律用 `purpose: "maintenance"`**：依 Schema 規劃，摘要瀏覽與維護讀取不計任務使用次數。
- **不新增 API，也不重複實作業務規則**：排序、搜尋與計數都由 core 處理。
- **只顯示最新一次查詢的結果**：同時有多個查詢在進行時，較早送出的結果會被忽略。

## 服務端

- **新增三個路由**：都不在 `/v1` 下，不屬於 API 契約。
  - `GET /`：回傳 index.html。
  - `GET /ui/app.js`
  - `GET /ui/app.css`
- **檔案位置**：放在 `src/hands/web/`，以套件資源讀取；pyproject 的 package-data 加入 `web/*`。路由只有這三個固定路徑，沒有路徑參數。
- **回應標頭**：這三個回應都加上
  - `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`
  - `X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`X-Frame-Options: DENY`
  - `Cache-Control: no-store`：更新版本後不會拿到舊頁面。
- **本機限制**：沿用現有的 Host 檢查，所有路由都只接受 Host 為 127.0.0.1、localhost 或 [::1] 的請求。
- **不連外網**：頁面不從網路載入任何資源，沒有 CDN、外部字型或分析工具。

## CLI：`hands ui`

執行 `hands ui [--no-open]` 時：

1. 確保服務在執行。跟其他指令一樣按需啟動；如果在跑的是舊版服務，會換成新版。
2. 印出網址 `http://127.0.0.1:<port>/`。
3. 用預設瀏覽器打開；加 `--no-open` 時只印網址。打不開瀏覽器時，提示手動開啟網址。

## Skill

hands-load 有兩處修改：
- **description**：加上「打開 hands 畫面」「用網頁看 hands 成果」等說法。
- **內文**：加一節，說明執行 `{{HANDS_CLI}} ui` 並回報網址，也說明畫面只能在這台電腦的瀏覽器開。

## 不做

- 在畫面上修改、停用、還原或標記驗證；這些用 hands-adjust。
- 批次沉澱紀錄（使用者決定先不做）。
- 登入、匯出，以及從其他電腦或手機開啟。

## 測試

- **自動測試**（`tests/test_web_ui.py`）：
  - 三個路由的狀態碼、Content-Type 與安全標頭。
  - Host 不是本機時回 403。
  - 不在這三個路徑內的請求（例如 `/ui/x.js`）回 404。
  - 頁面只引用 `/ui/app.js` 和 `/ui/app.css`，不含外部網址。
  - `hands ui --no-open` 只印網址、不開瀏覽器；不加 `--no-open` 時會呼叫瀏覽器開啟。
- **打包檢查**：在乾淨的虛擬環境安裝套件，確認 `web/` 的三個檔案有被打包進去。
- **瀏覽器實測**：
  - **環境**：隔離的 HANDS_HOME、另一個埠，並關閉同步。
  - **資料**：用 SQLite backup 取得正式資料的一致快照，放進隔離環境。
  - **檢查項目**：載入、統計、篩選、中英文搜尋、載入更多、詳情、相關成果的連結、包含停用、窄視窗。
  - **使用次數**：看過詳情後，確認任務使用次數沒有改變。
  - **紀錄方式**：證據只記數量；截圖只傳給使用者，不放進 repo。

## 限制

- 只有服務在執行時才打得開；重開機後要先執行 `hands ui` 或任何 hands 指令。
- 只能在本機的瀏覽器開。
