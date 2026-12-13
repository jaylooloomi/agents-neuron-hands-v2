# 介面語言（0.3.4）：設計

- 狀態：使用者在 2026-12-13 對第 2 節的 7 題回覆「全照建議」。
- 來由：使用者要求網頁介面支援繁體中文、英文、日文、韓文。只翻介面；資料照 SQLite 存的內容顯示。
- 工程決策：E65。

## 1. 現況

- **固定文字**：都寫死成繁體中文，分散在 `index.html` 與 12 個 JS 模組，約 270 行。
- **介面語言選單**：0.3.2 已經放在左下角與設定視窗，但只有「繁體中文」一個選項，設定視窗註明「目前只有繁體中文」（frontendspec 13.3、13.4）。
- **錯誤訊息**：直接顯示服務回應的 `error.message`，是中文。
- **字型**：`--font` 以繁體中文字型為主（Microsoft JhengHei UI、PingFang TC、Noto Sans TC）。
- **深淺色**：`theme.js` 在 `<head>` 裡先決定、記在 localStorage（`hands.theme`），畫面畫出來之前就套用。語言照這個做法。

## 2. 決定

| 題 | 決定 |
|---|---|
| Q1 版本 | 0.3.4，0.3.3 完成之後做 |
| Q2 範圍 | 網頁上的固定文字全部翻譯：標籤、按鈕、提示、說明視窗、錯誤訊息、分頁標題、`aria-label` |
| Q3 內建領域 | 7 個內建領域的名稱在程式裡翻譯（見 6.4） |
| Q4 錯誤訊息 | 前端依錯誤代碼對應各語言的訊息 |
| Q5 預設語言 | 跟隨瀏覽器的語言；使用者選過之後，記在這個瀏覽器，和深淺色一樣 |
| Q6 選單 | 每種語言用它自己的名稱：繁體中文、English、日本語、한국어 |
| Q7 翻譯 | 英文、日文、韓文由 Claude 翻譯，附用語對照表（第 7 節） |

## 3. 範圍

翻譯：

- `index.html` 的固定文字、`placeholder`、`aria-label` 與提示；
- JS 產生的固定文字：清單與詳情的標籤、狀態、數量、空白提示、複製的提示、分頁標題；
- 說明視窗、設定視窗、帳號面板、左下角；
- 錯誤訊息（依代碼，見 6.5）；
- 已沉澱的對話裡，可以複製的 prompt（見 6.6）。

不翻譯，照原樣顯示：

- 成果的內容：標題、摘要、全文、適用情境、關鍵字、建議 prompt、修改原因；
- 來源的對話標題、處理結果的 `coverage` 與 `note`、專案名稱與路徑、session ID、版本號；
- 使用者自己建立的領域名稱，以及改過名稱的內建領域（見 6.4）；
- CLI、skills、API 回應的文字。它們不屬於網頁介面。

## 4. 語言的決定與記錄（`lang.js`）

新增 `lang.js`：一般 script，和 `theme.js` 一樣放在 `<head>`、樣式表之前，畫面畫出來之前就決定語言。

- **支援的語言**：`zh-Hant`、`en`、`ja`、`ko`。
- **選擇**：記在 localStorage 的 `hands.lang`。沒有值，或值不是支援的語言時，跟隨瀏覽器。
- **跟隨瀏覽器**：依序看 `navigator.languages`（沒有時看 `navigator.language`），第一個對得上的就用：
  - `zh` 開頭的都用繁體中文，包括簡體中文；
  - `en`、`ja`、`ko` 開頭的用對應的語言；
  - 都對不上時用英文。
- **套用**：
  - 把 `<html lang>` 設成決定的語言；
  - 不是繁體中文時，在 `<html>` 加 `data-i18n-pending`。樣式表在這段期間隱藏頁面，等 `main.js` 換好文字再移除，不會先閃一下中文。
  - 隱藏最多 2 秒：腳本失敗時，2 秒後照樣顯示（中文）。
- **介面**：`window.handsLang`，有 `supported`、`choice()`、`resolved()`、`set(code)`，和 `window.handsTheme` 的寫法相同。
- **切換**：選單改了就寫入 localStorage，重新載入這一頁。網址的 `#` 不變，所以選取的成果或對話還在。從設定視窗切換時，載入後再打開設定視窗。
- **其他分頁**：不自動切換，下次載入時才換。重新載入會打斷正在看的分頁。
- **localStorage 不能用時**：選擇只在這一頁有效，重新載入後回到跟隨瀏覽器。

