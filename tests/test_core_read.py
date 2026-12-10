"""讀取、任務載入計次與重送去重。"""

from __future__ import annotations

import sqlite3

import pytest

from hands.core.service import HandsCore
from hands.errors import InvalidInput
from helpers import memory, rid


def use_count(db_path, mid):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute("SELECT use_count, current_revision, updated_at FROM memories WHERE id = ?", (mid,)).fetchone()
    finally:
        conn.close()


def test_task_load_counts_once_and_returns_full_record(core, db_path):
    mid = core.create(memory())["id"]
    before = use_count(db_path, mid)
    request = rid()
    result = core.get({"ids": [mid], "purpose": "task", "request_id": request})
    item = result["items"][0]
    assert item["content_md"].startswith("## 目標") and item["use_count"] == 1
    assert item["sources"][0]["session_id"] == "sess-0001" and item["current_revision"] == 1
    assert item["domain"]["name"] == "工程"
    assert result["counted"] == [mid] and result["already_counted"] == []
    after = use_count(db_path, mid)
    assert after[0] == 1 and after[1] == before[1] and after[2] == before[2]  # 不改版本與 updated_at
    assert core.data_version() == 1  # 計次不增加資料版本


def test_resend_of_same_logical_request_is_not_counted_twice(core, db_path):
    mid = core.create(memory())["id"]
    request = rid()
    core.get({"ids": [mid], "purpose": "task", "request_id": request})
    again = core.get({"ids": [mid], "purpose": "task", "request_id": request})
    assert again["items"][0]["use_count"] == 1 and again["already_counted"] == [mid] and again["counted"] == []
    restarted = HandsCore(db_path)
    after_restart = restarted.get({"ids": [mid], "purpose": "task", "request_id": request})
    assert after_restart["items"][0]["use_count"] == 1
    new_request = core.get({"ids": [mid], "purpose": "task", "request_id": rid()})
    assert new_request["items"][0]["use_count"] == 2  # 新的主動載入可以另計


def test_duplicate_ids_in_one_request_count_once(core):
    mid = core.create(memory())["id"]
    result = core.get({"ids": [mid, mid, mid], "purpose": "task", "request_id": rid()})
    assert len(result["items"]) == 1 and result["items"][0]["use_count"] == 1


def test_batch_load_counts_each_memory_and_skips_missing(core):
    a = core.create(memory())["id"]
    b = core.create(memory(content_md="## 具體做法\n第二筆。"))["id"]
    request = rid()
    result = core.get({"ids": [a, "MMISSING00001", b], "purpose": "task", "request_id": request})
    assert [i["id"] for i in result["items"]] == [a, b]
    assert result["not_found"] == ["MMISSING00001"] and sorted(result["counted"]) == sorted([a, b])


def test_retry_of_partial_request_only_counts_new_successes(core):
    a = core.create(memory())["id"]
    request = rid()
    first = core.get({"ids": [a, "MLATER0000001"], "purpose": "task", "request_id": request})
    assert first["counted"] == [a]
    b = core.create(memory(content_md="## 具體做法\n稍後才保存的成果。"))["id"]
    retry = core.get({"ids": [a, b], "purpose": "task", "request_id": request})
    assert retry["counted"] == [b] and retry["already_counted"] == [a]
    counts = {i["id"]: i["use_count"] for i in retry["items"]}
    assert counts == {a: 1, b: 1}


def test_maintenance_read_and_find_do_not_count(core, db_path):
    mid = core.create(memory())["id"]
    core.get({"ids": [mid], "purpose": "maintenance"})
    core.find({"query": "curl"})
    core.overview()
    assert use_count(db_path, mid)[0] == 0


def test_task_load_excludes_disabled_but_maintenance_can_read(core):
    mid = core.create(memory())["id"]
    core.update(mid, {"request_id": rid(), "expected_revision": 1, "changes": {"status": "disabled"}, "change_reason": "過時"})
    task = core.get({"ids": [mid], "purpose": "task", "request_id": rid()})
    assert task["items"] == [] and task["unavailable"] == [{"id": mid, "status": "disabled"}]
    maint = core.get({"ids": [mid], "purpose": "maintenance"})
    assert maint["items"][0]["status"] == "disabled" and maint["items"][0]["use_count"] == 0


def test_task_load_requires_request_id(core):
    mid = core.create(memory())["id"]
    with pytest.raises(InvalidInput):
        core.get({"ids": [mid], "purpose": "task"})
    with pytest.raises(InvalidInput):
        core.get({"ids": [mid], "purpose": "browse"})


def test_overview_respects_scope(core):
    a = core.create(memory())["id"]
    core.create(memory(kind="preference", domain=None, content_md="## 偏好\n回覆用繁體中文。", applies_when="所有對話。", basis="user_directive"))
    core.update(a, {"request_id": rid(), "expected_revision": 1, "changes": {"status": "disabled"}, "change_reason": "停用"})
    active = core.overview()
    assert active["total"] == 1 and active["by_kind"]["preference"] == 1 and "by_status" not in active
    assert next(d for d in active["by_domain"] if d["code"] is None)["count"] == 1
    maint = core.overview({"include_disabled": True})
    assert maint["total"] == 2 and maint["by_status"] == {"active": 1, "disabled": 1}
