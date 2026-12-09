# 隔離環境端到端驗證（2026-12-10）

## 環境

| 項目 | 值 |
|---|---|
| 系統 | Windows 10 Pro 10.0.19045 |
| Python | 3.14.2（`C:\Python314`） |
| Git | 2.52.0.windows.1 |
| 安裝工具 | uv（bootstrap 偵測到 uv 時採用） |
| 執行 shell | Git Bash，與 Claude Code 在 Windows 上的 Bash 工具相同 |
| 工具版本 | 情境 4 之前為 0.1.0（commit 29dd034），之後為 0.2.0（commit 7e80bb9） |

每個情境都有獨立的目錄組：

- HANDS_HOME；
- projects-root（資料專案 clone 位置）；
- CLAUDE_CONFIG_DIR 與 skills 目錄；
- 本機 bare 遠端。

這些目錄都在 session scratchpad 底下，使用者的 `~/.hands`、`~/.claude` 與正式資料遠端都沒有被讀寫。

安裝一律用文件給的同一個入口：

```bash
python "<tool>/scripts/bootstrap.py" --home <HANDS_HOME> --projects-root <dir> \
  --memory-remote <bare repo> --skills-dir <dir> [--service-port 0]
```

## 情境 1：全新安裝（空的資料遠端）

- 遠端：`git init --bare` 建立的空倉庫。
- 結果（8.9 秒）：每一步安裝回報都是 ✓。

| 步驟 | 回報 |
|---|---|
| 本機運作目錄、本機設定 | 已建立 |
| 執行環境 | Python 3.14.2、fastapi 0.166.0、uvicorn 0.56.0、git 2.52.0 |
| 資料專案 | 已 clone 空遠端，補上 README／.gitignore／.gitattributes，建立本機提交 |
| SQLite 工作庫 | 本機與資料專案都沒有資料，建立新工作庫 |
| skills | 新安裝 9 個：adjust、batch-distill、distill、install、load、organize、classify、compare、extract |
| 服務 | 背景啟動，`--service-port 0` 自動分配連接埠 |
| 健康檢查與唯讀查詢 | 成功；啟用中成果 0 筆 |
| 快照同步 | 已推送（資料版本 0） |

遠端 `main` 的內容：

```text
f24cfdd hands 快照：資料版本 0
5bdb9fb 初始化 hands-memory v2 資料專案結構
.gitattributes  .gitignore  README.md  snapshots/hands.sqlite  snapshots/manifest.json
```

## 情境 2：重跑安裝

- 同一組參數再跑一次（9.3 秒）。
- 運作目錄、設定、資料專案、工作庫（成果 0 筆、資料版本 0）、9 個 skills 全部沿用，沒有覆蓋任何東西。
- 快照同步沿用同一個遠端提交 f24cfdd，沒有多餘推送。
- bootstrap 先請運行中的服務關閉再更新套件（Windows 不能替換使用中的檔案），之後重新啟動服務。

## 情境 3：異常停止後按需重啟

```text
taskkill /F /PID 48980           ← 強制結束服務
hands call GET v1/health         → {'ok': True, 'version': '0.2.0', 'schema_version': 2, 'pid': 76508, 'db_ok': True}
hands service status             → 服務運行中（pid 76508，版本 0.2.0，資料版本 0）
hands service stop               → 服務已關閉（已完成待處理的同步）
```

下一個 CLI 指令發現服務不在，就自動重新啟動，不需要使用者手動操作。

## 情境 4：0.1.0 → 0.2.0 升級（含既有資料）

這個情境沿用第一階段在隔離環境安裝的 0.1.0：schema 1、預設連接埠 48731，已同步。

1. 用 0.1.0 新增一筆成果 M01TA9BBX4W7A，同步到資料版本 1。
2. 手動在已安裝的 `hands-load/SKILL.md` 末尾加一行，模擬使用者自訂。
3. 用新程式重跑 bootstrap（只給 `--home` 與 `--skills-dir`，其餘沿用設定），9.8 秒完成。

升級回報：

```text
✓ SQLite 工作庫：沿用既有工作庫（成果 1 筆、版本 1 筆、資料版本 1），未覆蓋；
  已升級資料結構（2：新增批次沉澱運作表），升級前備份於 …\data\backup\hands-20261209T192441322Z-before-schema2.sqlite
! 工具 skills：新安裝 hands-adjust, hands-batch-distill, hands-install, hands-organize；
  已更新 hands-distill, hands-compare；沿用 hands-classify, hands-extract；
  未覆蓋：hands-load/SKILL.md（使用者已修改），新版另存於 …\state\skill-updates
✓ 本機服務：已在背景啟動服務：http://127.0.0.1:48731（新版本）
✓ 快照同步：快照已同步（資料版本 1，遠端提交 267191787c）
```

