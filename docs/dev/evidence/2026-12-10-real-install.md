# 正式環境安裝（2026-12-10）

宿主驗收通過、PR #1 合併（merge commit `bfa8d20`）後，照 [INSTALL.md](../../../INSTALL.md) 安裝到使用者的實際環境。執行者是開發 session，步驟與使用者請 Agent 代為安裝時相同。

## 步驟

| INSTALL.md 步驟 | 實際執行 | 結果 |
|---|---|---|
| 1 專案根目錄 | Windows 有 D: 槽，所以用 `D:/git` | — |
| 2 取得工具專案 | `D:/git/agents-neuron-hands-v2` 不存在，從 GitHub clone | main 在 `bfa8d20` |
| 3 Python | `python --version` | Python 3.14.2 |
| 4 安裝進入點 | `python D:/git/agents-neuron-hands-v2/scripts/bootstrap.py` | 結束碼 0；安裝回報九項都是 ✓ |

安裝回報（工具版本 0.2.4）：

- 本機運作目錄、本機設定：新建 `~/.hands`、`~/.hands/config.json`。
- Python 執行環境與相依套件：Python 3.14.2、fastapi 0.166.0、uvicorn 0.56.0、git 2.52.0。
- 資料專案：從私有遠端 `agents-neuron-hands-memory-v2` clone 到 `D:/git/agents-neuron-hands-memory-v2`。遠端原本是空的，安裝程序補上資料專案說明檔並建立本機提交，首次同步時推送。
- SQLite 工作庫：本機與資料專案都沒有既有資料，新建工作庫。
- 工具 skills：新安裝 9 個 `hands-*` 到 `~/.claude/skills`。
- 本機服務：在背景啟動 `http://127.0.0.1:48731`；健康檢查與唯讀查詢成功（啟用中的成果 0 筆）。
- 快照同步：已同步，資料版本 0，遠端提交 `6eabc91`。
- 回報最後附上 S02 的兩段範例 prompt，並提醒新安裝的 skills 要開新對話才會載入。

## 開發 session 核對

- **私有資料遠端**：
  - main 有兩個提交：`cd0a7a4`（初始化資料專案結構）、`6eabc91`（快照「資料版本 0」）。
  - 檔案只有 `.gitattributes`、`.gitignore`、`README.md`、`snapshots/hands.sqlite`、`snapshots/manifest.json`。
  - manifest：成果 0 筆、領域 7 筆、schema 2、工具 0.2.4。
  - 沒有工具程式，也沒有測試資料。
- **本機設定**：`~/.hands/config.json` 的資料專案、遠端、skills 目錄與工具目錄都是絕對路徑。
- **`hands status`**：0.2.4；成果 0 筆、資料版本 0；服務運行中；同步 `synced`。
- **skills**：
  - `~/.claude/skills/` 新增 9 個 `hands-*`，沒有殘留佔位字。
  - CLI 指向 `~/.hands/runtime`，skill 之間互相引用用絕對路徑，沒有驗收環境的路徑。
  - 安裝後，開發 session 的可用 skills 清單也出現這 9 個 skills。
- **沒有排程或開機自啟**：Windows 工作排程器沒有 hands 相關工作，啟動資料夾也沒有 hands 項目。服務是安裝時按需啟動的背景程序。
- **與驗收環境分開**：驗收用的隔離 HANDS_HOME 與 bare 遠端留在開發 session 的 scratchpad，服務已關閉。測試成果沒有進入正式工作庫或私有遠端。

## S01 驗收對照

| INSTALL.md 的驗收項目 | 結果 |
|---|---|
| 1 工具與資料兩個專案的位置、倉庫對應與本機設定正確 | ✓ |
| 2 Python 執行環境、相依套件與工具 skills 可用 | ✓ |
| 3 SQLite 尚未初始化則建立；既有資料不被清空或覆蓋 | ✓ 新建（沒有既有資料） |
| 4 CLI 能按需啟動服務，健康檢查與唯讀查詢成功 | ✓ |

安裝沒有寫入任何測試經驗。實際沉澱從使用者第一次使用 hands skills 開始。
