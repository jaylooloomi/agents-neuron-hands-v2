"""並行寫入：執行緒與多程序同時寫同一個 SQLite，不遺失、不重複、不虛報。"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import textwrap
import threading
from pathlib import Path

from hands.core.service import HandsCore
from hands.errors import VersionConflict
from helpers import memory, rid

SRC = str(Path(__file__).resolve().parents[1] / "src")
TESTS = str(Path(__file__).resolve().parent)


def count(db_path, table):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()


def test_threads_creating_concurrently(core, db_path):
    errors = []

    def worker(n):
        try:
            for i in range(10):
                core.create(memory(content_md=f"## 做法\n執行緒 {n} 第 {i} 筆。"))
        except Exception as exc:  # pragma: no cover - 失敗時保留原因
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert count(db_path, "memories") == 80 and count(db_path, "memory_revisions") == 80
    assert core.data_version() == 80


def test_competing_updates_on_same_revision_exactly_one_wins(core, db_path):
    mid = core.create(memory())["id"]
    results, conflicts = [], []
    barrier = threading.Barrier(6)

    def worker(n):
        barrier.wait()
        try:
            results.append(core.update(mid, {"request_id": rid(), "expected_revision": 1, "changes": {"title": f"版本 {n}"}, "change_reason": f"執行緒 {n}"}))
        except VersionConflict:
            conflicts.append(n)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(results) == 1 and len(conflicts) == 5
    assert count(db_path, "memory_revisions") == 2


def test_concurrent_resends_of_same_task_load_count_once(core, db_path):
    mid = core.create(memory())["id"]
    request = rid()
    barrier = threading.Barrier(8)

    def worker():
        barrier.wait()
        core.get({"ids": [mid], "purpose": "task", "request_id": request})

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    conn = sqlite3.connect(db_path)
    assert conn.execute("SELECT use_count FROM memories WHERE id = ?", (mid,)).fetchone()[0] == 1
    conn.close()


def test_multiple_processes_writing_same_database(db_path):
    script = textwrap.dedent(
        f"""
        import json, sys
        sys.path[:0] = [{SRC!r}, {TESTS!r}]
        from hands.core.service import HandsCore
        from helpers import memory
        core = HandsCore(sys.argv[1])
        made = []
        for i in range(15):
            made.append(core.create(memory(content_md=f"## 做法\\n程序 {{sys.argv[2]}} 第 {{i}} 筆。"))["id"])
        print(json.dumps(made))
        """
    )
    procs = [
        subprocess.Popen([sys.executable, "-c", script, str(db_path), str(n)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for n in range(4)
    ]
    outputs = []
    for p in procs:
        out, err = p.communicate(timeout=120)
        assert p.returncode == 0, err
        outputs.extend(json.loads(out))
    assert len(outputs) == 60 and len(set(outputs)) == 60
    assert count(db_path, "memories") == 60 and count(db_path, "memory_revisions") == 60
    assert HandsCore(db_path).data_version() == 60
