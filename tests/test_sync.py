"""一致快照、manifest、commit／push、還原、push 失敗補推（全部使用隔離的本機 Git 遠端）。"""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

import pytest

from hands.core.service import HandsCore
from hands.sync import git, repo, snapshot
from hands.sync.worker import SyncWorker
from helpers import memory, rid


def run(cwd, *args):
    result = git.run_git(cwd, *args)
    assert result.ok, result.output
    return result.stdout


@pytest.fixture
def remote(tmp_path) -> Path:
    bare = tmp_path / "remote.git"
    run(None, "init", "--bare", "-b", "main", str(bare))
    return bare


@pytest.fixture
def data_repo(tmp_path, remote) -> Path:
    path = tmp_path / "agents-neuron-hands-memory-v2"
    repo.clone(str(remote), path)
    run(path, "config", "user.name", "hands-test")
    run(path, "config", "user.email", "hands-test@example.invalid")
    repo.ensure_structure(path, "main")
    return path


def make_worker(db_path, data_repo, tmp_path, **kwargs) -> SyncWorker:
    return SyncWorker(
        db_path=db_path,
        repo_dir=data_repo,
        state_file=tmp_path / "state" / "sync-state.json",
        lock_file=tmp_path / "state" / "sync.lock",
        debounce=kwargs.pop("debounce", 0.05),
        retry_initial=kwargs.pop("retry_initial", 0.2),
        retry_max=kwargs.pop("retry_max", 1.0),
        **kwargs,
    )


def remote_head(remote: Path) -> str | None:
    result = git.run_git(remote, "rev-parse", "--verify", "--quiet", "refs/heads/main")
    return result.stdout if result.ok else None


def test_save_snapshot_commit_and_push(core, db_path, data_repo, remote, tmp_path):
    core.create(memory())
    worker = make_worker(db_path, data_repo, tmp_path)
    outcome = worker.run_once()
    assert outcome["error"] is None and outcome["push"]["ok"] is True
    manifest = snapshot.verify_snapshot(data_repo / "snapshots")
    assert manifest["data_version"] == 1 and manifest["counts"]["memories"] == 1
    assert remote_head(remote) == git.head_commit(data_repo)
    log = run(remote, "log", "--format=%s", "main")
    assert "hands 快照：資料版本 1" in log
    status = worker.status()
    assert status["state"] == "synced" and status["pending_push"] is False


def test_no_new_commit_when_nothing_changed(core, db_path, data_repo, tmp_path):
    core.create(memory())
    worker = make_worker(db_path, data_repo, tmp_path)
    worker.run_once()
    head = git.head_commit(data_repo)
    outcome = worker.run_once()
    assert outcome["commit"] is None and git.head_commit(data_repo) == head


def test_restore_from_snapshot_reproduces_data(core, db_path, data_repo, tmp_path):
    first = core.create(memory())["id"]
    core.update(first, {"request_id": rid(), "expected_revision": 1, "changes": {"title": "第二版"}, "change_reason": "修正"})
    make_worker(db_path, data_repo, tmp_path).run_once()
    target = tmp_path / "new-machine" / "hands.sqlite"
    manifest = snapshot.restore_snapshot(data_repo / "snapshots", target)
    restored = HandsCore(target)
    item = restored.get({"ids": [first], "purpose": "maintenance"})["items"][0]
    assert item["title"] == "第二版" and item["current_revision"] == 2 and item["sources"]
    assert manifest["data_version"] == restored.data_version() == 2
    conn = sqlite3.connect(target)
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("SELECT COUNT(*) FROM memory_revisions").fetchone()[0] == 2
    conn.close()
    with pytest.raises(Exception):
        snapshot.restore_snapshot(data_repo / "snapshots", target)  # 已有工作庫時拒絕覆蓋


def test_tampered_snapshot_is_rejected(core, db_path, data_repo, tmp_path):
    core.create(memory())
    make_worker(db_path, data_repo, tmp_path).run_once()
    snap = data_repo / "snapshots" / "hands.sqlite"
    snap.write_bytes(snap.read_bytes()[:-10] + b"0123456789")
    with pytest.raises(Exception) as exc:
        snapshot.verify_snapshot(data_repo / "snapshots")
    assert "sha256" in str(exc.value)


def test_push_failure_keeps_local_save_and_repushes_later(core, db_path, data_repo, remote, tmp_path):
    run(data_repo, "remote", "set-url", "origin", str(tmp_path / "missing-remote.git"))
    mid = core.create(memory())["id"]
    worker = make_worker(db_path, data_repo, tmp_path)
    outcome = worker.run_once()
    assert outcome["push"]["ok"] is False and outcome["commit"] is not None
    status = worker.status()
    assert status["pending_push"] is True and status["state"] == "pending_push"
    assert status["last_error_code"] == "remote_missing"
    # 本機成果與本機快照提交都保留
    assert core.get({"ids": [mid], "purpose": "maintenance"})["items"][0]["id"] == mid
    assert remote_head(remote) is None
    run(data_repo, "remote", "set-url", "origin", str(remote))
    retry = worker.run_once()
    assert retry["push"]["ok"] is True
    assert worker.status()["pending_push"] is False and remote_head(remote) == git.head_commit(data_repo)


