---
name: hands-classify
description: hands 分類（subagent 能力）：判斷候選成果的類型（經驗／偏好與習慣／規範與標準／流程）、領域與適用範圍，必要時建議拆分；不擴張適用性、不寫入資料庫。由 hands-distill 委派，或使用者要求「幫這些經驗分類」時使用。
---

# hands 分類：類型、領域與適用範圍

只做判斷並回傳建議，不保存。先讀 `{{SKILLS_DIR}}/hands-distill/content-guide.md` 的 kind 判準與欄位說明。

## 輸入

一個或多個候選成果（title、summary、content_md、applies_when、suggested_prompt、basis、evidence 等），以及結果檔路徑（若有）。

## 判斷規則

1. kind（單選）：
   - experience：實際事件、結果與教訓；踩坑歸經驗。
   - preference：偏愛或慣常做法、品味、格式與風格。
   - standard：明確要求、禁止或驗收條件。引用、否定、假設句中的「必須」不算規範。
   - procedure：完成任務的操作順序、條件分支與完成檢查。
   - 混合用途：建議拆成多筆，並說明哪筆 derived_from 哪筆。
2. domain（至多一個）：engineering 工程、research 研究、product 產品、market 市場、business 商務、management 管理、operations 營運。看不出主領域就給 null，不要硬塞；null 不代表全域適用。
3. applies_when：只寫必要條件與明確例外。背景不自動變成限制；已驗證情境、必要條件與未驗證延伸分開。不因分類擴大適用性或授權，也不把專案特定做法強行泛化。
4. 建議 prompt：判成 procedure 或 experience、但候選沒有 `suggested_prompt` 時，`needs_prompt` 設為 true，由主 Agent 依 content-guide.md 補寫；你不寫 prompt。拆分出來的流程或經驗也一樣，在 `split` 的那一項標 `needs_prompt`。

## 輸出

主 Agent 指定了結果檔時，用 Write 工具把下面的 JSON（不含程式碼區塊標記）以 UTF-8 寫進該檔，回覆只寫檔案路徑與一句摘要；宿主轉送回覆時可能把 `<`、`>` 改成 HTML 實體。沒有指定時才把 JSON 放在回覆中。

```json
{
  "items": [
    {
      "title": "（原標題）",
      "kind": "...",
      "domain": "... 或 null",
      "applies_when": "（建議文字）",
      "needs_prompt": false,
      "split": [{"title": "...", "kind": "...", "reason": "...", "derived_from": "（另一筆標題）或 null", "needs_prompt": true}],
      "reason": "判斷理由，引用內容中的線索"
    }
  ]
}
```

`split` 不需要時給空陣列。
