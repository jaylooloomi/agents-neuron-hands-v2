# 建議 prompt 欄位與畫面調整：實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**目標：** 流程與經驗多一個「建議 prompt」欄位（新增時必填），skill 會寫、會用，網頁畫面可以一鍵複製；畫面頂部只顯示 SQLite 裡的成果筆數。

**架構：**
- 資料庫升到第 3 版：`memories` 加 `suggested_prompt`。新建與升級都走同一段 `ALTER TABLE`，升級前照現有流程備份。
- 規則只寫在 core：`validate.memory_fields` 檢查必填與格式；`records` 的快照與比對欄位加入新欄位；`service` 的新增、修改、還原、整併與讀取帶著它走；搜尋語料加入它。
- API 不改程式（請求與回應直接傳遞 core 的結果），只補測試與契約文件。
- 網頁：拿掉 `v1/health`，頂部只顯示筆數；詳情加建議 prompt 區塊與「複製」按鈕。
- skill：內容規範加寫法；萃取、分類、比對、沉澱、載入、調整、整理依設計修改。

**技術：** Python 3.14、SQLite、FastAPI（既有）、原生 JavaScript、pytest 與 FastAPI TestClient。

設計：[../specs/2026-12-12-suggested-prompt-design.md](../specs/2026-12-12-suggested-prompt-design.md)

## 慣例

- 在 `D:/git/cc/agents-neuron-hands-v2` 的 `feature/hands-v2` 分支工作。每個任務完成後提交，不推送。
- Bash 是 Git Bash，先設 `export PYTHONIOENCODING=utf-8`。
- 測試指令是 `.venv/Scripts/python.exe -m pytest -q`，全部跑完約 90 秒。
- 檔案一律用 UTF-8 與 LF。
- 提交訊息用繁體中文，最後一行是 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。
- **repo 是公開的**：提交前用本機的私人詞清單掃描新增的行。新增的行不得出現使用者成果的標題或內容；範例一律用測試範本的主題（Windows 上用 UTF-8 檔案送出含中文的請求）。
- **測試範本的預設 prompt 不能含現有測試的查詢詞**：搜尋會比對 prompt，而且中文查詢會拆成雙字組合。現有查詢詞有：部署、鎖定、量子糾纏、碼頁亂碼、正式環境、並行寫入衝突怎麼處理、完全不存在的主題、Windows、中文、curl、UTF-8、SQLite、uv venv、httpie、database is locked。

## 檔案

| 檔案 | 動作 | 職責 |
|---|---|---|
| `src/hands/storage/schema.py` | 修改 | 第 3 版：`DDL_V3`、`has_column`、相容性檢查、遷移 |
| `src/hands/core/validate.py` | 修改 | 欄位規則：上限、必填類型、修改不能清空 |
| `src/hands/core/records.py` | 修改 | 快照與比對欄位、快照格式 2 |
| `src/hands/core/service.py` | 修改 | 新增、修改、讀某一版、還原、讀取、搜尋語料 |
| `src/hands/core/search.py` | 修改 | 搜尋欄位與權重 |
| `src/hands/web/app.js`、`app.css` | 修改 | 頂部筆數、建議 prompt 區塊與複製 |
| `skills/mainagent/distill/content-guide.md` 與 7 個 SKILL.md | 修改 | 寫法與各 skill 的用法 |
| `pyproject.toml`、`src/hands/__init__.py` | 修改 | 版本 0.3.0 |
| `tests/helpers.py` | 修改 | 預設成果帶建議 prompt |
| `tests/test_suggested_prompt.py` | 新增 | 資料庫、規則、版本、讀取、搜尋、API 的測試 |
| `tests/test_followups.py` | 修改 | 第 1 版資料庫的模擬也拿掉新欄位 |
| `tests/test_web_ui.py` | 修改 | 頂部不呼叫 health、建議 prompt 與複製 |
| 設計、api-contract、engineering-decisions、README、operations、risks、PROGRESS、evidence | 修改或新增 | 文件與證據 |

---

### Task 1：資料庫第 3 版

**Files:**
- Modify: `src/hands/storage/schema.py`
- Create: `tests/test_suggested_prompt.py`
- Modify: `tests/test_followups.py`（`test_schema_v1_database_is_backed_up_and_migrated`）

- [ ] **Step 1：寫失敗的測試**

新增 `tests/test_suggested_prompt.py`：

