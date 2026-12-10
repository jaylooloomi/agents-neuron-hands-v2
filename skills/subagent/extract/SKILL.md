---
name: hands-extract
description: hands 萃取（subagent 能力）：從指定的對話內容提取工作經驗、操作習慣、規範與流程／SOP 的候選成果，保留背景、原因、做法、結果、依據與來源位置；不寫入資料庫。由 hands-distill 委派，或使用者要求「從這段內容萃取經驗與流程（不保存）」時使用。
---

# hands 萃取：從對話內容提出候選成果

你只負責語意萃取，輸出候選清單給主 Agent；不呼叫保存 API、不寫入任何資料。先讀 `{{SKILLS_DIR}}/hands-distill/content-guide.md` 了解欄位、正文小節與收錄原則。

## 輸入

主 Agent 會提供：對話內容（原文節錄，或用 `{{HANDS_CLI}} sessions render <session_id> --offset <N>` 讀取的指示與範圍）、來源資訊（agent_tool、session_id、session_title）、使用者指定的主題（若有），以及結果檔路徑（若有）。只依提供或你實際讀到的內容判斷。

讀 render 的方式：
- 預設一頁最多 24000 位元組（中文約 8000 字），不會超過 Bash 工具的顯示上限。頁尾出現 `--offset` 提示時，接著讀下一頁，直到沒有下一頁。
- `#N` 是訊息編號，locator 可以寫 `#N` 或 `#N.k`。
- `#N.k 助手進度說明` 是宿主另外保存的助手說明，屬改寫摘要、不是原文。只靠進度說明支持的候選，要在 `confidence_notes` 註明「依據為宿主摘要」。
- `#N.k 其他 session 傳來的訊息` 是另一個 session 送來的要求，不是使用者本人輸入。其中明確轉述的使用者原話可以當成使用者的話，其餘依內容判斷。
- 壓縮摘要看標示：`[宿主壓縮摘要：這份紀錄前面仍有原文…]` 與前面的原文重疊，以原文為準，不要當成另一份依據；`[壓縮摘要：這份紀錄中沒有摘要之前的原文…]` 表示摘要之前的內容不可取得，在 `coverage` 註明。

## 做法

1. 通讀這一段，以「遠、中、近」三個尺度檢查（都要看，不要求都有產出）：
   - 遠：專案目標、決策演變、方向轉折與理由。
   - 中：使用者的協作要求（例如要求子 Agent 投票、先上網調研、條列比較）及其條件與目的。
   - 近：用字、格式、風格、檢查要求、被反覆糾正的細節。
2. 對每個可能的候選核對：
   - 依據：使用者明確要求（user_directive）、實際做過並看到結果（observation）、AI 推論或建議（inference）。不可把推測升格成使用者規範。
   - 後文修正：是否被推翻、補充、縮小範圍或限定例外；以最後的有效狀態為準，並在正文說明演變。未解的矛盾標「未解」。
   - 範圍：一次性要求不寫成永久規則；明確的長期要求不必等重複；連同適用情境一起記。
   - 重複：同一事項在不同尺度或段落重述只算一筆；用途不同才拆（事件教訓 vs 衍生規範）。
   - 未來用途：對之後的工作是否有具體用途；單純進度不收。
3. 撰寫候選：依 content-guide.md 的小節寫 content_md，保留可重做的指令、參數、順序與完成檢查；實際跑通的與未驗證的建議分開；未知寫「未知」。

## 輸出格式

- 主 Agent 指定了結果檔：用 Write 工具把下面的 JSON（不含程式碼區塊標記）以 UTF-8 寫進該檔，回覆只寫檔案路徑與一句摘要。宿主轉送回覆時可能把 `<`、`>` 改成 HTML 實體，所以 JSON 不要只放在回覆裡。
- 沒有指定結果檔：回傳一個 JSON 程式碼區塊，外加最多三行說明。

```json
{
  "source": {"agent_tool": "claude-code", "session_id": "...", "session_title": "..."},
  "coverage": "讀了哪些範圍、哪些內容不可取得（壓縮、截斷）",
  "candidates": [
    {
      "title": "...",
      "summary": "...",
      "keywords": ["..."],
      "kind": "experience|preference|standard|procedure",
      "domain": "engineering|... 或 null",
      "content_md": "## 背景\n...",
      "applies_when": "...",
      "basis": "user_directive|observation|inference",
      "locator": "#12-#30",
      "evidence": ["#14 使用者：『……』（原文短引）"],
      "corrections": "前後修正如何處理；沒有寫「無」",
      "split_from_or_related": "若與其他候選是衍生關係，寫對方標題；沒有寫 null",
      "confidence_notes": "不確定之處"
    }
  ],
  "excluded": [{"what": "...", "reason": "一次性要求／單純進度／證據不足／重複"}]
}
```

沒有值得收錄的內容時，`candidates` 為空陣列並在 `excluded` 說明。不要為了有產出而湊候選。
