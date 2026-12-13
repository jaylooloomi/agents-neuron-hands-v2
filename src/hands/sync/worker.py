"""同步工作者：保存成功後自動安排一致快照 → commit → push。

- 多次連續保存會合併（debounce），快照與 manifest 永遠對應同一個資料版本。
- push 失敗：保留本機成果與本機 commit，記錄待補推，指數退避後自動重試；不強制推送。
- 服務啟動時若發現資料版本比上次快照新（例如上次來不及同步就關閉），會自動補做。
- 快照、提交、推送用跨程序檔案鎖序列化，CLI 手動同步與服務背景同步不會互相踩踏。
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Callable

from ..errors import SyncError
from ..storage import db, schema
from ..util import atomic_write_json, read_json, utcnow_iso
from . import git, snapshot
from .filelock import FileLock

log = logging.getLogger("hands.sync")

_UNSET = object()

SNAPSHOT_PATHS = ["snapshots/hands.sqlite", "snapshots/manifest.json"]


@dataclass
class SyncState:
    last_snapshot_data_version: int = -1
    last_snapshot_sha256: str | None = None
    last_snapshot_db_uuid: str | None = None
    last_snapshot_at: str | None = None
    last_commit: str | None = None
    last_commit_data_version: int | None = None
    pushed_commit: str | None = None
    last_push_ok_at: str | None = None
    pending_snapshot: bool = False
    pending_push: bool = False
    last_error: str | None = None
    last_error_code: str | None = None
    last_error_at: str | None = None
    consecutive_failures: int = 0

    @classmethod
    def load(cls, path: Path) -> "SyncState":
        if not path.exists():
            return cls()
        try:
            data = read_json(path)
        except (OSError, ValueError):
            log.warning("同步狀態檔損毀，改用預設值：%s", path)
            return cls()
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})

    def save(self, path: Path) -> None:
        atomic_write_json(path, asdict(self))


class SyncWorker:
    def __init__(
        self,
        *,
        db_path: Path,
        repo_dir: Path,
        state_file: Path,
        lock_file: Path,
        branch: str = "main",
        remote: str = "origin",
        push_enabled: bool = True,
        debounce: float = 1.0,
        retry_initial: float = 30.0,
        retry_max: float = 900.0,
        push_timeout: float = 120.0,
    ) -> None:
        self.db_path = Path(db_path)
        self.repo_dir = Path(repo_dir)
        self.state_file = Path(state_file)
        self.lock_file = Path(lock_file)
        self.branch = branch
        self.remote = remote
        self.push_enabled = push_enabled
        self.debounce = debounce
        self.retry_initial = retry_initial
        self.retry_max = retry_max
        self.push_timeout = push_timeout
        self._cond = threading.Condition()
        self._state = SyncState.load(self.state_file)
        self._dirty = False
        self._stop = False
        self._flush_on_stop = True
        self._running = False
        self._next_retry_at: float | None = None
        self._backoff = retry_initial
        self._thread: threading.Thread | None = None
        self.on_cycle: Callable[[dict], None] | None = None
        self._remote_host: Any = _UNSET

    # ------------------------------------------------------------------ 公開介面

    def start(self) -> None:
        with self._cond:
            try:
                if self._read_data_version() > self._state.last_snapshot_data_version:
                    self._dirty = True
            except Exception:
                log.exception("啟動時讀取資料版本失敗")
            if self._state.pending_push or self._state.pending_snapshot:
                self._next_retry_at = time.monotonic() + 2.0
        self._thread = threading.Thread(target=self._loop, name="hands-sync", daemon=True)
        self._thread.start()

    def request(self, data_version: int | None = None) -> None:
        """保存成功後呼叫：安排一次快照同步（不阻塞呼叫端）。"""
        with self._cond:
            self._dirty = True
            self._cond.notify_all()

    def retry_now(self) -> None:
        with self._cond:
            self._next_retry_at = time.monotonic()
            self._cond.notify_all()

    def stop(self, *, flush: bool = True, timeout: float = 30.0) -> None:
        with self._cond:
            self._stop = True
            self._flush_on_stop = flush
            self._cond.notify_all()
        if self._thread is not None:
            self._thread.join(timeout)

    def remote_host(self) -> str | None:
        """資料專案 origin 的主機名稱（例如 github.com），給畫面顯示「GitHub 已同步」用（frontendspec 13.2）。

        只回傳主機名稱，不含網址與帳號密碼；第一次用到時讀一次，之後沿用（改了 origin 要重啟服務）。
        """
        if self._remote_host is _UNSET:
            parts = git.remote_parts(git.remote_url(self.repo_dir, self.remote))
            self._remote_host = parts["host"] if parts else None
        return self._remote_host

    def status(self) -> dict[str, Any]:
        with self._cond:
            state = asdict(self._state)
            dirty, running = self._dirty, self._running
        try:
            local_version = self._read_data_version()
        except Exception:
            local_version = None
        synced_version = state["last_snapshot_data_version"]
        if running:
            label = "running"
        elif dirty:
            label = "scheduled"
        elif state["pending_snapshot"]:
            label = "snapshot_failed"
        elif state["pending_push"]:
            label = "pending_push"
        elif local_version is not None and synced_version < local_version:
            label = "behind"
        else:
            label = "synced"
        return {
            "enabled": True,
            "state": label,
            "repo_dir": str(self.repo_dir),
            "branch": self.branch,
            "push_enabled": self.push_enabled,
            "remote_host": self.remote_host(),
            "local_data_version": local_version,
            "scheduled": dirty,
            "running": running,
            **state,
        }

    def wait(self, data_version: int, timeout: float) -> dict[str, Any]:
        """等到快照涵蓋指定資料版本且這一輪推送結束，或逾時。回傳最新狀態。"""
        deadline = time.monotonic() + max(0.0, timeout)
        with self._cond:
            while True:
                covered = self._state.last_snapshot_data_version >= data_version
                if covered and not self._dirty and not self._running:
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._cond.wait(min(remaining, 0.5))
        return self.status()

    def run_once(self, *, push: bool = True, force_snapshot: bool = False) -> dict[str, Any]:
        """同步執行一輪（CLI 在服務未運行時使用，也供測試使用）。"""
        return self._cycle(snapshot_wanted=True, push=push, force_snapshot=force_snapshot)

    # ------------------------------------------------------------------ 內部

    def _read_data_version(self) -> int:
        conn = db.connect(self.db_path)
        try:
            return schema.data_version(conn)
        finally:
            conn.close()

    def _retry_due(self) -> bool:
        return self._next_retry_at is not None and time.monotonic() >= self._next_retry_at

    def _wait_timeout(self) -> float | None:
        if self._next_retry_at is None:
            return None
        return max(0.05, self._next_retry_at - time.monotonic())

    def _loop(self) -> None:
        while True:
            with self._cond:
                while not self._stop and not self._dirty and not self._retry_due():
                    self._cond.wait(self._wait_timeout())
                if self._stop:
                    flush = self._flush_on_stop and self._dirty
                    break
                dirty = self._dirty
                snapshot_retry = self._state.pending_snapshot
            if dirty:
                self._debounce()
                with self._cond:
                    self._dirty = False
                self._safe_cycle(snapshot_wanted=True, push=True)
            else:
                self._safe_cycle(snapshot_wanted=snapshot_retry, push=True)
        if flush:
            with self._cond:
                self._dirty = False
            self._safe_cycle(snapshot_wanted=True, push=True)

    def _debounce(self) -> None:
        end = time.monotonic() + self.debounce
        with self._cond:
            while not self._stop:
                remaining = end - time.monotonic()
                if remaining <= 0:
                    return
                self._cond.wait(remaining)

    def _safe_cycle(self, **kwargs: Any) -> None:
        try:
            self._cycle(**kwargs)
        except Exception:
            log.exception("同步循環發生未預期錯誤")

    def _cycle(self, *, snapshot_wanted: bool, push: bool, force_snapshot: bool = False) -> dict[str, Any]:
        with self._cond:
            self._running = True
        outcome: dict[str, Any] = {"snapshot": None, "commit": None, "push": None, "error": None}
        state = self._state
        try:
            with FileLock(self.lock_file, timeout=120):
                state = SyncState.load(self.state_file)
                try:
                    if snapshot_wanted:
                        self._snapshot_and_commit(state, outcome, force_snapshot)
                    if push:
                        self._push(state, outcome)
                except Exception as exc:  # 快照或提交失敗：本機工作庫不受影響，稍後重試
                    message = str(exc) if str(exc) else exc.__class__.__name__
                    state.last_error = f"同步失敗：{message}"
                    state.last_error_code = getattr(exc, "code", "sync_failed")
                    state.last_error_at = utcnow_iso()
                    state.consecutive_failures += 1
                    if snapshot_wanted and outcome["commit"] is None:
                        # 快照或提交沒有完成：下次重試要重新產生快照並提交（只寫了快照檔不算完成）。
                        state.pending_snapshot = True
                    outcome["error"] = state.last_error
                    log.warning("%s", state.last_error)
                state.save(self.state_file)
        except Exception as exc:  # 取得鎖逾時等
            outcome["error"] = f"同步未執行：{exc}"
            log.warning("%s", outcome["error"])
        finally:
            with self._cond:
                self._state = state
                self._running = False
                if state.pending_push or state.pending_snapshot or outcome["error"]:
                    self._next_retry_at = time.monotonic() + self._backoff
                    self._backoff = min(self._backoff * 2, self.retry_max)
                else:
                    self._next_retry_at = None
                    self._backoff = self.retry_initial
                self._cond.notify_all()
        if self.on_cycle is not None:
            try:
                self.on_cycle(outcome)
            except Exception:
                log.exception("on_cycle 回呼失敗")
        return {**outcome, "status": self.status()}

    def _read_db_uuid(self) -> str | None:
        conn = db.connect(self.db_path)
        try:
            return schema.read_meta(conn).get("db_uuid")
        finally:
            conn.close()

    def _snapshot_and_commit(self, state: SyncState, outcome: dict[str, Any], force: bool) -> None:
        current = self._read_data_version()
        snapshot_file = self.repo_dir / "snapshots" / snapshot.SNAPSHOT_NAME
        up_to_date = (
            current == state.last_snapshot_data_version
            # 換成另一個工作庫（db_uuid 不同）時，即使資料版本相同也要重新快照。
            and (state.last_snapshot_db_uuid is None or state.last_snapshot_db_uuid == self._read_db_uuid())
            and snapshot_file.exists()
            and not state.pending_snapshot
        )
        if not force and up_to_date:
            return
        manifest = snapshot.create_snapshot(self.db_path, self.repo_dir / "snapshots")
        outcome["snapshot"] = {
            "data_version": manifest["data_version"],
            "sha256": manifest["sha256"],
            "counts": manifest["counts"],
        }
        counts = manifest["counts"]
        message = (
            f"hands 快照：資料版本 {manifest['data_version']}\n\n"
            f"sha256 {manifest['sha256']}\n"
            f"memories {counts['memories']}、memory_revisions {counts['memory_revisions']}、sources {counts['sources']}"
        )
        commit, error = git.commit_paths(self.repo_dir, SNAPSHOT_PATHS, message)
        if error:
            raise SyncError(error)
        # 提交成功（或內容與上次提交相同）後才記錄快照已完成。
        state.last_snapshot_data_version = manifest["data_version"]
        state.last_snapshot_sha256 = manifest["sha256"]
        state.last_snapshot_db_uuid = manifest.get("db_uuid")
        state.last_snapshot_at = manifest["created_at"]
        state.pending_snapshot = False
        if commit:
            state.last_commit = commit
            state.last_commit_data_version = manifest["data_version"]
            state.pending_push = True
            outcome["commit"] = commit

    def _push(self, state: SyncState, outcome: dict[str, Any]) -> None:
        if not self.push_enabled:
            outcome["push"] = {"skipped": "push_disabled"}
            return
        head = git.head_commit(self.repo_dir)
        if head is None:
            return
        needs_push = state.pending_push or head != state.pushed_commit
        if not needs_push:
            return
        result = git.push(self.repo_dir, self.remote, self.branch, timeout=self.push_timeout)
        if result.ok:
            state.pending_push = False
            state.pushed_commit = head
            state.last_push_ok_at = utcnow_iso()
            state.last_error = None
            state.last_error_code = None
            state.last_error_at = None
            state.consecutive_failures = 0
            outcome["push"] = {"ok": True, "commit": head}
        else:
            code, message = git.classify_push_error(result.output)
            first_line = next((line for line in result.output.splitlines() if line.strip()), "")
            state.pending_push = True
            state.last_error = f"{message}（{first_line[:200]}）" if first_line else message
            state.last_error_code = code
            state.last_error_at = utcnow_iso()
            state.consecutive_failures += 1
            outcome["push"] = {"ok": False, "code": code, "message": state.last_error}