```python
"""建議 prompt（E60）：資料庫第 3 版、欄位規則、版本與還原、讀取與搜尋、API。"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hands.api.app import create_app
from hands.core.service import HandsCore
from hands.errors import IncompatibleDatabase, InvalidInput
from hands.storage import schema
from helpers import memory, rid

PROMPT = "幫我照〔清單檔〕逐項檢查，發現不一致就列出差異，不要直接修改；最後回報檢查了幾項。"


def drop_prompt_column(db_path: Path, version: str | None = None) -> None:
    """模擬 0.2.x 建立的資料庫：成果表沒有 suggested_prompt。"""
    conn = sqlite3.connect(db_path)
    conn.execute("ALTER TABLE memories DROP COLUMN suggested_prompt")
    if version is not None:
        conn.execute("UPDATE ops_meta SET value = ? WHERE key = 'schema_version'", (version,))
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------- 資料庫


def test_new_database_is_schema_3_with_a_checked_column(db_path):
    assert schema.SCHEMA_VERSION == 3
    assert schema.open_checked(db_path)["schema_version"] == 3
    mid = HandsCore(db_path).create(memory())["id"]
    conn = sqlite3.connect(db_path)
    try:
        assert schema.has_column(conn, "memories", "suggested_prompt")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE memories SET suggested_prompt = '   ' WHERE id = ?", (mid,))
    finally:
        conn.close()


def test_schema_2_database_is_backed_up_then_gains_the_column(db_path, tmp_path):
    mid = HandsCore(db_path).create(memory())["id"]
    drop_prompt_column(db_path, version="2")
    assert schema.open_checked(db_path)["schema_version"] == 2
    result = schema.ensure_current(db_path, tmp_path / "backup")
    assert result["schema_version"] == 3 and result["migrated"] == ["3：成果新增建議 prompt 欄位"]
    assert schema.open_checked(Path(result["backup"]))["schema_version"] == 2
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute("SELECT title, suggested_prompt FROM memories WHERE id = ?", (mid,)).fetchone()
    finally:
        conn.close()
    assert row == (memory()["title"], None)
    assert schema.ensure_current(db_path, tmp_path / "backup")["migrated"] == []


def test_schema_3_database_without_the_column_is_rejected(db_path):
    drop_prompt_column(db_path)
    with pytest.raises(IncompatibleDatabase):
        schema.open_checked(db_path)
```

`tests/test_followups.py` 的 `test_schema_v1_database_is_backed_up_and_migrated`：在 `DROP TABLE` 迴圈之後、改 `schema_version` 之前加一行，讓模擬的第 1 版資料庫也沒有新欄位：

```python
    conn.execute("ALTER TABLE memories DROP COLUMN suggested_prompt")
```

- [ ] **Step 2：確認測試失敗**

Run: `.venv/Scripts/python.exe -m pytest -q tests/test_suggested_prompt.py tests/test_followups.py -k "schema"`
Expected: FAIL（`SCHEMA_VERSION` 是 2、沒有 `has_column`、`DROP COLUMN` 找不到欄位）

- [ ] **Step 3：實作**

`src/hands/storage/schema.py`：

1. 模組說明的內容表那一行後面加：

```text
- memories.suggested_prompt（schema 3 起）：建議 prompt，遇到相同情況時可以直接交給 AI Agent 的指令（E60）。
```

2. `SCHEMA_VERSION = 3`。

3. 在 `DDL_V2` 之後加：

```python
# schema 3：成果新增建議 prompt（只加欄位，既有內容不變；既有成果為 NULL）。
DDL_V3 = """
ALTER TABLE memories ADD COLUMN suggested_prompt TEXT
  CHECK (suggested_prompt IS NULL OR length(trim(suggested_prompt)) > 0)
"""
```

4. `initialize` 的建立迴圈改成 `for statement in _statements(DDL) + _statements(DDL_V2) + _statements(DDL_V3):`。

5. 在 `read_meta` 之前加：

```python
def has_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    return any(row[1] == column for row in conn.execute(f"PRAGMA table_info({table})"))
```

6. `check_compatible` 在缺表檢查之後、`return version` 之前加：

```python
    if version >= 3 and not has_column(conn, "memories", "suggested_prompt"):
        raise IncompatibleDatabase("資料庫標示為第 3 版，但成果表缺少 suggested_prompt 欄位。")
```

7. `migrate` 在 `version < 2` 那一段之後加：

```python
        if version < 3:
            if not has_column(conn, "memories", "suggested_prompt"):
                for statement in _statements(DDL_V3):
                    conn.execute(statement)
                applied.append("3：成果新增建議 prompt 欄位")
            version = 3
```

- [ ] **Step 4：確認測試通過**

Run: `.venv/Scripts/python.exe -m pytest -q`
Expected: 全部 PASS（新增 3 項）

- [ ] **Step 5：提交**

```bash
git add src/hands/storage/schema.py tests/test_suggested_prompt.py tests/test_followups.py
git commit -m "資料庫第 3 版：成果新增建議 prompt 欄位" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2：欄位規則、版本與讀取（core）

**Files:**
- Modify: `src/hands/core/validate.py`、`src/hands/core/records.py`、`src/hands/core/service.py`
- Modify: `tests/helpers.py`
- Test: `tests/test_suggested_prompt.py`

- [ ] **Step 1：測試範本帶預設 prompt**

`tests/helpers.py` 的 `memory()`，在 `"basis": "observation",` 後面加（文字刻意避開現有測試的查詢詞）：

```python
        "suggested_prompt": "照這筆成果的具體做法逐步執行，每一步完成後確認結果，最後回報做了哪些事。",
```

- [ ] **Step 2：寫失敗的測試**

加到 `tests/test_suggested_prompt.py`：

```python
# ---------------------------------------------------------------------- 欄位規則


def get_one(core, mid):
    return core.get({"ids": [mid], "purpose": "maintenance"})["items"][0]


def fields_of(exc):
    return {item["field"] for item in exc.value.details}


