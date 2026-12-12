"""後續能力：S06 歷史與單筆還原、S09 整併、S08 批次進度、schema 遷移。"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hands.api.app import create_app
from hands.core.service import HandsCore
from hands.errors import InvalidInput, NotFound, VersionConflict
from hands.storage import schema
from helpers import memory, rid, source


def upd(core, mid, rev, changes=None, reason="修正", sources=None):
    payload = {"request_id": rid(), "expected_revision": rev, "change_reason": reason}
    if changes:
        payload["changes"] = changes
    if sources:
        payload["sources"] = sources
    return core.update(mid, payload)


# ---------------------------------------------------------------------- S06


def test_revision_history_and_detail(core):
    mid = core.create(memory(sources=[source("sess-A")]))["id"]
    upd(core, mid, 1, {"summary": "第二版摘要"}, "補充 Content-Type", sources=[source("sess-B")])
    upd(core, mid, 2, {"status": "disabled"}, "改用新流程")
    history = core.revisions(mid)
    assert history["current_revision"] == 3 and [i["revision"] for i in history["items"]] == [1, 2, 3]
    assert history["items"][1]["changed_fields"] == ["summary"] and history["items"][2]["changed_fields"] == ["status"]
    assert [s["session_id"] for s in history["items"][1]["sources"]] == ["sess-A", "sess-B"]
    first = core.revision(mid, 1)
    assert first["content"]["summary"].startswith("在 Windows") and first["is_current"] is False
    assert first["content"]["domain"]["code"] == "engineering" and first["sources"][0]["session_id"] == "sess-A"
    with pytest.raises(NotFound):
        core.revision(mid, 9)


def test_restore_creates_new_revision_and_keeps_history(core):
    mid = core.create(memory(sources=[source("sess-A")]))["id"]
    upd(core, mid, 1, {"summary": "錯誤的修改", "keywords": ["錯"]}, "誤改", sources=[source("sess-B")])
    upd(core, mid, 2, {"status": "disabled"}, "暫時停用")
    request = {"request_id": rid(), "expected_revision": 3, "revision": 1, "change_reason": "使用者確認第 1 版才正確"}
    result = core.restore(mid, request)
    assert result["result"] == "restored" and result["revision"] == 4 and result["restored_from"] == 1
    assert set(result["changed_fields"]) == {"summary", "keywords"}
    item = core.get({"ids": [mid], "purpose": "maintenance"})["items"][0]
    assert item["summary"].startswith("在 Windows") and item["status"] == "disabled"  # 啟停狀態維持目前值
    assert [s["session_id"] for s in item["sources"]] == ["sess-A"]  # 還原後依據第 1 版的來源
    history = core.revisions(mid)["items"]
    assert len(history) == 4 and history[3]["change_reason"] == "還原至第 1 版：使用者確認第 1 版才正確"
    again = core.restore(mid, dict(request))
    assert again["replayed"] is True and core.revisions(mid)["current_revision"] == 4
    same = core.restore(mid, {"request_id": rid(), "expected_revision": 4, "revision": 1, "change_reason": "再按一次"})
    assert same["result"] == "no_change"
    with pytest.raises(VersionConflict):
        core.restore(mid, {"request_id": rid(), "expected_revision": 2, "revision": 1, "change_reason": "過時"})
    with pytest.raises(NotFound):
        core.restore(mid, {"request_id": rid(), "expected_revision": 4, "revision": 99, "change_reason": "不存在"})


# ---------------------------------------------------------------------- S09


def merged_payload(a, b, **overrides):
    body = {
        "request_id": rid(),
        "memory": {
            "title": "含中文請求一律寫成 UTF-8 檔案再送出",
            "summary": "整併兩筆相近經驗：命令列中文不可靠，改用檔案或標準輸入。",
            "keywords": ["UTF-8", "碼頁", "curl", "heredoc"],
            "kind": "standard",
            "domain": "engineering",
            "content_md": "## 規範\n含非 ASCII 的請求內容一律以 UTF-8 檔案或標準輸入送出。",
            "applies_when": "Windows 主機呼叫本機 API 時。",
            "basis": "observation",
        },
        "replaces": [{"id": a, "expected_revision": 1}, {"id": b, "expected_revision": 1}],
        "change_reason": "與另一筆重複，整併為規範",
    }
    body.update(overrides)
    return body


def test_merge_is_atomic_and_traceable(core):
    a = core.create(memory(sources=[source("sess-A")]))["id"]
    b = core.create(memory(content_md="## 做法\n用 heredoc 從標準輸入送出。", sources=[source("sess-B")]))["id"]
    payload = merged_payload(a, b)
    result = core.merge(payload)
    assert result["result"] == "merged" and [d["revision"] for d in result["disabled"]] == [2, 2]
    new = core.get({"ids": [result["id"]], "purpose": "maintenance"})["items"][0]
    assert {r["to"] for r in new["relations"]["outgoing"]} == {a, b}
    assert sorted(s["session_id"] for s in new["sources"]) == ["sess-A", "sess-B"]  # 沿用原成果來源
    olds = core.get({"ids": [a, b], "purpose": "maintenance"})["items"]
    assert all(o["status"] == "disabled" for o in olds)
    assert core.revisions(a)["items"][-1]["change_reason"] == f"併入 {result['id']}：與另一筆重複，整併為規範"
    assert core.revisions(result["id"])["items"][0]["change_reason"] == "整併既有成果：與另一筆重複，整併為規範"
    assert core.merge(dict(payload))["replayed"] is True
    found = core.find({"query": "UTF-8"})
    assert [i["id"] for i in found["items"]] == [result["id"]]  # 被取代的成果不再出現在任務查找


def test_merge_failure_writes_nothing(core, db_path):
    a = core.create(memory())["id"]
    b = core.create(memory(content_md="## 做法\n第二筆。"))["id"]
    upd(core, b, 1, {"title": "已被別人改過"})
    before = core.data_version()
    with pytest.raises(VersionConflict):
        core.merge(merged_payload(a, b))
    assert core.data_version() == before
    conn = sqlite3.connect(db_path)
    assert conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0] == 2
    assert conn.execute("SELECT status FROM memories WHERE id = ?", (a,)).fetchone()[0] == "active"
    conn.close()
    same_as_a = merged_payload(a, b)
    same_as_a["replaces"][1]["expected_revision"] = 2
    same_as_a["memory"].update(kind="procedure", content_md=memory()["content_md"], applies_when=memory()["applies_when"])
    with pytest.raises(InvalidInput):
        core.merge(same_as_a)


# ---------------------------------------------------------------------- S08


def test_batch_progress_resume_and_skip_processed(core):
    items = [
        {"agent_tool": "claude-code", "session_id": "s1", "session_title": "部署", "fingerprint": "100-1"},
        {"agent_tool": "claude-code", "session_id": "s2", "fingerprint": "200-1"},
        {"agent_tool": "claude-code", "session_id": "s3", "fingerprint": "300-1"},
    ]
    request = {"request_id": rid(), "title": "2026-12-09 的對話", "scope": {"since": "2026-12-09"}, "items": items}
    job = core.batches.create(request)
    assert job["counts"]["pending"] == 3 and job["state"] == "open" and job["next"]["session_id"] == "s1"
    assert core.batches.create(dict(request))["id"] == job["id"]  # 重送不重複建立
    core.batches.update_item(job["id"], {"agent_tool": "claude-code", "session_id": "s1", "status": "running"})
    done = core.batches.update_item(
        job["id"], {"agent_tool": "claude-code", "session_id": "s1", "status": "done", "result": {"created": ["M1"], "updated": [], "skipped": 2}}
    )
    assert done["item"]["attempts"] == 1 and done["job"]["next"]["session_id"] == "s2"
    with pytest.raises(InvalidInput):
        core.batches.update_item(job["id"], {"agent_tool": "claude-code", "session_id": "s2", "status": "failed"})
    core.batches.update_item(job["id"], {"agent_tool": "claude-code", "session_id": "s2", "status": "failed", "error": "紀錄檔讀取失敗"})
    # 「中斷」後重新讀取：從未完成的項目接續
    resumed = HandsCore(core.db_path).batches.get(job["id"])
    assert resumed["counts"] == {"pending": 1, "running": 0, "done": 1, "failed": 1, "skipped": 0, "total": 3}
    assert resumed["next"]["session_id"] == "s2" and resumed["state"] == "open"
    core.batches.update_item(job["id"], {"agent_tool": "claude-code", "session_id": "s2", "status": "done"})
    core.batches.update_item(job["id"], {"agent_tool": "claude-code", "session_id": "s3", "status": "skipped", "result": {"reason": "沒有值得保存的內容"}})
    assert core.batches.get(job["id"])["state"] == "completed"
    # 下一個批次：內容沒變的 session 自動略過，有新內容的重新處理
    nxt = core.batches.create(
        {"request_id": rid(), "title": "再跑一次", "items": [dict(items[0]), dict(items[1], fingerprint="250-2"), dict(items[2])]}
    )
    status = {i["session_id"]: i["status"] for i in nxt["items"]}
    assert status == {"s1": "skipped", "s2": "pending", "s3": "pending"}
    assert nxt["items"][0]["result"]["reason"] == "already_processed"
    assert core.data_version() == 0  # 進度屬運作資料，不增加資料版本、不觸發同步
    assert len(core.batches.list()["items"]) == 2


# ---------------------------------------------------------------------- 遷移


def test_schema_v1_database_is_backed_up_and_migrated(db_path, tmp_path):
    core = HandsCore(db_path)
    mid = core.create(memory())["id"]
    conn = sqlite3.connect(db_path)
    for table in ("ops_batch_items", "ops_batch_jobs", "ops_session_progress"):
        conn.execute(f"DROP TABLE {table}")
    conn.execute("ALTER TABLE memories DROP COLUMN suggested_prompt")
    conn.execute("UPDATE ops_meta SET value = '1' WHERE key = 'schema_version'")
    conn.commit()
    conn.close()
    assert schema.open_checked(db_path)["schema_version"] == 1
    result = schema.ensure_current(db_path, tmp_path / "backup")
    assert result["schema_version"] == schema.SCHEMA_VERSION and result["migrated"]
    backup = Path(result["backup"])
    assert backup.exists() and schema.open_checked(backup)["schema_version"] == 1
    assert HandsCore(db_path).get({"ids": [mid], "purpose": "maintenance"})["items"][0]["id"] == mid
    assert schema.ensure_current(db_path, tmp_path / "backup")["migrated"] == []
    # 另一個程序以過時的版本資訊再遷移一次：交易內重讀版本後直接略過，不報錯。
    conn = sqlite3.connect(db_path)
    try:
        assert schema.migrate(conn, 1) == []
    finally:
        conn.close()


# ---------------------------------------------------------------------- API


def test_followup_endpoints(core):
    client = TestClient(create_app(core), base_url="http://127.0.0.1")
    mid = core.create(memory())["id"]
    upd(core, mid, 1, {"summary": "改過"})
    assert client.get(f"/v1/memories/{mid}/revisions").json()["current_revision"] == 2
    assert client.get(f"/v1/memories/{mid}/revisions/1").json()["content"]["summary"].startswith("在 Windows")
    restored = client.post(f"/v1/memories/{mid}/restore", json={"request_id": rid(), "expected_revision": 2, "revision": 1, "change_reason": "回復"})
    assert restored.status_code == 200 and restored.json()["revision"] == 3
    b = core.create(memory(content_md="## 做法\n另一筆。"))["id"]
    merged = client.post("/v1/merge", json=merged_payload(mid, b) | {"replaces": [{"id": mid, "expected_revision": 3}, {"id": b, "expected_revision": 1}]})
    assert merged.status_code == 201 and merged.json()["result"] == "merged"
    job = client.post("/v1/batches", json={"request_id": rid(), "title": "測試", "items": [{"agent_tool": "claude-code", "session_id": "x1"}]})
    assert job.status_code == 201
    job_id = job.json()["id"]
    item = client.patch(f"/v1/batches/{job_id}/items", json={"agent_tool": "claude-code", "session_id": "x1", "status": "done"})
    assert item.json()["job"]["state"] == "completed"
    assert client.get("/v1/batches").json()["items"][0]["id"] == job_id
    assert client.get("/v1/batches/BNOPE00000000").status_code == 404
