"""SQLite 連線與交易。

- 每個連線都開啟外鍵檢查並設定 busy_timeout。
- 寫入一律用 BEGIN IMMEDIATE，遇到其他程序持有寫鎖時有限次重試，最後回報可重試的 busy 錯誤。
- 讀取多張表時用 read_txn 取得同一個一致讀取點（WAL 模式下不阻擋寫入）。
"""

from __future__ import annotations

import contextlib
import random
import sqlite3
import time
from pathlib import Path
from typing import Iterator

from ..errors import Busy

BUSY_TIMEOUT_MS = 3000
BEGIN_ATTEMPTS = 4


def connect(path: Path | str) -> sqlite3.Connection:
    conn = sqlite3.connect(
        str(path),
        timeout=BUSY_TIMEOUT_MS / 1000,
        isolation_level=None,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
    return conn


@contextlib.contextmanager
def connection(path: Path | str) -> Iterator[sqlite3.Connection]:
    conn = connect(path)
    try:
        yield conn
    finally:
        conn.close()


def is_busy_error(exc: BaseException) -> bool:
    if not isinstance(exc, sqlite3.OperationalError):
        return False
    message = str(exc).lower()
    return "locked" in message or "busy" in message


@contextlib.contextmanager
def write_txn(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    for attempt in range(BEGIN_ATTEMPTS):
        try:
            conn.execute("BEGIN IMMEDIATE")
            break
        except sqlite3.OperationalError as exc:
            if not is_busy_error(exc):
                raise
            if attempt == BEGIN_ATTEMPTS - 1:
                raise Busy("資料庫正被其他程序寫入，請稍後重試。") from exc
            time.sleep(0.05 * (2**attempt) + random.random() * 0.05)
    try:
        yield conn
    except BaseException:
        # SQLite 遇到部分錯誤（磁碟已滿、I/O、忙碌）會自動回滾；此時再 ROLLBACK 會失敗並蓋掉原本的錯誤。
        if conn.in_transaction:
            with contextlib.suppress(sqlite3.Error):
                conn.execute("ROLLBACK")
        raise
    try:
        conn.execute("COMMIT")
    except sqlite3.OperationalError as exc:
        with contextlib.suppress(sqlite3.Error):
            conn.execute("ROLLBACK")
        if is_busy_error(exc):
            raise Busy("資料庫忙碌，交易未提交，請稍後重試。") from exc
        raise


@contextlib.contextmanager
def read_txn(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    conn.execute("BEGIN")
    try:
        yield conn
    finally:
        conn.execute("COMMIT")