@pytest.mark.parametrize("kind", ["procedure", "experience"])
def test_procedure_and_experience_need_a_prompt_on_create(core, kind):
    for value in (None, "   "):
        with pytest.raises(InvalidInput) as exc:
            core.create(memory(kind=kind, suggested_prompt=value))
        assert "suggested_prompt" in fields_of(exc)
    payload = memory(kind=kind)
    payload.pop("suggested_prompt")
    with pytest.raises(InvalidInput) as exc:
        core.create(payload)
    assert "suggested_prompt" in fields_of(exc)
    assert core.data_version() == 0


@pytest.mark.parametrize("kind", ["preference", "standard"])
def test_preference_and_standard_may_skip_the_prompt(core, kind):
    payload = memory(kind=kind)
    payload.pop("suggested_prompt")
    assert get_one(core, core.create(payload)["id"])["suggested_prompt"] is None
    other = core.create(memory(kind=kind, suggested_prompt=None, applies_when="另一個情境。"))["id"]
    assert get_one(core, other)["suggested_prompt"] is None
    with_prompt = core.create(memory(kind=kind, suggested_prompt=PROMPT, applies_when="第三個情境。"))["id"]
    assert get_one(core, with_prompt)["suggested_prompt"] == PROMPT


def test_prompt_is_trimmed_keeps_lines_and_is_limited(core):
    mid = core.create(memory(suggested_prompt="  第一行\r\n第二行  "))["id"]
    assert get_one(core, mid)["suggested_prompt"] == "第一行\n第二行"
    for bad in ("字" * 2001, "含退格\b字元"):
        with pytest.raises(InvalidInput) as exc:
            core.create(memory(suggested_prompt=bad, applies_when="其他情境。"))
        assert "suggested_prompt" in fields_of(exc)


def test_update_changes_the_prompt_but_cannot_clear_it(core):
    mid = core.create(memory())["id"]
    result = core.update(
        mid, {"request_id": rid(), "expected_revision": 1, "changes": {"suggested_prompt": PROMPT}, "change_reason": "改 prompt"}
    )
    assert result["result"] == "updated" and result["revision"] == 2 and result["changed_fields"] == ["suggested_prompt"]
    assert get_one(core, mid)["suggested_prompt"] == PROMPT
    for value in (None, "  "):
        with pytest.raises(InvalidInput) as exc:
            core.update(
                mid, {"request_id": rid(), "expected_revision": 2, "changes": {"suggested_prompt": value}, "change_reason": "清空"}
            )
        assert "suggested_prompt" in fields_of(exc)
    core.update(mid, {"request_id": rid(), "expected_revision": 2, "changes": {"summary": "新的摘要。"}, "change_reason": "改摘要"})
    assert get_one(core, mid)["suggested_prompt"] == PROMPT


def test_merge_into_a_procedure_needs_a_prompt(core):
    a = core.create(memory())["id"]
    b = core.create(memory(applies_when="Linux 主機也適用。"))["id"]
    merged = {k: v for k, v in memory(applies_when="Windows 與 Linux 主機。").items() if k not in ("request_id", "sources")}
    merged.pop("suggested_prompt")
    payload = {
        "request_id": rid(),
        "memory": merged,
        "replaces": [{"id": a, "expected_revision": 1}, {"id": b, "expected_revision": 1}],
        "change_reason": "同一做法",
    }
    with pytest.raises(InvalidInput) as exc:
        core.merge(payload)
    assert "suggested_prompt" in fields_of(exc)
    new_id = core.merge(dict(payload, request_id=rid(), memory=dict(merged, suggested_prompt=PROMPT)))["id"]
    assert get_one(core, new_id)["suggested_prompt"] == PROMPT


# ---------------------------------------------------------------------- 版本與還原


def test_prompt_changes_are_versioned_and_restorable(core):
    mid = core.create(memory(suggested_prompt="第一版 prompt"))["id"]
    core.update(
        mid, {"request_id": rid(), "expected_revision": 1, "changes": {"suggested_prompt": "第二版 prompt"}, "change_reason": "改 prompt"}
    )
    assert core.revisions(mid)["items"][1]["changed_fields"] == ["suggested_prompt"]
    assert core.revision(mid, 1)["content"]["suggested_prompt"] == "第一版 prompt"
    restored = core.restore(mid, {"request_id": rid(), "expected_revision": 2, "revision": 1, "change_reason": "回到第一版"})
    assert restored["changed_fields"] == ["suggested_prompt"]
    assert get_one(core, mid)["suggested_prompt"] == "第一版 prompt"


def test_restoring_a_version_from_before_the_field_clears_the_prompt(db_path):
    mid = HandsCore(db_path).create(memory())["id"]
    # 模擬升級前就存在的流程：資料列沒有 prompt，舊版快照也沒有這個欄位。
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE memories SET suggested_prompt = NULL WHERE id = ?", (mid,))
    conn.execute(
        "UPDATE memory_revisions SET snapshot_json = json_remove(snapshot_json, '$.suggested_prompt') WHERE memory_id = ?",
        (mid,),
    )
    conn.commit()
    conn.close()
    core = HandsCore(db_path)
    core.update(
        mid, {"request_id": rid(), "expected_revision": 1, "changes": {"suggested_prompt": PROMPT}, "change_reason": "補建議 prompt：依全文整理"}
    )
    assert core.revisions(mid)["items"][1]["changed_fields"] == ["suggested_prompt"]
    assert core.revision(mid, 1)["content"]["suggested_prompt"] is None
    restored = core.restore(mid, {"request_id": rid(), "expected_revision": 2, "revision": 1, "change_reason": "回到舊版"})
    assert restored["changed_fields"] == ["suggested_prompt"]
    assert get_one(core, mid)["suggested_prompt"] is None