## 5. 翻譯（`i18n.js`、`messages.js`）

- **`messages.js`**：所有文字，每個鍵並列四種語言，例如：

  ```js
  "nav.home": { "zh-Hant": "成果庫", en: "Library", ja: "ライブラリ", ko: "라이브러리" },
  ```

  並列的寫法，少翻一種語言一眼就看得出來，測試也容易檢查。
- **`i18n.js`**：
  - `language()`：目前的語言，來自 `window.handsLang`；沒有時（例如 Node 測試）是繁體中文。
  - `t(key, params)`：找目前語言的文字，沒有時退回繁體中文，再沒有時回傳鍵名。
  - 參數寫成 `{name}`。
  - 數量：文字可以是 `{ one, other }`，用 `Intl.PluralRules` 選。只有英文用得到 `one`；中、日、韓文只有 `other`。
  - `applyStatic(root)`：把 `data-i18n`（文字）與 `data-i18n-attr`（屬性，例如 `aria-label:search.label`）換成目前的語言，最後移除 `data-i18n-pending`。
- **鍵名**：依區域分組，例如 `nav.*`、`list.*`、`detail.*`、`session.*`、`sync.*`、`settings.*`、`help.*`、`error.*`。
- **模組名稱**：測試要求模組名稱只用小寫英文字母，`i18n` 有數字，所以放寬成小寫英文字母開頭、後面可以有數字。

## 6. 各部分怎麼翻

### 6.1 靜態頁面

- `index.html` 保留繁體中文，作為原文與腳本失敗時的退路。
- 要翻的元素加 `data-i18n` 或 `data-i18n-attr`。和圖示混在一起的文字，先包一層 `<span>`。
- 說明視窗快捷鍵那一列（「Ctrl K（Mac 是 ⌘ K）」）拆成前後兩段文字與 `<kbd>`，不用 `innerHTML`。

### 6.2 常數與文字函式

- `labels.js` 的 `label`、`short` 改成 getter，每次讀取時呼叫 `t()`。呼叫的地方不用改。
- `text.js`、`dom.js` 等函式裡的文字改用 `t()`。
- 標點跟著語言：列舉的分隔（中文、日文「、」，英文、韓文「, 」）、括號（中文、日文全形）、說明裡分句的「；」。

### 6.3 時間與數字

- 時間照舊顯示成 `2026-12-13 15:43`，各語言相同，不會看錯。
- 數字不加千分位，容量照舊用 `1.1 MB`。

### 6.4 內建領域

- 7 個內建領域（`schema.INITIAL_DOMAINS`）依代碼翻譯：engineering、research、product、market、business、management、operations。
- 只在名稱還是預設的中文名稱時翻譯。使用者改過名稱，就照存的名稱顯示。
- 繁體中文照存的名稱顯示。
- 使用者自己建立的領域照存的名稱顯示。
- 「未指定」與「（已停用）」是介面文字，照常翻譯。

### 6.5 錯誤訊息

- 依 API 的 `error.code` 對應：`invalid_input`、`not_found`、`busy`、`incompatible_database`、`internal_error` 等。
- 繁體中文：照舊顯示服務的訊息，比較具體。服務沒有回訊息時，才用對應的文字。
- 其他語言：用對應的文字。代碼不認得時，顯示通用訊息並附上代碼與 HTTP 狀態。
- 連不上服務時，各語言都有自己的訊息（請執行 `hands ui`，再重新整理）。

### 6.6 已沉澱的對話的 prompt

- prompt 跟著介面語言。
- 繁體中文的 prompt 不變。
- 英、日、韓文的 prompt 寫明 skill 名稱 `hands-batch-distill`。skills 是中文寫的，寫明名稱，Claude Code 比較不會選錯 skill。
- 依成果來源推定的對話，照 0.3.3 審查後的規則，改成重新沉澱整段對話。

### 6.7 字型

