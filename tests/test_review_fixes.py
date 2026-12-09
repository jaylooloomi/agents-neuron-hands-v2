"""程式審查發現的問題之回歸測試：提交失敗重試、換工作庫重新快照、過期 pid、快取關聯、還原領域、交易回滾、批次指紋。"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from hands.cli import service
from hands.errors import InvalidInput
from hands.paths import HomeLayout
from hands.storage import db
from hands.sync import git, snapshot
from hands.util import atomic_write_json
from helpers import memory, rid
from test_sync import data_repo, make_worker, remote, remote_head  # noqa: F401  （共用隔離 Git fixture）


def test_commit_failure_is_retried_instead_of_reported_synced(core, db_path, data_repo, remote, tmp_path, monkeypatch):
    core.create(memory())
    worker = make_worker(db_path, data_repo, tmp_path)
    real_commit = git.commit_paths
    monkeypatch.setattr(git, "commit_paths", lambda *a, **k: (None, "git commit 失敗：index.lock 存在"))
    failed = worker.run_once()
    assert failed["error"] and failed["commit"] is None
    status = worker.status()
    assert status["pending_snapshot"] is True and status["state"] != "synced"
    assert status["last_snapshot_data_version"] < 1  # 沒有提交成功就不算已快照

    monkeypatch.setattr(git, "commit_paths", real_commit)
    retried = worker.run_once()
    assert retried["error"] is None and retried["commit"] is not None
    assert remote_head(remote) == git.head_commit(data_repo)
    assert worker.status()["state"] == "synced"


def test_replaced_database_with_same_data_version_is_snapshotted(core, db_path, data_repo, tmp_path):
    core.create(memory())
    worker = make_worker(db_path, data_repo, tmp_path)
    first = worker.run_once()
    assert first["commit"] is not None
    with sqlite3.connect(db_path) as conn:  # 模擬換成另一個工作庫：db_uuid 不同、資料版本相同
        conn.execute("UPDATE ops_meta SET value = 'another-db' WHERE key = 'db_uuid'")
    second = worker.run_once()
    assert second["commit"] is not None
    assert snapshot.verify_snapshot(data_repo / "snapshots")["db_uuid"] == "another-db"


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def test_reused_pid_is_not_treated_as_the_service(tmp_path):
    me = os.getpid()
    assert service.process_started_at(me) is not None
    fresh = {"pid": me, "started_at": _iso(datetime.now(timezone.utc))}
    assert service.service_pid_alive(fresh) is True
    # service.json 記錄的啟動時間早於這個程序建立：代表 pid 已被重用
    stale = {"pid": me, "started_at": _iso(datetime.now(timezone.utc) - timedelta(days=1))}
    assert service.service_pid_alive(stale) is False


def test_force_stop_never_kills_a_process_that_reused_the_pid(tmp_path):
    layout = HomeLayout(tmp_path / "home")
    layout.ensure_dirs()
    atomic_write_json(
        layout.service_file,
        {
            "pid": os.getpid(),
            "base_url": "http://127.0.0.1:9",
            "token": "x",
            "started_at": _iso(datetime.now(timezone.utc) - timedelta(days=1)),
        },
    )
    result = service.stop(layout, force=True, timeout=1)
    assert result["stopped"] is False and not layout.service_file.exists()
    assert service.pid_alive(os.getpid())  # 測試程序本身仍在


def test_new_relation_refreshes_target_incoming_relations(core):
    first = core.create(memory())["id"]
    before = core.get({"ids": [first], "purpose": "maintenance"})["items"][0]
    assert before["relations"]["incoming"] == []
    second = core.create(
        memory(title="新的做法", content_md="## 具體做法\n改用新流程。", relations=[{"type": "derived_from", "to": first}])
    )["id"]
    after = core.get({"ids": [first], "purpose": "maintenance"})["items"][0]
    assert after["relations"]["incoming"] == [{"type": "derived_from", "from": second}]


def test_restore_keeps_current_domain_when_old_domain_disabled(core, db_path):
    mid = core.create(memory(domain="research"))["id"]
    core.update(
        mid,
        {"request_id": rid(), "expected_revision": 1, "changes": {"title": "第二版", "domain": "engineering"}, "change_reason": "改領域"},
    )
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE domains SET status = 'disabled' WHERE code = 'research'")
    core.cache.clear()
    restored = core.restore(mid, {"request_id": rid(), "expected_revision": 2, "revision": 1, "change_reason": "回到原標題"})
    assert restored["result"] == "restored" and restored["notes"]
    item = core.get({"ids": [mid], "purpose": "maintenance"})["items"][0]
    assert item["title"] != "第二版" and item["domain"]["code"] == "engineering"


def test_write_txn_keeps_original_error_after_sqlite_auto_rollback(db_path):
    conn = db.connect(db_path)
    try:
        with pytest.raises(ValueError, match="原本的錯誤"):
            with db.write_txn(conn):
                conn.execute("ROLLBACK")  # 模擬 SQLite 已自動回滾
                raise ValueError("原本的錯誤")
    finally:
        conn.close()


def test_batch_update_rejects_oversized_fingerprint(core):
    job = core.batches.create(
        {"request_id": rid(), "title": "批次", "items": [{"agent_tool": "claude-code", "session_id": "s1", "fingerprint": "1-1"}]}
    )
    for bad in ("x" * 201, 123):
        with pytest.raises(InvalidInput):
            core.batches.update_item(job["id"], {"agent_tool": "claude-code", "session_id": "s1", "status": "running", "fingerprint": bad})