# ---------------------------------------------------------------------- 讀取


def test_get_returns_the_prompt_but_find_summaries_do_not(core):
    mid = core.create(memory())["id"]
    assert get_one(core, mid)["suggested_prompt"] == memory()["suggested_prompt"]
    found = core.find({"query": "Windows curl"})
    assert found["items"][0]["id"] == mid and "suggested_prompt" not in found["items"][0]
```

- [ ] **Step 3：確認測試失敗**

Run: `.venv/Scripts/python.exe -m pytest -q tests/test_suggested_prompt.py`
Expected: FAIL（`suggested_prompt` 是未知欄位；預設範本也會讓既有測試失敗，Step 4 後恢復）

- [ ] **Step 4：實作**

`src/hands/core/validate.py`：

1. `LIMITS` 加 `"suggested_prompt": 2000,`。
2. `MEMORY_FIELDS` 最後加 `"suggested_prompt",`。
3. `UPDATABLE_FIELDS` 之後加：

```python
# 新增（含整併）時必須附建議 prompt 的類型（使用者決定，2026-12-12；E60）。
PROMPT_REQUIRED_KINDS = ("procedure", "experience")
```

4. `memory_fields` 在 `verification_status` 那一段之後、`status` 之前加：

```python
    if "suggested_prompt" in data and data["suggested_prompt"] is not None:
        out["suggested_prompt"] = _text(c, data, "suggested_prompt", required=True)
    elif partial and "suggested_prompt" in data:
        c.add("suggested_prompt", "修改不能清空建議 prompt；要修改就給新的內容")
    elif not partial:
        out["suggested_prompt"] = None
        if out.get("kind") in PROMPT_REQUIRED_KINDS:
            c.add("suggested_prompt", "新增流程或經驗時必填：遇到相同情況時，可以直接交給 AI Agent 的一段指令")
```

`src/hands/core/records.py`：

1. `SNAPSHOT_FORMAT = 2`，上一行註解：`# 2：加入 suggested_prompt（schema 3）；讀舊快照時缺這一欄視為 NULL。`
2. `SNAPSHOT_FIELDS` 與 `CONTENT_FIELDS` 都在 `"verification_status",` 後面加 `"suggested_prompt",`。

`src/hands/core/service.py`：

1. `_insert_memory` 的 `record` 在 `"verification_status"` 後面加 `"suggested_prompt": fields["suggested_prompt"],`；INSERT 改成：

```python
        conn.execute(
            "INSERT INTO memories (id, title, summary, keywords, kind, domain_id, content_md, applies_when,"
            " basis, verification_status, suggested_prompt, status, current_revision, created_at, updated_at, use_count)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', 1, ?, ?, 0)",
            (
                memory_id,
                record["title"],
                record["summary"],
                json.dumps(record["keywords"], ensure_ascii=False),
                record["kind"],
                domain_id,
                record["content_md"],
                record["applies_when"],
                record["basis"],
                record["verification_status"],
                record["suggested_prompt"],
                now,
                now,
            ),
        )
```

2. `_write_revision` 的 UPDATE 改成：

```python
        cursor = conn.execute(
            "UPDATE memories SET title = ?, summary = ?, keywords = ?, kind = ?, domain_id = ?, content_md = ?,"
            " applies_when = ?, basis = ?, verification_status = ?, suggested_prompt = ?, status = ?,"
            " current_revision = ?, updated_at = ? WHERE id = ? AND current_revision = ?",
            (
                proposed["title"],
                proposed["summary"],
                json.dumps(proposed["keywords"], ensure_ascii=False),
                proposed["kind"],
                proposed["domain_id"],
                proposed["content_md"],
                proposed["applies_when"],
                proposed["basis"],
                proposed["verification_status"],
                proposed["suggested_prompt"],
                proposed["status"],
                revision,
                now,
                memory_id,
                expected,
            ),
        )
```

3. `revision()` 的 `content` 在 `"verification_status"` 後面加 `"suggested_prompt": snapshot.get("suggested_prompt"),`。
4. `RESTORE_FIELDS` 最後加 `"suggested_prompt",`。
5. `_load_record` 回傳值在 `"verification_status"` 後面加 `"suggested_prompt": row["suggested_prompt"],`。

- [ ] **Step 5：確認測試通過**

Run: `.venv/Scripts/python.exe -m pytest -q`
Expected: 全部 PASS。若有既有測試整筆比對讀取結果或快照，補上新欄位後重跑。

- [ ] **Step 5：提交**

```bash
git add src/hands/core tests/helpers.py tests/test_suggested_prompt.py
git commit -m "核心：建議 prompt 的欄位規則、版本、還原與讀取" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3：搜尋比對建議 prompt

**Files:**
- Modify: `src/hands/core/search.py`、`src/hands/core/service.py`（`_corpus`）
- Test: `tests/test_suggested_prompt.py`

- [ ] **Step 1：寫失敗的測試**

```python
def test_search_matches_words_in_the_prompt(core):
    mid = core.create(memory(suggested_prompt="幫我用 Robocopy 鏡像〔來源資料夾〕到〔備份資料夾〕，完成後比對檔案數。"))["id"]
    assert [item["id"] for item in core.find({"query": "Robocopy"})["items"]] == [mid]
