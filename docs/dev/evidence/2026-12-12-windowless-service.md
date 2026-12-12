# 服務在 Windows 背景執行時跳出主控台視窗（PR #4，2026-12-12）

使用者回報：開發期間一直跳出一個空白的黑色主控台視窗，標題是開發 repo 的 `.venv\Scripts\python.exe` 路徑。

## 原因

- hands 服務由 `service ensure` 在背景啟動。0.2.4 用目前的直譯器（`sys.executable`）加上 `DETACHED_PROCESS` 啟動它。
- venv 裡的 `python.exe` 只是轉介程式，會再啟動真正的直譯器。轉介程式用 `DETACHED_PROCESS` 啟動時自己沒有主控台，直譯器就會被配到一個新的主控台，跳出視窗。
  - 視窗標題是 venv 的 `python.exe` 路徑。
  - 服務運行多久，視窗就開多久；關掉視窗會停止服務。
- 全套測試每跑一次都會啟動服務好幾次（`service ensure` 相關測試），所以開發期間視窗一直出現。

## 實測

在開發 repo 的 venv 用兩種旗標各啟動一次 venv 的 `python.exe`，由子程序記錄自己的主控台狀態：

| 啟動旗標 | 主控台 | 視窗 |
|---|---|---|
| `DETACHED_PROCESS`（0.2.4 的做法） | 新配的主控台，只有直譯器自己（1 個程序） | 有，看得見，標題是 venv 的 `python.exe` 路徑 |
| `CREATE_NO_WINDOW` | 轉介程式與直譯器共用一個主控台（2 個程序） | 沒有 |

由開發工具（Claude Code 的 Bash 工具）啟動的程序本身有主控台、但沒有視窗。測試中直接啟動的子程序沿用這個主控台，所以不會跳出視窗，只有背景服務會。

## 修正（PR #4，main `2912ece`）

- 服務改用同目錄的 `pythonw.exe` 啟動。`pythonw.exe` 不需要主控台，所以不會有視窗；沒有 `pythonw.exe` 時維持原樣。
- 呼叫 git 時加上 `CREATE_NO_WINDOW`：沒有主控台的服務呼叫 git 時，也不會閃出視窗。
- PR #4 沒有附測試。功能分支併入 main 後（`5bdfaf5`），補上回歸測試 `tests/test_windowless_service.py` 5 項：
  - `pythonw.exe` 的選擇規則；
  - 啟動參數；
  - git 的旗標；
  - 實際啟動服務，確認服務程序是 `pythonw.exe`。

## 正式環境（2026-12-12 19:58 查核）

- **服務**：版本 0.2.4，以 `pythonw.exe` 執行。查核當下沒有任何可見的主控台視窗。
- **安裝時間**：正式環境在 19:48 重新安裝。當時工具專案仍在 PR #1 的版本，視窗修正還在工作目錄、尚未提交；之後才在 19:49 提交、合併 PR #4，並 pull 到 main。
- **skills 仍是 PR #1 的文字**：安裝程式在 19:48 依當時的原稿比對 skills，全部沿用。因此 hands-batch-distill 仍是舊的頁長說明（「一頁 25000 字」）。實際翻頁依頁尾提示，不影響運作；下次用 hands-install 更新就會換新。