def test_diverged_remote_is_not_force_pushed(core, db_path, data_repo, remote, tmp_path):
    core.create(memory())
    worker = make_worker(db_path, data_repo, tmp_path)
    worker.run_once()
    other = tmp_path / "other-machine"
    run(None, "clone", str(remote), str(other))
    run(other, "config", "user.name", "other")
    run(other, "config", "user.email", "other@example.invalid")
    (other / "note.txt").write_text("另一台電腦的提交", encoding="utf-8")
    run(other, "add", "note.txt")
    run(other, "commit", "-m", "other machine")
    run(other, "push", "origin", "main")
    other_head = remote_head(remote)
    core.create(memory(content_md="## 做法\n第二筆。"))
    outcome = worker.run_once()
    assert outcome["push"]["ok"] is False and outcome["push"]["code"] == "remote_diverged"
    assert remote_head(remote) == other_head  # 沒有被強制覆蓋
    assert worker.status()["pending_push"] is True


def test_background_worker_debounces_and_reports(core, db_path, data_repo, remote, tmp_path):
    worker = make_worker(db_path, data_repo, tmp_path, debounce=0.3)
    core.on_change = worker.request
    worker.start()
    try:
        for i in range(5):
            core.create(memory(content_md=f"## 做法\n第 {i} 筆。"))
        status = worker.wait(core.data_version(), timeout=30)
        assert status["state"] == "synced", status
        assert status["last_snapshot_data_version"] == 5
        commits = run(data_repo, "log", "--format=%s").splitlines()
        snapshot_commits = [c for c in commits if c.startswith("hands 快照")]
        assert 1 <= len(snapshot_commits) < 5  # 連續保存被合併
        assert remote_head(remote) == git.head_commit(data_repo)
    finally:
        worker.stop()


def test_worker_retries_failed_push_automatically(core, db_path, data_repo, remote, tmp_path):
    run(data_repo, "remote", "set-url", "origin", str(tmp_path / "offline.git"))
    worker = make_worker(db_path, data_repo, tmp_path, retry_initial=0.3)
    core.on_change = worker.request
    worker.start()
    try:
        core.create(memory())
        deadline = time.time() + 20
        while time.time() < deadline and not worker.status()["pending_push"]:
            time.sleep(0.1)
        assert worker.status()["pending_push"] is True
        run(data_repo, "remote", "set-url", "origin", str(remote))
        deadline = time.time() + 20
        while time.time() < deadline and worker.status()["pending_push"]:
            time.sleep(0.1)
        assert worker.status()["pending_push"] is False
        assert remote_head(remote) == git.head_commit(data_repo)
    finally:
        worker.stop()


def test_worker_catches_up_after_missed_sync(core, db_path, data_repo, tmp_path):
    core.create(memory())  # 保存時沒有同步工作者（例如服務在同步前就關閉）
    worker = make_worker(db_path, data_repo, tmp_path)
    worker.start()
    try:
        status = worker.wait(1, timeout=20)
        assert status["last_snapshot_data_version"] == 1 and status["state"] == "synced"
    finally:
        worker.stop()


def test_snapshots_stay_consistent_during_concurrent_writes(core, db_path, data_repo, tmp_path):
    worker = make_worker(db_path, data_repo, tmp_path)
    stop = threading.Event()

    def writer():
        i = 0
        while not stop.is_set():
            core.create(memory(content_md=f"## 做法\n並行第 {i} 筆。"))
            i += 1

    thread = threading.Thread(target=writer)
    thread.start()
    try:
        for _ in range(5):
            worker.run_once(push=False)
            manifest = snapshot.verify_snapshot(data_repo / "snapshots")  # 雜湊、版本、筆數一致
            conn = sqlite3.connect(data_repo / "snapshots" / "hands.sqlite")
            n = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
            conn.close()
            assert n == manifest["counts"]["memories"] == manifest["data_version"]
    finally:
        stop.set()
        thread.join()


def test_recognize_rules(tmp_path, data_repo, remote):
    assert repo.recognize(tmp_path / "nothing", str(remote))["state"] == "missing"
    empty = tmp_path / "empty"
    empty.mkdir()
    assert repo.recognize(empty, str(remote))["state"] == "empty_dir"
    junk = tmp_path / "junk"
    junk.mkdir()
    (junk / "a.txt").write_text("x", encoding="utf-8")
    assert repo.recognize(junk, str(remote))["state"] == "unrecognized"
    assert repo.recognize(data_repo, str(remote))["state"] == "repo"


def test_status_reports_only_the_remote_host(db_path, data_repo, tmp_path):
    # 本機 bare 遠端沒有主機；改成其他網址後只回報主機名稱（只讀網址，不推送）。
    assert make_worker(db_path, data_repo, tmp_path).status()["remote_host"] is None
    run(data_repo, "remote", "set-url", "origin", "https://user:s3cret-token@git.example.com/acme/hands-memory.git")
    status = make_worker(db_path, data_repo, tmp_path).status()
    assert status["remote_host"] == "git.example.com"
    assert "s3cret" not in repr(status)
    run(data_repo, "remote", "set-url", "origin", "https://github.com/acme/hands-memory.git")
    assert make_worker(db_path, data_repo, tmp_path).status()["remote_host"] == "github.com"