- `html:lang(ja)` 的 `--font` 改以日文字型為主（Yu Gothic UI、Meiryo、Hiragino Sans、Noto Sans JP）。
- `html:lang(ko)` 改以韓文字型為主（Malgun Gothic、Apple SD Gothic Neo、Noto Sans KR）。
- 英文沿用原本的字型：Segoe UI 在前，中文資料由後面的繁體中文字型顯示。
- 實作時的調整：資料不跟著換字型。日文、韓文的字型會把中文的資料畫成日文、韓文的字形，標點的位置也不同，缺字時還會混進別的字型。
  - 成果與對話的內容一律用 `--font-data`，也就是繁體中文介面的字型；日文、韓文的字型只給介面用。
  - 程式碼與路徑先用等寬字型，缺的字再用 `--font-data`。等寬字型的清單不含泛用的 `monospace`（`--mono-latin`）：日文、韓文的頁面上，`monospace` 會先對到有漢字的字型，後面的字型就用不到了。

### 6.8 版面

- 英文通常比中文長。窄畫面的頂部、側欄、類型數字、按鈕都要在四種語言實測，不能擠出框或蓋住別的東西。
- 放不下時照現有的做法省略成「…」，滑鼠移上去看全文（`title`）。
- 實作時的調整（瀏覽器實測發現）：
  - **頂部**：放不下時只留同步的圖示，狀態文字移到提示框（`header.js` 的 `fitTopbar`）。寬度改變與同步狀態更新時都重新檢查。0.3.3 的繁體中文接 GitHub 遠端時，600px 與 900px 就會放不下，一併修正。
  - **左下角**：非中文時，三個按鈕改成兩列：深淺色一列，設定與說明一列。
  - **副標題**：英、日、韓文縮短，並加上 `title`。
  - **側欄**：清單的欄寬固定成側欄的寬度。原本的欄寬會被最長的標籤撐寬，英文、日文的數字被擠出側欄。英、日、韓文的標籤改成 16px、最多兩行（`line-clamp`），再放不下才省略成「…」，並加上 `title`。
  - **換行**：日文介面照詞組換行（`word-break: auto-phrase`），韓文不在字中間換行（`keep-all`），放不下的長字照樣斷開（`overflow-wrap: break-word`）。設在 `:root:lang(ja)`、`:root:lang(ko)`；資料的元素改回 `word-break: normal`。
  - **資訊卡的標籤**：各列用 `subgrid` 共用卡片的欄，標籤欄是 `minmax(112px, max-content)`。原本每列固定 112px，日文的「おすすめプロンプト」從字中間斷開。不支援 `subgrid` 的瀏覽器沿用 112px。
  - **搜尋框**：提示文字放不下時以「…」結尾（`text-overflow: ellipsis`）。

## 7. 用語對照表

| 繁體中文 | English | 日本語 | 한국어 |
|---|---|---|---|
| 成果 | memory | ナレッジ | 지식 |
| 成果庫 | Library | ライブラリ | 라이브러리 |
| 沉澱 | distill | ナレッジ化 | 지식화 |
| 已沉澱的對話 | Distilled conversations | ナレッジ化した会話 | 지식화한 대화 |
| 沉澱紀錄 | Distill log | ナレッジ化の記録 | 지식화 기록 |
| 單次沉澱 | Single distill | 個別ナレッジ化 | 개별 지식화 |
| 批次沉澱 | Batch distill | 一括ナレッジ化 | 일괄 지식화 |
| 依成果來源推定 | Inferred from memory sources | ナレッジの出典から推定 | 지식 출처로 추정 |
| 對話 | conversation | 会話 | 대화 |
| 經驗 | Experience | 経験 | 경험 |
| 偏好與習慣 | Preferences & habits | 好みと習慣 | 선호와 습관 |
| 規範與標準 | Rules & standards | 規範と基準 | 규칙과 표준 |
| 流程 | Procedure | 手順 | 절차 |
| 領域 | Domain | 分野 | 분야 |
| 建議 prompt | Suggested prompt | おすすめプロンプト | 추천 프롬프트 |
| 適用情境 | When it applies | 適用場面 | 적용 상황 |
| 依據 | Basis | 根拠 | 근거 |
| 實際觀察 | Observed | 実際の観察 | 실제 관찰 |
| 使用者要求 | User directive | ユーザーの指示 | 사용자 지시 |
| AI 推論 | AI inference | AI の推論 | AI 추론 |
| 未驗證／已驗證／有爭議 | Unverified / Verified / Disputed | 未検証／検証済み／異議あり | 미검증 / 검증됨 / 이의 있음 |
| 啟用／停用 | Active / Disabled | 有効／無効 | 활성 / 비활성 |
| 來源 | Sources | 出典 | 출처 |
| 歷史 | History | 履歴 | 기록 |
| 同步 | sync | 同期 | 동기화 |
| 資料專案 | data project | データプロジェクト | 데이터 프로젝트 |
| 工作目錄 | working directory | 作業ディレクトリ | 작업 디렉터리 |
| 有新訊息 | New messages | 新しいメッセージあり | 새 메시지 있음 |
| 紀錄檔 | transcript file | 記録ファイル | 기록 파일 |
| 快照 | snapshot | スナップショット | 스냅샷 |
| 遠端 | remote | リモート | 원격 저장소 |
| 推送 | push | プッシュ | 푸시 |

