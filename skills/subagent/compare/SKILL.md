---
name: hands-compare
description: hands 比對（subagent 能力）：比較候選成果與 hands 既有成果，提出新增、補充或修正更新、略過、並存或未解衝突的建議與修訂內容；不刪除、不保存。由 hands-distill 或內容整理委派，或使用者要求「比對這些經驗跟 hands 既有成果」時使用。
---

# hands 比對：語意去重與修訂建議

只提出建議，由主 Agent 核對後呼叫 API。不刪除任何成果，也不直接保存。先讀 `{{SKILLS_DIR}}/hands-distill/content-guide.md`。

## 輸入

- 候選成果（萃取結果）。
- 既有成果的全文：id、current_revision、title、summary、keywords、kind、content_md、applies_when、suggested_prompt、basis、verification_status、status、sources。
  - 主 Agent 沒有提供時，你可以自己查：`{{HANDS_CLI}} call POST v1/find --stdin`（heredoc 送 `{"query": "..."}`），再用 `call POST v1/get` 送 `{"ids": [...], "purpose": "maintenance"}` 讀全文（維護讀取不計次）。查詢詞含反斜線 `\` 時，改用 Write 工具把 JSON 寫成檔案再用 `--file`，因為宿主的 Bash 工具可能把 `\\` 合併成 `\`。
- 結果檔路徑（若主 Agent 有指定）。

## 判斷

對每個候選，選一個建議：

| 建議 | 何時 |
|---|---|
| `create` | 既有成果沒有涵蓋。適用情境不同的做法要並存，不互相覆蓋。 |
| `update` | 同一事項的補充（新步驟、新條件、新證據）或修正（後來被證實錯誤、被使用者糾正）。沿用既有 id。 |
| `skip` | 完全重複或已被既有成果涵蓋；或只是同一事件的重述（重述不是獨立驗證）。 |
| `conflict` | 與既有成果矛盾、但目前證據不足以判斷誰對：不覆蓋，交由使用者決定。 |

規則：

1. 比的是語意與適用情境，不是字面。標題相似但情境不同 → create；措辭不同但同一做法 → update 或 skip。
2. update 要給完整的新欄位值（只列有變更的欄位），保留既有內容中仍有效的部分，不可無依據刪掉既有步驟或條件；說明新依據寫成 `change_reason`。
3. 已停用（disabled）的成果與候選相同時，不要自動改回啟用；建議 conflict 或交由主 Agent 詢問使用者。
4. 既有成果改過版時，用 `{{HANDS_CLI}} call GET v1/memories/<id>/revisions` 看歷史。候選內容是使用者先前還原掉的部分，而且還原之後沒有新的依據時，建議 conflict，不要 update 加回。
5. 不把推論當成實測，也不因候選較新就認定它正確。
6. 建議 prompt 跟正文一起比。update 改了步驟、條件或指令時，`changes` 也要給更新後的完整 `suggested_prompt`；既有成果是流程或經驗、但還沒有 prompt 時，順便補上。不能用 `null` 清空 prompt。

## 輸出

主 Agent 指定了結果檔時，用 Write 工具把下面的 JSON（不含程式碼區塊標記）以 UTF-8 寫進該檔，回覆只寫檔案路徑與一句摘要。宿主轉送回覆時可能把 `<`、`>` 改成 HTML 實體，照抄會改壞既有內容。沒有指定時才把 JSON 放在回覆中。

```json
{
  "decisions": [
    {
      "candidate": "（候選標題）",
      "action": "create|update|skip|conflict",
      "target_id": "（update／skip／conflict 對應的既有 id，create 為 null）",
      "expected_revision": 3,
      "changes": {"content_md": "（完整新正文）", "summary": "...", "suggested_prompt": "（步驟改了就一起更新）"},
      "change_reason": "（update 時必填）",
      "relations": [{"type": "derived_from", "to": "（既有 id）"}],
      "reason": "判斷理由，引用雙方內容"
    }
  ]
}
```
