# 工程決策紀錄

planning 授權開發 Agent 自行決定的必填規則與一般工程細節，記錄於此並由測試驗證。產品範圍或既定語意的變更不在此決定，見 PROGRESS.md「待使用者決定」。

| ID | 決策 | 理由／依據 | 驗證 |
|---|---|---|---|
| E01 | HTTP 框架採 FastAPI＋Uvicorn，單程序、單 worker | planning 列為候選；單 worker 讓程序內快取與 SQLite 寫入序列化單純 | tests/test_api.py、test_server_process.py |
| E02 | 六張內容表欄位不變；運作資料放 `ops_` 表：ops_meta（schema_version、data_version、db_uuid）、ops_write_requests（重送紀錄）、ops_read_events（任務載入計次去重）、ops_fingerprints（精確去重） | 不改確認過的六表語意，又能持久化重送與計次去重 | test_storage.py、test_core_*.py |
| E03 | ID：前綴＋7 碼 Crockford base32 秒數（自 2025-01-01）＋5 碼隨機；M＝成果、S＝來源、R＝關聯、L＝版本來源 | 可排序、短、碰撞機率低；碰撞時重抽 | test_concurrency.py |
| E04 | 時間一律 UTC ISO 8601 毫秒＋Z | 跨機比較一致 | — |
| E05 | 新增必填：title、summary、keywords（≥1）、kind、content_md、applies_when、basis、sources（≥1）；domain 可 null；verification_status 預設 unverified；更新必填 expected_revision、change_reason | 依 planning「必填規則授權 AI 決定」：保證可搜尋、可追溯、可判斷適用性 | test_core_write.py |
| E06 | 長度上限：title 200、summary 1000、content_md 100000、applies_when 4000、change_reason 2000、keyword 100×30、locator 1000 | 防止誤送整段對話；足以容納完整流程 | test_core_write.py |
| E07 | 重送識別 request_id（8–200 字，`[A-Za-z0-9._:-]`）：同 ID 同內容回放第一次結果（replayed=true），同 ID 不同內容回 request_id_conflict；保留 30 天、重啟後有效 | 持久化保證範圍明確；不靠每次換 ID 假裝去重 | test_resend_*、test_request_id_* |
| E08 | 任務載入計次：get purpose=task 需 request_id；每個 (request_id, 成果) 只計一次，失敗或部分成功後重送只計新成功的；維護讀取、find、overview 不計；計次不改版本、updated_at、data_version，也不觸發同步 | 依 2026-12-10 use_count 決議 | test_core_read.py、test_concurrency.py |
| E09 | 精確去重指紋＝kind＋正規化 content_md（NFKC、行尾空白、連續空行）＋applies_when；完全相同回 result=duplicate（不新增），更新成與他筆相同回 duplicate_content | 精確去重屬程式；語意去重交給 compare skill | test_exact_duplicate_*、test_update_that_would_duplicate_* |
| E10 | 來源以 (agent_tool, session_id) upsert；session_title、agent_name 只在空白時補上；更新時沿用上一版全部來源並加上本次新來源；只新增來源也產生新版本 | 每版保存當時全部有效來源（Schema 規劃） | test_each_revision_keeps_its_full_source_set |
| E11 | 任務載入排除停用成果（列在 unavailable）；find／overview 預設只看啟用，include_disabled 供維護；任務範圍的概覽不顯示停用數 | 「所有查找方式遵守相同可讀範圍」 | test_task_load_excludes_disabled、test_overview_respects_scope |
| E12 | 搜尋：Python 記憶體內評分；NFKC＋casefold；ASCII 詞與 CJK 二字詞；欄位權重 title 6、keywords 5、summary 3、applies_when 2、content 1；完整片語與「既有關鍵字出現在查詢中」加分。成果量大時可換 FTS5 trigram | 繁中無空白分詞與貼上英文錯誤訊息都能命中；關鍵字不是唯一入口 | test_search.py |
| E13 | 快取：世代號失效；寫入提交後才失效並遞增世代，讀取回填時世代不同就丟棄，避免回填過時內容 | 「更新後讀不到過時快取」 | test_cache.py |
| E14 | 本機目錄 `~/.hands/{config.json, runtime/, data/hands.sqlite, data/backup/, state/, logs/, tmp/}`；HANDS_HOME 可改根目錄（測試隔離） | 雙專案結構；state/ 放服務、同步、安裝收據等運作狀態 | test_install.py |
| E15 | 服務預設 127.0.0.1:48731，被占用時改用系統分配埠；實際位址寫入 state/service.json；只接受 Host 為 127.0.0.1／localhost／[::1] | 避免固定埠衝突；降低 DNS rebinding 風險 | test_host_header_guard |
| E16 | 按需啟動：state/service.lock 檔案鎖；判定是本 HANDS_HOME 的服務需 pid 與工作庫路徑一致；版本不同自動關閉舊服務再啟動；Windows 以 DETACHED_PROCESS＋CREATE_NEW_PROCESS_GROUP（能脫離 Job 時加 CREATE_BREAKAWAY_FROM_JOB） | 避免重複啟動、宿主命令結束不連帶結束服務 | test_concurrent_cli_starts_only_one_service、Claude Code Bash 工具實測 |
| E17 | 快照：SQLite 線上備份 API → 暫存檔（放在 snapshots/ 內，避免跨磁碟 rename）→ journal_mode=DELETE → integrity_check → 計算 manifest（format、schema_version、data_version、sha256、各表筆數、db_uuid、tool_version）→ 原子替換 | 不直接複製運作中的資料庫或 WAL／SHM；快照與 manifest 對應同一資料版本 | test_sync.py |
| E18 | 同步：保存成功後 debounce（預設 1 秒）合併為一次快照；只 `git commit` 快照兩個路徑；push 不強制；失敗記錄 pending_push 並以 30 秒起、最長 15 分鐘的指數退避補推；遠端分歧（non-fast-forward）只回報不覆蓋；服務啟動時補做錯過的同步 | 推送失敗不撤銷本機保存；不用 Git 合併多機資料庫 | test_push_failure_*、test_diverged_remote_* |
| E19 | Git 在背景執行時設 GIT_TERMINAL_PROMPT=0、GCM_INTERACTIVE=never、LC_ALL=C | 不卡在認證提示；錯誤訊息可分類 | — |
| E20 | 資料專案辨識：路徑不存在或空目錄 → clone；是 Git 倉庫且 origin 相符或有 snapshots/ → 沿用；其他內容 → 停止並回報。資料專案不可用時不建立新工作庫，避免與遠端既有資料分歧 | S01 已確認規則 | test_unrecognized_*、test_unreachable_remote_* |
| E21 | 沒有工作庫時：先把資料專案快轉到遠端最新（工作樹乾淨時）→ 驗證快照 sha256 與完整性 → 還原；同步狀態以快照為基準，不產生多餘提交 | D22、D46 | test_new_machine_restores_from_snapshot |
| E22 | skills 安裝：`skills/mainagent/<名稱>`、`skills/subagent/<名稱>` 攤平成 `<skills_dir>/hands-<名稱>/`；安裝時把 `{{HANDS_CLI}}` 等佔位字換成本機絕對路徑；以 state/installed-skills.json 記錄每檔 sha256，重跑只更新未被修改的副本，使用者修改的新版另存 state/skill-updates/ | 宿主只掃描 skills 第一層；D26 保留使用者修改 | test_fresh_install_then_rerun_preserves_everything |
| E23 | subagent 取得指引的方式：主 Agent 在委派 prompt 要求先用 Read 讀 `<skills_dir>/hands-<名稱>/SKILL.md` | 不假設 subagent 會自動載入巢狀 skill；Read 絕對路徑在宿主中可確定執行 | 真實宿主驗收（待） |
| E24 | skills 呼叫 API 的方式：`hands call METHOD PATH --stdin`（heredoc 送 UTF-8 JSON）。它是只含傳輸的 HTTP 用戶端：必要時確保服務就緒、處理 UTF-8，請求與回應即 HTTP API 契約；Agent 也可用 curl 直接呼叫 base_url | Windows 碼頁下命令列參數的中文不可靠；服務重啟換埠時不需重新取得位址 | test_call_with_stdin_utf8_and_errors |
| E25 | 來源 session：優先讀宿主提供給命令的環境變數 CLAUDE_CODE_SESSION_ID（Claude Code 桌面 Code 分頁實測存在），沒有時以該專案最近修改的紀錄檔推定並在回報註明 | 來源可追溯且不靠猜 | test_sessions_current_list_and_render、桌面宿主實測環境變數 |
| E26 | AI 不自行把 verification_status 升為 verified；只有使用者明確確認已實際驗證時才標，有反例時可標 disputed | Schema 規劃：「已驗證」不由 AI 自動升格 | skill 規範 |
| E27 | 錯誤格式：`{"ok": false, "error": {"code", "message", "retryable", "details"}}`；碼：invalid_input 400、not_found 404、version_conflict／request_id_conflict／duplicate_content 409、busy 503（retryable）、incompatible_database／setup_error／internal_error 500、sync_error 502、forbidden_host 403 | 區分成功、無命中、無變更、衝突、無效與可重試（HTTP-API 規劃） | test_api.py |
| E28 | 安裝重跑：既有設定只補缺少的欄位；與參數不同時保留既有值並回報；tool_dir 屬工具管理資訊會更新 | D26 保留使用者設定 | test_fresh_install_then_rerun_preserves_everything |
| E29 | schema 2：新增 ops_batch_jobs、ops_batch_items、ops_session_progress，內容六表不變。舊版工作庫在服務啟動與安裝時遷移：先用 SQLite 線上備份 API 備份到 `data/backup/hands-<時間>-before-schema2.sqlite`（不自動刪除），再於單一寫入交易內建表並更新 schema_version；較新版本的工作庫拒絕開啟。從舊版快照還原後同樣遷移 | 結構升級不能遺失資料；失敗時有完整備份可回復 | test_schema_v1_database_is_backed_up_and_migrated；隔離環境 0.1.0→0.2.0 實際升級 |
| E30 | S06 單筆還原契約：`POST /v1/memories/{id}/restore {request_id, expected_revision, revision, change_reason, sources?}` 以指定版本的內容欄位（title、summary、keywords、kind、domain、content_md、applies_when、basis、verification_status）建立新版本；啟用／停用狀態維持目前值（另以 PATCH 調整）；該版來源集合沿用指定版本的來源，可附加本次來源；修改原因記為「還原至第 N 版：<原因>」；內容與來源都相同時回 no_change。歷史與單版讀取屬維護讀取，不計次。整批還原延後（D39） | Schema 規劃：還原建立新版本、不刪中間歷史、來源以該版 memory_sources 為準；D39「還原契約另定」由此補上，可邊用邊調整 | test_restore_creates_new_revision_and_keeps_history；隔離環境 CLI 實測 |
| E31 | S09 整併：`POST /v1/merge {request_id, memory, replaces[{id, expected_revision}], change_reason}` 在同一交易內新增整併成果（對每筆原成果建立 derived_from、沿用原成果目前版本的來源，可另附來源），並讓每筆原成果升一版、狀態改為停用，原因記為「併入 <新 id>：<原因>」。任何一筆版本不符、已停用或不存在就整筆失敗、不寫入；整併內容與某筆原成果相同時回 invalid_input（應改為更新該筆）。organize skill：過時標記需要具體依據，use_count 低不能單獨作為停用理由；無人值守時只做依據明確的整併與補充 | 整理不刪資料、保留來源與版本；整併是兩步寫入，必須原子 | test_merge_is_atomic_and_traceable、test_merge_failure_writes_nothing |
| E32 | S08 批次進度：批次工作記錄 session 清單（agent_tool、session_id、fingerprint＝紀錄檔大小＋修改時間奈秒）；建立時，已有成功處理紀錄且 fingerprint 相同（或未提供）的 session 直接標 skipped（skip_processed=false 可關閉）。單項狀態 pending／running／done／failed／skipped：running 累加嘗試次數，failed 必須附 error，done 寫入 ops_session_progress。沒有 pending／running／failed 時批次為 completed。進度屬運作資料，不增加資料版本、不觸發同步（會隨下次快照一起保存） | 「逐 session 進度、中斷接續、避免重複處理」；語意處理仍由 Agent 依 distill 規則執行 | test_batch_progress_resume_and_skip_processed；隔離環境 CLI 實測 |
| E33 | Windows Git Bash（Claude Code 的 Bash 工具）會把以 `/` 開頭的參數改寫成 Windows 路徑（`/v1/find` → `C:/Program Files/Git/v1/find`）。CLI 的 `call` 正規化路徑（接受 `v1/find`、`/v1/find` 與被改寫的形式，查詢字串併入參數），skills 一律寫 `v1/...` | 真實 Git Bash 實測發現；自動測試不經過 Git Bash 所以未抓到 | test_api_path_accepts_git_bash_rewritten_and_slashless_forms；隔離環境 CLI 實測 |
| E34 | 對話紀錄讀取：`hands sessions list` 依專案編碼目錄列出 session（標題、第一句提示、使用者輪數、修改時間、fingerprint），可依日期與專案篩選；`render` 依輪次編號輸出，略過思考內容與 subagent 內部訊息，工具呼叫與結果各截為 400 字，標出壓縮摘要，依字元分頁（預設 60000，回傳 next_offset） | 批次沉澱與來源識別需要穩定、可分頁的讀法；不把整段對話塞進單次輸出 | test_sessions_current_list_and_render |
| E35 | 版本：工具 0.2.0（schema 2、新增端點）；API_VERSION 維持 1，因為變更都是新增、相容既有呼叫 | 已安裝的 0.1.0 服務會因版本不同被自動換新（E16） | 隔離環境升級實測 |
| E36 | 安裝維護 skill（hands-install）：新增 `{{TOOL_DIR}}` 佔位字；更新流程要求工具專案工作樹乾淨、`git pull --ff-only` 後重跑 bootstrap；不啟用開機自啟或排程、不強制推送、不代輸入認證 | 委託約定「不要把授權曲解成啟用未指定的定時任務」 | test_fresh_install_then_rerun_preserves_everything（渲染斷言） |
| E37 | 同步狀態只在 git commit 成功（或內容與上次提交相同）後才前進：快照或提交任一步失敗都標 pending_snapshot，下次重試重新快照並提交；狀態另記 last_snapshot_db_uuid，換成另一個工作庫時即使資料版本相同也重新快照 | 程式審查發現：提交失敗後狀態會顯示 synced 但資料從未提交 | test_commit_failure_is_retried_instead_of_reported_synced、test_replaced_database_with_same_data_version_is_snapshotted |
| E38 | 服務程序識別：判斷 service.json 的 pid 是否仍是本服務時，比對程序建立時間與 service.json 的 started_at（建立時間晚於 started_at 2 秒以上即視為 pid 已被重用）；ensure 不等待、`service stop --force` 不結束這種程序，只清除過期的 service.json。無法取得建立時間時沿用 pid 存活判斷 | 程式審查發現：重開機後 pid 重用時 `stop --force` 會結束無關程序（修正前的測試確實結束了測試程序本身） | test_reused_pid_is_not_treated_as_the_service、test_force_stop_never_kills_a_process_that_reused_the_pid |
| E39 | 快取失效：寫入提交後清空整個單筆與搜尋快取（不只被寫入的 id），因為新關聯會改變目標成果的 incoming、補上的來源標題會改變共用該來源的成果 | 讀取不得拿到過時內容；寫入頻率遠低於讀取 | test_new_relation_refreshes_target_incoming_relations |
| E40 | 還原時若指定版本的領域已停用或不存在，保留目前領域並在結果的 notes 說明（新內容不能使用已停用領域） | 與新增、更新、整併的領域規則一致，又不阻擋還原 | test_restore_keeps_current_domain_when_old_domain_disabled |
| E41 | 寫入交易出錯時，只在交易仍開啟時才 ROLLBACK，避免 SQLite 已自動回滾時蓋掉原本的錯誤；快照最後的換檔失敗會刪除暫存檔；批次進度更新的 fingerprint 與建立時同樣限 200 字文字 | 程式審查發現的錯誤處理缺口 | test_write_txn_keeps_original_error_after_sqlite_auto_rollback、test_batch_update_rejects_oversized_fingerprint |