- 英文的「memory」和 API、skills 的英文說明一致。日文與韓文改用「ナレッジ」「지식」：直譯成「メモリ」「메모리」容易被看成記憶體。
- hands、Neuron Hands、Claude Code、GitHub、session ID、prompt 不翻。
- 語氣：日文的句子用です・ます；韓文的句子用 -합니다，請使用者做的事用 -세요。標籤、選項與狀態都用名詞片語（例如日文「判断不可」，不寫成「判断できません」）。
- 標點跟著語言：英文與韓文用半形標點，括號前空一格；日文用「、」「。」與全形括號，和繁體中文一樣不空格。

## 8. 不做

- 不翻譯資料，也不偵測資料的語言。
- CLI、skills、API 的訊息維持中文。
- 不支援簡體中文與由右至左的語言。
- 切換語言不即時重畫，改成重新載入；其他分頁不跟著切換。
- 設定視窗不加「跟隨瀏覽器」的選項。要回到跟隨瀏覽器，清掉這個網站的資料即可。

## 9. 測試與驗收

- **Node 測試**：
  - `lang.js`：瀏覽器語言的對應、記住的選擇、localStorage 不能用、`data-i18n-pending`；
  - `i18n.js`：每個鍵四種語言都有、不是空字串、參數相同；數量的單複數；退回繁體中文；
  - `text.js` 等文字函式：用英、日、韓文各跑一次。
- **pytest**：
  - 頁面用到的 `data-i18n` 鍵、JS 裡 `t("…")` 的鍵，都在 `messages.js` 裡；`messages.js` 沒有用不到的鍵；
  - 除了 `messages.js`，其他模組的字串都沒有中、日、韓文字（程式的註解與給開發者的 `throw new Error` 不算）。
  - 資源清單加上 `lang.js`、`i18n.js`、`messages.js`。
- **瀏覽器實測**（隔離環境的示意資料）：
  - 四種語言，寬版與窄版，深淺色；
  - 頂部在 320–1200px 的各種寬度都不擠出框；
  - 切換語言後重新載入、選取還在；從設定視窗切換，設定視窗會再打開；
  - 每種語言截圖給使用者驗收。
- skills 沒有改，不需要宿主驗收。英、日、韓文的 prompt 在 Claude Code 裡有沒有選對 skill，沒有實測，標明未驗證。

## 10. 開發中加的要求

使用者在開發期間（2026-12-13）另外要求三項，畫面的規格見 [frontendspec](frontendspec.md) 15.5–15.7：

- **側欄寬度可以拖拉**：寬版三欄才有，248–400px（最窄就是預設寬度），按兩下回到預設，鍵盤也能調。寬度記在 localStorage 的 `hands.sidebar`，由 `<head>` 裡的一般 script `layout.js` 在畫面畫出來前套用，和 `theme.js`、`lang.js` 一樣。
- **標題旁的工具版本**：「Neuron Hands v2」旁邊顯示 `GET /v1/about` 的版本，讀不到時不顯示，未滿 900px 收起。
- **已沉澱的對話移到「成果庫」下面**：原本在側欄最下面，領域多時要捲才看得到。
- 測試：Node 測試 `layout.js`（預設、範圍、記住、localStorage 不能用、其他分頁）；pytest 檢查頁面上的元素與樣式；在 headless Chrome 用真的滑鼠與鍵盤事件實測拖拉。
