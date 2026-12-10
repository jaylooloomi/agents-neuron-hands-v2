---
name: hands-organize
description: hands 內容整理（主 Agent）：整理已保存的經驗、習慣、規範與流程（不重新讀對話）：找出重複並整併、補充或修正、標記過時（停用並寫明依據），保留來源與版本，不刪除資料。使用者說「整理 hands 的成果」「合併重複的經驗」「檢查哪些流程過時了」時使用，也可由預先定義的排程觸發。Use when the user asks to organize, deduplicate, merge or review stale hands memories.
---

# hands 內容整理：去重、整併、補充、過時標記

輸入是已保存的成果，不重新讀取對話（那是批次沉澱）。語意判斷由你與 subagent 做，資料變更一律透過 hands API；不刪除任何資料，被取代或過時的成果以「停用＋修改原因」表達。欄位寫法見 `{{SKILLS_DIR}}/hands-distill/content-guide.md`。

## 呼叫 hands（Bash 工具）

| 用途 | 指令與內容 |
|---|---|
| 概覽（含停用數） | `call POST v1/overview`：`{"include_disabled": true}` |
| 逐頁列出成果 | `call POST v1/find`：`{"limit": 50, "offset": 0}`（無 query 時依更新時間排序；加 `kind`／`domain`／`query` 縮小範圍） |
| 找相近成果 | `call POST v1/find`：`{"query": "<某筆的標題或關鍵詞>"}` |
| 讀全文（不計次，含 use_count） | `call POST v1/get`：`{"ids": [...], "purpose": "maintenance"}` |
| 整併成一筆 | `call POST v1/merge`：見下 |
| 補充、修正、停用 | `call PATCH v1/memories/<id>`：`{"request_id", "expected_revision", "changes", "change_reason", "sources"?, "relations"?}`。`sources` 會加進新版的來源；`relations` 例如 `[{"type": "derived_from", "to": "<id>"}]` |

指令格式：
- 查詢用 heredoc：`{{HANDS_CLI}} call POST v1/find --stdin <<'HANDS_JSON'` … `HANDS_JSON`。
- 整併、補充、修正、停用等寫入請求，以及任何含反斜線 `\` 的請求，先用 Write 工具寫成 UTF-8 檔案到 `{{HANDS_TMP}}/`，再用 `--file` 送出，例如 `{{HANDS_CLI}} call POST v1/merge --file "{{HANDS_TMP}}/<request_id>.json"`。原因：宿主的 Bash 工具可能把 `\\` 合併成 `\`。

整併請求（同一交易內新增合併成果、自動建立 derived_from 關聯並沿用原成果的來源、停用被取代的原成果）：

```json
{
  "request_id": "organize-merge-<日期>-01",
  "memory": {"title": "...", "summary": "...", "keywords": ["..."], "kind": "...", "domain": "...", "content_md": "...", "applies_when": "...", "basis": "..."},
  "replaces": [{"id": "<原成果 1>", "expected_revision": 2}, {"id": "<原成果 2>", "expected_revision": 1}],
  "change_reason": "兩筆描述同一做法，整併並保留各自的條件"
}
```

## 步驟

1. 確認範圍：全部啟用中的成果，或使用者指定的類型、領域、主題。先看概覽，成果多時分批處理。
2. 找候選群組：逐頁列出，對每筆用標題／關鍵詞再查一次相近成果，把可能重複、互補或矛盾的放在同一群組。
3. 判斷：讀群組全文；需要時委派 subagent（prompt 第一行：「先用 Read 工具讀取 `{{SKILLS_DIR}}/hands-compare/SKILL.md` 與 `{{SKILLS_DIR}}/hands-distill/content-guide.md`，嚴格依照指示」，並附上群組全文或 get 回應的檔案路徑）。要它把結果寫到你指定的 `{{HANDS_TMP}}/` 結果檔；等完成通知後用 Read 讀檔，不要從回覆文字複製 JSON（細節見 hands-distill 步驟 2）。對每個群組決定：
   - **整併**：描述同一事項 → 寫出合併內容（保留每筆仍有效的步驟、條件與結果，不可丟掉關鍵指令），用 merge。若其中一筆已完整涵蓋其他筆，改為：
     - 必要時先 PATCH 補充那一筆，帶上被涵蓋那筆的 `sources`，並加 `relations: [{"type": "derived_from", "to": "<被涵蓋的 id>"}]`；
     - 再把其他筆 PATCH 為停用，原因寫「已由 <id> 涵蓋」。

     兩筆各有對方沒有的有效內容時，才用 merge 寫成新的一筆。
   - **補充／修正**：PATCH，寫明依據。
   - **過時**：必須有具體依據（被較新的成果取代、使用者表示不再適用、內容所依賴的工具或流程已明確改變）才 PATCH 為停用，原因寫「過時：<依據>」。很久沒使用（use_count 低）只是檢查訊號，不能單獨作為停用理由。
   - **並存**：適用情境不同的做法保留，必要時在 applies_when 補清楚差異。
   - **未解衝突**：證據不足以判斷誰對 → 不修改，列入回報請使用者決定。
4. 每個變更用新的 request_id；`expected_revision` 用剛讀到的版次。遇到 `version_conflict` 就重讀再判斷。
5. 回報：整併（新 id ← 原 id）、補充／修正、停用（含原因）、並存未動、未解衝突、失敗項目；同步狀態用 `{{HANDS_CLI}} call GET v1/sync --param wait=20` 查，本機保存與遠端同步分開說。

## 無人值守（排程觸發）時

只執行依據明確的整併與補充；過時判斷與衝突一律只列入回報、不修改，等使用者確認。整理結果寫成摘要，供使用者之後查看。