```

- [ ] **Step 2：確認測試失敗**

Run: `.venv/Scripts/python.exe -m pytest -q tests/test_suggested_prompt.py -k search`
Expected: FAIL（沒有命中）

- [ ] **Step 3：實作**

`src/hands/core/search.py`：`FIELD_WEIGHTS` 最後加 `("suggested_prompt", 1.0),`；`build_doc` 的 `fields` 加：

```python
            "suggested_prompt": fold(record.get("suggested_prompt") or ""),
```

`src/hands/core/service.py` 的 `_corpus`：SELECT 的 `m.content_md,` 後面加 ` m.suggested_prompt,`。摘要 `views` 不加這一欄（設計：搜尋摘要不放 prompt）。

- [ ] **Step 4：確認測試通過**

Run: `.venv/Scripts/python.exe -m pytest -q`
Expected: 全部 PASS

- [ ] **Step 5：提交**

```bash
git add src/hands/core/search.py src/hands/core/service.py tests/test_suggested_prompt.py
git commit -m "搜尋：比對建議 prompt 的文字" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4：API 往返測試

API 直接傳遞 core 的請求與結果，不用改程式；這一步確認 HTTP 上的行為。

**Files:**
- Test: `tests/test_suggested_prompt.py`

- [ ] **Step 1：寫測試**

```python
# ---------------------------------------------------------------------- API


@pytest.fixture
def client(core):
    with TestClient(create_app(core), base_url="http://127.0.0.1") as test_client:
        yield test_client


def send(client, method, url, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return client.request(method, url, content=body, headers={"Content-Type": "application/json"})


def test_prompt_round_trip_over_http(client):
    created = send(client, "POST", "/v1/memories", memory())
    assert created.status_code == 201
    mid = created.json()["id"]
    patched = send(
        client,
        "PATCH",
        f"/v1/memories/{mid}",
        {"request_id": rid(), "expected_revision": 1, "changes": {"suggested_prompt": PROMPT}, "change_reason": "改 prompt"},
    )
    assert patched.status_code == 200 and patched.json()["changed_fields"] == ["suggested_prompt"]
    item = send(client, "POST", "/v1/get", {"ids": [mid], "purpose": "maintenance"}).json()["items"][0]
    assert item["suggested_prompt"] == PROMPT
    assert client.get(f"/v1/memories/{mid}/revisions/1").json()["content"]["suggested_prompt"] == memory()["suggested_prompt"]
    payload = memory(applies_when="其他情境。")
    payload.pop("suggested_prompt")
    missing = send(client, "POST", "/v1/memories", payload)
    assert missing.status_code == 400
    assert "suggested_prompt" in {d["field"] for d in missing.json()["error"]["details"]}
```

- [ ] **Step 2：確認通過**

Run: `.venv/Scripts/python.exe -m pytest -q tests/test_suggested_prompt.py`
Expected: PASS

- [ ] **Step 3：提交**

```bash
git add tests/test_suggested_prompt.py
git commit -m "測試：建議 prompt 的 API 往返" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5：網頁畫面

**Files:**
- Modify: `src/hands/web/app.js`、`src/hands/web/app.css`
- Test: `tests/test_web_ui.py`

- [ ] **Step 1：寫失敗的測試**

加到 `tests/test_web_ui.py`（放在 `test_script_reads_with_maintenance_and_never_parses_data_as_html` 之後）：

```python
def test_header_uses_only_sqlite_data(client):
    script = client.get("/ui/app.js").text
    assert "/v1/health" not in script and "同步：" not in script and "資料版本" not in script


def test_detail_shows_the_suggested_prompt_with_a_copy_button(client):
    script = client.get("/ui/app.js").text
    for text in ("suggested_prompt", "建議 prompt", "navigator.clipboard.writeText", "已複製", "請按 Ctrl+C 複製", "還沒有建議 prompt"):
        assert text in script
    css = client.get("/ui/app.css").text
    assert ".prompt-text" in css and ".copy" in css
```

- [ ] **Step 2：確認測試失敗**

Run: `.venv/Scripts/python.exe -m pytest -q tests/test_web_ui.py`
Expected: FAIL

- [ ] **Step 3：實作 app.js**

1. 第一行註解改成 `// hands 成果瀏覽：唯讀網頁畫面（E59）；頂部只顯示 SQLite 的成果筆數，詳情顯示建議 prompt（E60）。`
2. 刪掉 `SYNC_LABELS`。
3. `FIELD_LABELS` 在 `verification_status` 後面加 `suggested_prompt: "建議 prompt",`。
4. `PLACEHOLDER` 之後加 `const PROMPT_KINDS = ["procedure", "experience"];`。
5. `renderStatus` 改成：

```js
  function renderStatus(overview) {
    const counts = overview.by_status || {};
    $("status").textContent = `成果 ${counts.active ?? overview.total} 筆（停用 ${counts.disabled ?? 0} 筆）`;
  }
```

6. 「詳情」段在 `renderDetail` 之前加：

