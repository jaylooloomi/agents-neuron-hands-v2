"""跨程序檔案鎖（Windows 用 msvcrt，其他平台用 fcntl）。程序結束時作業系統會自動釋放。"""

from __future__ import annotations

import os
import time
from pathlib import Path

from ..errors import Busy

if os.name == "nt":
    import msvcrt
else:
    import fcntl


class FileLock:
    def __init__(self, path: Path, timeout: float = 30.0, poll: float = 0.1) -> None:
        self.path = Path(path)
        self.timeout = timeout
        self.poll = poll
        self._handle = None

    def acquire(self) -> "FileLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.path, "a+b")
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                handle.seek(0)
                if os.name == "nt":
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                self._handle = handle
                return self
            except OSError:
                if time.monotonic() >= deadline:
                    handle.close()
                    raise Busy(f"等待鎖 {self.path.name} 逾時（{self.timeout:.0f} 秒），可能有其他程序正在操作。")
                time.sleep(self.poll)

    def release(self) -> None:
        handle, self._handle = self._handle, None
        if handle is None:
            return
        try:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()

    def __enter__(self) -> "FileLock":
        return self.acquire()

    def __exit__(self, *exc) -> None:
        self.release()