## 情境 5：後續能力透過真實 CLI 執行

情境 5 接續情境 4 的環境；完整輸出在 scratchpad 的 `e2e-followups.log`。

| 步驟 | 指令（摘要） | 結果 |
|---|---|---|
| 歷史（帶開頭斜線） | `call GET /v1/memories/M01TA9BBX4W7A/revisions` | 成功；Git Bash 改寫過的路徑被 CLI 還原 |
| 修正 | `call PATCH v1/memories/…`（模擬誤改 summary，附新來源） | 第 2 版，changed_fields=[summary]，sources_added=1 |
| 單筆還原 | `call POST v1/memories/…/restore`，revision=1 | 第 3 版，restored_from=1；第 3 版內容與第 1 版相同，來源回到第 1 版的來源 |
| 新增第二筆 | `call POST v1/memories` | M01TA9CYKF08A |
| 整併 | `call POST v1/merge` | 新成果 M01TA9CZAAWGZ，derived_from 兩筆原成果，沿用 2 個來源；原成果各增一版並停用 |
| 任務查找 | `call POST v1/find` `{"query": "UTF-8"}` | 只回傳整併後的成果（停用的原成果不出現） |
| 列出 sessions | `sessions list --cwd D:/demo/project`（合成紀錄） | 2 個 session，含 user_turns、first_prompt、fingerprint |
| 讀取 session | `sessions render e2e-batch-session-1` | 依輪次編號輸出 |
| 建立批次 | `call POST v1/batches`（2 個 session） | B01TA9EE7GXWR，pending 2 |
| 進度 | session-1 running → done；session-2 failed（附 error） | 批次 state=open，next=session-2，可接續 |
| 新批次略過 | 同樣兩個 session、相同 fingerprint | session-1 skipped（already_processed），session-2 pending |
| 同步 | `hands sync` | synced；快照資料版本 5 = 本機資料版本 5 |

遠端最後的 manifest：

```json
{"format": "hands-snapshot-manifest", "format_version": 1, "schema_version": 2, "data_version": 5,
 "counts": {"domains": 7, "memories": 3, "memory_revisions": 7, "memory_relations": 2, "sources": 3, "memory_sources": 9},
 "tool_version": "0.2.0"}
```

counts 與操作逐一吻合：

- 原成果 1 共 4 版，原成果 2 共 2 版，整併成果 1 版，合計 7 版。
- 每版保存當時全部來源，合計 9 個連結。

批次進度屬運作資料，不增加資料版本，也不觸發快照提交。

## 情境 6：新環境從資料專案快照還原

新的 HANDS_HOME、projects 與 skills 目錄指向情境 5 的同一個遠端，8.5 秒完成：

```text
✓ 資料專案：已從 <遠端> clone 到 …\bootstrap-e2e-restore\projects\agents-neuron-hands-memory-v2
✓ SQLite 工作庫：本機沒有工作庫，已從資料專案快照還原（資料版本 5、成果 3 筆）
✓ 健康檢查與唯讀查詢：唯讀查詢成功（啟用中的成果 1 筆）
✓ 快照同步：快照已同步（資料版本 5，遠端提交 daa95d8a2f）   ← 沒有多餘推送
```

還原後讀版本歷史，完整保留：

```text
[(1, 'active', '建立成果'), (2, 'active', 'e2e：模擬誤改'),
 (3, 'active', '還原至第 1 版：e2e：使用者確認第 1 版正確'),
 (4, 'disabled', '併入 M01TA9CZAAWGZ：e2e：兩筆描述同一規範，整併')]
```

## 這輪找到並修正的問題

**Git Bash 會改寫 API 路徑。** 在 Git Bash 執行 `hands call POST /v1/memories` 時，`/v1/memories` 被改寫成 `C:/Program Files/Git/v1/memories`，CLI 因此失敗。

- 影響：skills 的所有 API 呼叫在 Windows 真實宿主上都會失敗。
- 漏抓原因：自動測試從 Python 直接呼叫 CLI，不經過 Git Bash。
- 修正（commit 7e80bb9）：
  - CLI 正規化路徑：接受 `v1/find`，也還原被改寫的形式。
  - skills 與 README 一律寫成 `v1/...`。
  - 新增 `test_api_path_accepts_git_bash_rewritten_and_slashless_forms` 回歸測試。
- 修正後：情境 5 第一步用帶斜線的形式驗證成功。