```js
  async function copyPrompt(text, body, button, hint) {
    try {
      if (!navigator.clipboard || !window.isSecureContext) throw new Error("clipboard unavailable");
      await navigator.clipboard.writeText(text);
      hint.textContent = "";
      button.textContent = "已複製";
      window.setTimeout(() => {
        button.textContent = "複製";
      }, 2000);
    } catch (error) {
      const range = document.createRange();
      range.selectNodeContents(body);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      hint.textContent = "請按 Ctrl+C 複製";
    }
  }

  function renderPrompt(memory) {
    const text = memory.suggested_prompt;
    if (!text) {
      if (!PROMPT_KINDS.includes(memory.kind)) return null;
      return el(
        "section",
        { className: "prompt empty" },
        el("h3", { text: "建議 prompt" }),
        el("p", { className: "muted", text: "還沒有建議 prompt。" }),
      );
    }
    const body = el("pre", { className: "prompt-text" }, text);
    const hint = el("span", { className: "copy-hint", role: "status" });
    const button = el("button", { type: "button", className: "copy", text: "複製" });
    button.addEventListener("click", () => copyPrompt(text, body, button, hint));
    return el(
      "section",
      { className: "prompt" },
      el("div", { className: "prompt-head" }, el("h3", { text: "建議 prompt" }), hint, button),
      body,
    );
  }
```

7. `renderDetail` 的 `parts` 改成先放標題與標籤，再放建議 prompt：

```js
    const parts = [el("h2", { text: memory.title }), badges];
    const prompt = renderPrompt(memory);
    if (prompt) parts.push(prompt);
    parts.push(facts, section("摘要", el("p", { text: memory.summary })));
```

8. `start()` 的 try 區塊改成只讀 overview：

```js
    try {
      const overview = await api(`/v1/overview?${query({ include_disabled: true })}`);
      renderStatus(overview);
      for (const domain of overview.by_domain) {
        if (domain.code) $("domain").append(el("option", { value: domain.code, text: domain.name || domain.code }));
      }
    } catch (error) {
```

- [ ] **Step 4：實作 app.css**

加在 `.badges` 規則之後：

```css
.prompt { margin: 0 0 12px; padding: 10px 12px; border: 1px solid var(--accent); border-radius: 8px; background: var(--accent-soft); }
.prompt.empty { border-color: var(--line); background: transparent; }
.prompt h3 { flex: 1; margin: 0; font-size: 0.95rem; }
.prompt .muted { margin: 4px 0 0; }
.prompt-head { display: flex; align-items: center; gap: 8px; }
.prompt-text { margin: 6px 0 0; white-space: pre-wrap; overflow-wrap: anywhere; font-family: ui-monospace, "Cascadia Code", Consolas, monospace; font-size: 0.88rem; }
.copy { padding: 2px 12px; border: 1px solid var(--accent); border-radius: 6px; background: var(--panel); color: var(--accent); font: inherit; font-size: 0.85rem; cursor: pointer; }
.copy-hint { color: var(--muted); font-size: 0.85rem; }
```

- [ ] **Step 5：確認測試通過**

Run: `.venv/Scripts/python.exe -m pytest -q tests/test_web_ui.py`
Expected: PASS（含既有的「不用 innerHTML」檢查）

- [ ] **Step 5：提交**

```bash
git add src/hands/web tests/test_web_ui.py
git commit -m "網頁畫面：頂部只顯示成果筆數，詳情顯示建議 prompt 並可複製" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6：skill 與版本 0.3.0

**Files:**
- Modify: `skills/mainagent/distill/content-guide.md`、`skills/subagent/{extract,classify,compare}/SKILL.md`、`skills/mainagent/{distill,load,adjust,organize}/SKILL.md`
- Modify: `pyproject.toml`、`src/hands/__init__.py`

- [ ] **Step 1：content-guide.md**

欄位表在 `verification_status` 那一列之後加：

```text
| suggested_prompt | 流程、經驗：是；偏好、規範：否 | 建議 prompt：下次遇到相同情況時，可以直接交給 AI Agent 的一段指令，寫法見下方「建議 prompt 寫法」。可以多行，2000 字內；有帶就不能空白，修改時也不能清空。 |
```

在「寫作規則」清單之後、`## 收錄判斷` 之前加一節：

````text
## 建議 prompt 寫法（suggested_prompt）

流程與經驗必須寫；偏好與規範有適合直接下達的指令時也可以寫。寫成下次遇到相同情況時，使用者可以直接貼給 AI Agent、或 Agent 自己照著做的一段指令：

- 用使用者的口吻，例如「幫我…」；一段話或少量條列。
- 寫出目標、關鍵步驟與順序、必要的指令與參數、不能做的事，以及怎麼確認完成。
- 會隨情況改變的部分寫成〔參數〕，例如〔專案資料夾〕〔錯誤訊息原文〕。
- 只寫實際跑通過、或使用者指定的做法；沒驗證過的步驟標「（未驗證）」。不加正文沒有支持的步驟。
- 經驗寫成「下次遇到〔情況〕時怎麼做」，把教訓變成可以照做的指令。
- 不放密碼、token 或其他私人資料。
- 2000 字內。prompt 負責「怎麼交代」，原因與細節留在正文，不要整段複製正文。

範例（流程）：

```text
幫我把含非 ASCII 文字的請求送到〔本機 API 網址〕：先用 Write 工具把 JSON 寫成 UTF-8 檔案，再用 curl --data-binary @〔檔案〕 送出；不要把這些文字直接放在命令列參數。送出後確認回應有命中查詢詞。
```

