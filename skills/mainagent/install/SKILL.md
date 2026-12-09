---
name: hands-install
description: hands 安裝維護（主 Agent）：檢查 hands 狀態、更新 hands 工具與 skills、處理服務或快照同步問題（待補推、認證、遠端分歧）。使用者說「檢查 hands 狀態」「更新 hands」「hands 同步失敗」「hands 服務沒反應」時使用。第一次安裝請依工具專案的 INSTALL.md。Use when the user asks to check, update or troubleshoot hands.
---

# hands 安裝維護：狀態、更新、疑難排解

使用共用的管理 CLI。不要啟用開機自啟或任何定時任務，不要強制推送，不要刪除或覆蓋使用者資料。

- CLI：`{{HANDS_CLI}}`
- 工具專案：`{{TOOL_DIR}}`
- HANDS_HOME：`{{HANDS_HOME}}`

## 查看狀態

```bash
{{HANDS_CLI}} status
```

會顯示工作庫（成果筆數、資料版本）、服務、快照同步狀態與資料專案位置。需要細節時加 `--json`。

## 更新工具與 skills

1. 確認工具專案工作樹乾淨：`git -C "{{TOOL_DIR}}" status --porcelain`。有未提交變更就不要更新，告訴使用者。
2. 取得最新版：`git -C "{{TOOL_DIR}}" pull --ff-only`。
3. 重跑安裝：`python "{{TOOL_DIR}}/scripts/bootstrap.py" --home "{{HANDS_HOME}}"`（找不到 python 時試 `py -3`）。
4. 轉述安裝回報：既有資料與設定會保留；使用者修改過的 skills 不會被覆蓋（新版另存於 `{{HANDS_HOME}}/state/skill-updates/`，請使用者自行比對）；資料結構需要升級時會先備份。
5. 提醒：更新後的 skills 在新的對話中才會載入。

## 快照同步問題

先執行 `{{HANDS_CLI}} sync`（立即安排同步並等待結果），再依 `last_error_code` 處理：

| 代碼 | 意義與處理 |
|---|---|
| `offline` | 連不到遠端。本機成果已保存，服務會自動退避補推；網路恢復後再執行 `hands sync`。 |
| `auth` | 遠端拒絕認證。請使用者在終端機確認資料專案的 Git 認證（例如 `git -C <資料專案> push` 能否成功），Agent 不代為輸入帳密。 |
| `remote_missing` | 找不到遠端倉庫：檢查 `{{HANDS_HOME}}/config.json` 的 `memory_remote` 與資料專案的 origin。 |
| `remote_diverged` | 遠端有本機沒有的提交（可能另一台電腦寫入）。第一階段只支援單機寫入，不強制推送、不自動合併；說明情況並請使用者決定如何處理。 |

本機保存成功與遠端同步是兩件事：回報時分開說明。

## 服務問題

- 狀態：`{{HANDS_CLI}} service status`；平常不需要手動啟動，任何 hands 指令都會按需啟動。
- 停止：`{{HANDS_CLI}} service stop`（無回應時加 `--force`；未完成的同步會在下次啟動時補做）。
- 記錄：`{{HANDS_HOME}}/logs/service.log`、`{{HANDS_HOME}}/logs/service-stderr.log`。
