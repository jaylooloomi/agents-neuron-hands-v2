# hands 安裝指引（給代為安裝的 Agent）

使用者在 Claude App 的 Code 分頁說一句話即可安裝，例如：

> 請依照 https://github.com/jaylooloomi/agents-neuron-hands-v2 的 INSTALL.md 幫我安裝 hands。

你（Agent）依下列步驟執行，並把安裝回報完整轉述給使用者。重跑同樣步驟即為更新：既有資料、設定與使用者修改過的 skills 都會保留。

## 原則

- 工具專案（hands）與資料專案（hands-memory）分開；私人成果不放進工具專案。
- 已有本機資料專案就沿用，不覆蓋、不清空；沒有才由安裝程序 clone 指定遠端。
- 遇到無法辨識的目錄、不相容的資料庫或使用者修改過的檔案：照實回報安裝程序的訊息，不要自行刪除、移動或強制覆蓋。
- 不要啟用開機自啟或任何定時任務；服務由 CLI 在使用時自動啟動。

## 步驟

1. 決定專案根目錄：Windows 有 D: 槽時用 `D:/git`，否則用 `~/hands/projects`（使用者另有指定就照指定）。
2. 取得工具專案：
   - `<根目錄>/agents-neuron-hands-v2` 已存在且是 Git checkout：工作樹乾淨時執行 `git -C <路徑> pull --ff-only` 更新；有未提交變更就不要動它，直接用目前內容並告訴使用者。
   - 不存在：`git clone https://github.com/jaylooloomi/agents-neuron-hands-v2.git <根目錄>/agents-neuron-hands-v2`。無權存取就如實回報並停止。
3. 找到 Python 3.11 以上（`python --version`、Windows 也可試 `py -3 --version`）。沒有就請使用者先安裝 Python，停止。
4. 執行安裝進入點：

   ```bash
   python <根目錄>/agents-neuron-hands-v2/scripts/bootstrap.py
   ```

   它會建立 `~/.hands/runtime` 執行環境、安裝相依套件，再執行 `hands install`：設定 `~/.hands/config.json`、連接或 clone 資料專案（`<根目錄>/agents-neuron-hands-memory-v2`）、建立或還原 `~/.hands/data/hands.sqlite`、安裝 skills 到 `~/.claude/skills/hands-*`、在背景啟動服務並做健康檢查與唯讀查詢。

   可用參數（傳給 hands install）：`--projects-root`、`--memory-dir`、`--memory-remote`、`--skills-dir`。
5. 把輸出的安裝回報轉述給使用者：每一項 ✓／!／✗ 的結果、各位置，以及回報最後的範例 prompt。提醒使用者：新安裝的 skills 要在新的對話中才會載入。
6. 結束碼不是 0 時，回報 ✗ 項目的原文訊息與建議的下一步，不要宣稱安裝成功。

## 安裝完成的驗收（S01）

1. 工具與資料兩個專案的位置、倉庫對應及本機設定正確。
2. Python 執行環境、相依套件與工具 skills 可用。
3. SQLite 尚未初始化則建立；既有資料庫可正常開啟，資料不被清空或覆蓋。
4. CLI 能按需啟動服務，健康檢查與唯讀查詢成功；已有服務則沿用。

安裝不會寫入測試經驗。實際沉澱與查詢請用安裝回報中的範例 prompt。

## 之後的維護

- 狀態：`~/.hands/runtime/Scripts/hands.exe status`（macOS／Linux 為 `~/.hands/runtime/bin/hands status`）
- 立即同步：`hands sync`；服務：`hands service status|stop`
- 更新：重做上面步驟 2–5。