範例（經驗）：

```text
下次在 Windows 命令列送出含中文的請求時，不要把中文直接放在參數裡（碼頁轉換會變成亂碼）；改用 UTF-8 檔案送出，並先用一個中文查詢確認沒有亂碼。
```
````

- [ ] **Step 2：hands-extract**

- 「做法」第 3 點最後加：`流程與經驗的候選一定要寫 suggested_prompt，寫法見 content-guide.md 的「建議 prompt 寫法」；偏好與規範有適合的指令時也可以寫，沒有就給 null。`（`suggested_prompt` 用行內程式碼）
- 輸出 JSON 在 `"applies_when": "...",` 之後加 `"suggested_prompt": "（流程與經驗必填）幫我…；偏好與規範沒有就給 null",`

- [ ] **Step 3：hands-classify**

- 「判斷規則」加第 4 點：

```text
4. 建議 prompt：判成 procedure 或 experience、但候選沒有 `suggested_prompt` 時，`needs_prompt` 設為 true，由主 Agent 依 content-guide.md 補寫；你不寫 prompt。拆分出來的流程或經驗也一樣，在 `split` 的那一項標 `needs_prompt`。
```

- 輸出 JSON 的 item 在 `applies_when` 之後加 `"needs_prompt": false,`；`split` 的物件加 `"needs_prompt": true`。

- [ ] **Step 4：hands-compare**

- 「輸入」既有成果的欄位清單在 `applies_when` 之後加 `suggested_prompt`。
- 「規則」加第 6 點：

```text
6. 建議 prompt 跟正文一起比。update 改了步驟、條件或指令時，`changes` 也要給更新後的完整 `suggested_prompt`；既有成果是流程或經驗、但還沒有 prompt 時，順便補上。不能用 `null` 清空 prompt。
```

- 輸出範例的 `changes` 改成 `{"content_md": "（完整新正文）", "summary": "...", "suggested_prompt": "（步驟改了就一起更新）"}`。

- [ ] **Step 5：hands-distill**

- 步驟 5「保存」在 `sources` 那一點之後加：

```text
- 流程與經驗的新增請求一定要帶 `suggested_prompt`，缺了會回 `invalid_input`。萃取沒寫、或分類標了 `needs_prompt` 時，依 content-guide.md 的「建議 prompt 寫法」補上再送。更新既有的流程或經驗、而它還沒有 prompt 時，順便在 `changes` 補上。
```

- 步驟 6 改成「核對標題、摘要、正文重點、建議 prompt、來源 session_id 與版次」。

- [ ] **Step 6：hands-load**

- 步驟 5 的「每筆成果」改成：`標題、id、版次；建議 prompt（有的話，原文放在程式碼區塊，方便複製）；適用的做法重點（保留關鍵指令與參數）；…`（其餘照舊）。
- 步驟 6 最後加：`成果有建議 prompt、而且你確認它適用於目前任務時，可以照這段 prompt 進行：把〔參數〕換成目前的實際值，不跳過它要求的確認步驟。`
- 「用網頁瀏覽成果」的回報說明改成：`畫面只能看、不能改，但可以複製建議 prompt；只能在這台電腦的瀏覽器開；要修正、停用或標記驗證，請用 hands-adjust。`

- [ ] **Step 7：hands-adjust**

「修正」那一點最後加：`建議 prompt 也用 changes.suggested_prompt 修正；正文的步驟或指令改了，順便檢查 prompt 要不要一起改。建議 prompt 不能清空（給 null 會被拒絕）；舊的流程或經驗還沒有 prompt 時，可以照 content-guide.md 補上。`

- [ ] **Step 8：hands-organize**

- description 的觸發說法加「幫舊的流程和經驗補建議 prompt」，英文句改成 `Use when the user asks to organize, deduplicate, merge or review stale hands memories, or to backfill suggested prompts.`
- 整併請求範例的 `memory` 加 `"suggested_prompt": "..."`。
- 「整併」那一點加：`整併成流程或經驗時，memory 必須帶合併後的 suggested_prompt。`
- 在 `## 無人值守（排程觸發）時` 之前加一節：

```text
## 補建議 prompt

使用者要求幫舊成果補建議 prompt（例如「幫舊的流程和經驗補建議 prompt」）時：

1. 找出缺 prompt 的成果：依類型逐頁列出（`{"kind": "procedure", "limit": 50, "offset": 0}`，experience 同樣做），再用 get（maintenance）讀全文；`suggested_prompt` 為 null 的就是要補的。
2. 依全文與 content-guide.md 的「建議 prompt 寫法」寫 prompt；正文沒有支持的步驟不寫。正文不足以寫出可以照做的指令時，不補，列入回報。
3. 先挑 3 筆，把標題與寫好的 prompt 給使用者看，等使用者同意寫法再繼續。使用者要求改寫法時，照新寫法重寫這 3 筆再確認。
4. 逐筆 PATCH：`changes` 只放 `suggested_prompt`，`change_reason` 寫「補建議 prompt：依全文整理」；不改其他欄位、依據與驗證狀態。每筆用新的 request_id，`expected_revision` 用剛讀到的版次。
5. 回報：補了幾筆、哪些沒補與原因、失敗項目；同步狀態照上面的方式查。
```

- 「無人值守」那一節最後加：`補建議 prompt 要先經使用者確認寫法，無人值守時不做。`

- [ ] **Step 9：版本 0.3.0**

`pyproject.toml` 的 `version = "0.3.0"`；`src/hands/__init__.py` 的 `__version__ = "0.3.0"`。

- [ ] **Step 10：確認測試通過並提交**

Run: `.venv/Scripts/python.exe -m pytest -q`
Expected: 全部 PASS（安裝測試會把新的 skill 文字裝進隔離目錄）

```bash
git add skills pyproject.toml src/hands/__init__.py
git commit -m "skill：建議 prompt 的寫法、載入與補寫；版本 0.3.0" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7：文件

**Files:** `docs/dev/specs/2026-12-12-web-viewer-design.md`、`docs/dev/api-contract.md`、`docs/dev/engineering-decisions.md`、`README.md`、`docs/operations.md`、`docs/dev/risks.md`

- [ ] **Step 1：網頁畫面設計**：「頂部」那一點後面加「（0.3.0 起改為只顯示成果筆數，見 [建議 prompt 設計](2026-12-12-suggested-prompt-design.md)）」。
- [ ] **Step 2：api-contract**：標題的工具版本改 0.3.0；「成果欄位」表在 `verification_status` 後加 `suggested_prompt` 一列（新增時：流程、經驗必填；規則：≤2000 字、可多行、有帶不可空白、更新時不能給 `null`）；讀取表的 `v1/get` 與 `revisions/{rev}` 註明回傳 `suggested_prompt`，`v1/find` 的摘要不含它。
- [ ] **Step 3：engineering-decisions 加 E60**：建議 prompt 欄位（使用者決定 2026-12-12）——schema 3、規則表、快照格式 2、搜尋權重、find 摘要不含 prompt 的理由（任務計次）、網頁頂部只顯示 SQLite 成果筆數；`Schema規劃.md` 的欄位清單不含此欄，以 E60 為準。
- [ ] **Step 4：README、operations、risks**：README 的功能說明加建議 prompt；operations 的「網頁畫面」加「可以複製建議 prompt」，並加「0.3.0 會把資料庫升到第 3 版（先備份到 data/backup/），之後 0.2.x 無法開啟」；risks 的版本與「既有成果沒有 prompt、跨版本還原快照」兩點。
- [ ] **Step 5：提交**

```bash
git add docs README.md
git commit -m "文件：建議 prompt（E60）、API 契約與操作說明" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8：驗證、證據與 PROGRESS

- [ ] **Step 1：全部測試**：`.venv/Scripts/python.exe -m pytest -q`，記下總數。
- [ ] **Step 2：遷移演練**：用 sqlite3 的 backup API 把正式資料庫複製到 scratchpad 的隔離目錄（只讀正式檔），用開發環境的 `schema.ensure_current` 遷移；比對遷移前後六張內容表的筆數、`PRAGMA quick_check`、`data_version`，並確認 `suggested_prompt` 全部是 NULL。證據只記筆數。
- [ ] **Step 3：瀏覽器實測（合成資料）**：
  - 環境：scratchpad 下的隔離 HANDS_HOME、另一個埠、關閉同步；用開發環境的 CLI 啟動服務。
  - 資料：用 API 新增一筆有多行 prompt 的流程、一筆偏好（沒有 prompt）、一筆經驗（再用 sqlite3 把 prompt 設為 NULL，模擬升級前的舊資料），並把流程的 prompt 改一次。
  - 檢查：頂部只顯示筆數；prompt 照換行顯示；按「複製」顯示「已複製」，剪貼簿內容與 prompt 相同（先保存剪貼簿的文字，檢查完還原）；複製失敗時選取文字並提示；經驗顯示「還沒有建議 prompt。」；偏好不顯示區塊；版本歷史出現「改了：建議 prompt」；420px 窄視窗；console 沒有錯誤。
- [ ] **Step 4：證據**：新增 `docs/dev/evidence/2026-12-13-suggested-prompt.md`（實測跨過午夜，以實測日期命名；環境、測試數、遷移演練筆數、實測結果表、界線：skill 宿主驗證要等正式環境更新、既有成果尚未補），evidence README 加一列。
- [ ] **Step 5：PROGRESS**：決策表加「建議 prompt（2026-12-12）」；E01–E60；測試數；工具版本 0.3.0（尚未發布到正式環境）；「下一步」寫明：推送與合併、更新正式環境、補既有成果、skill 宿主驗證。
- [ ] **Step 6：最後檢查與提交**：私人詞掃描；`git status` 乾淨；提交「證據：建議 prompt 的測試與實測」。

## 自我檢查（寫計畫時）

- 設計的每一節都有對應：資料（Task 1）、規則與版本（Task 2）、搜尋（Task 3）、API（Task 4、Task 7）、畫面（Task 5）、skill（Task 6）、既有成果（Task 6 的 hands-organize；實際補寫在發布後另外詢問）、測試（各 Task 與 Task 8）。
- 名稱一致：`suggested_prompt`、`PROMPT_REQUIRED_KINDS`、`has_column`、`DDL_V3`、`renderPrompt`、`copyPrompt`、`PROMPT_KINDS`。
- 推送、合併與更新正式環境不在本計畫內，做完後另外詢問使用者。
