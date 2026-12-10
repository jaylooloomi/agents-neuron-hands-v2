"""一致 SQLite 快照與 manifest，以及從快照還原。

快照用 SQLite 線上備份 API 取得同一時間點的完整內容，不直接複製正在寫入的資料庫或 WAL／SHM 檔。
manifest 由快照檔本身計算（雜湊、資料版本、各表筆數），確保兩者對應同一個資料版本。
"""

from __future__ import annotations

import os
import secrets
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from .. import __version__
from ..errors import IncompatibleDatabase, SyncError
from ..storage import db, schema
from ..util import atomic_write_json, read_json, sha256_file, utcnow_iso

MANIFEST_FORMAT = "hands-snapshot-manifest"
MANIFEST_VERSION = 1
SNAPSHOT_NAME = "hands.sqlite"
MANIFEST_NAME = "manifest.json"


def _content_counts(conn: sqlite3.Connection) -> dict[str, int]:
    return {name: conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in schema.CONTENT_TABLES}


def create_snapshot(db_path: Path, snapshots_dir: Path) -> dict[str, Any]:
    snapshots_dir.mkdir(parents=True, exist_ok=True)
    tmp = snapshots_dir / f".{SNAPSHOT_NAME}.{secrets.token_hex(4)}.tmp"
    source = db.connect(db_path)
    try:
        target = sqlite3.connect(str(tmp))
        try:
            source.backup(target)
            target.execute("PRAGMA journal_mode = DELETE")
            integrity = target.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise SyncError(f"快照完整性檢查失敗：{integrity}")
            target.row_factory = sqlite3.Row
            meta = {row["key"]: row["value"] for row in target.execute("SELECT key, value FROM ops_meta")}
            counts = _content_counts(target)
        finally:
            target.close()
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    finally:
        source.close()
    try:
        manifest = _publish(tmp, snapshots_dir, meta, counts)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return manifest


def _publish(tmp: Path, snapshots_dir: Path, meta: dict[str, Any], counts: dict[str, int]) -> dict[str, Any]:
    manifest = {
        "format": MANIFEST_FORMAT,
        "format_version": MANIFEST_VERSION,
        "snapshot_file": SNAPSHOT_NAME,
        "sha256": sha256_file(tmp),
        "size_bytes": tmp.stat().st_size,
        "schema_version": int(meta["schema_version"]),
        "data_version": int(meta["data_version"]),
        "db_uuid": meta.get("db_uuid"),
        "counts": counts,
        "created_at": utcnow_iso(),
        "tool_version": __version__,
    }
    os.replace(tmp, snapshots_dir / SNAPSHOT_NAME)
    atomic_write_json(snapshots_dir / MANIFEST_NAME, manifest)
    return manifest


def read_manifest(snapshots_dir: Path) -> dict[str, Any] | None:
    path = snapshots_dir / MANIFEST_NAME
    if not path.exists():
        return None
    return read_json(path)


def verify_snapshot(snapshots_dir: Path) -> dict[str, Any]:
    """檢查快照檔與 manifest 一致、可開啟、完整、schema 相容。不修改任何檔案。"""
    manifest = read_manifest(snapshots_dir)
    snapshot = snapshots_dir / SNAPSHOT_NAME
    if manifest is None or not snapshot.exists():
        raise SyncError(f"{snapshots_dir} 沒有完整的快照（需要 {SNAPSHOT_NAME} 與 {MANIFEST_NAME}）。")
    if manifest.get("format") != MANIFEST_FORMAT:
        raise SyncError("manifest 格式不是 hands 快照。")
    actual = sha256_file(snapshot)
    if actual != manifest.get("sha256"):
        raise SyncError("快照檔的 sha256 與 manifest 不符，拒絕使用。")
    conn = sqlite3.connect(f"file:{snapshot.as_posix()}?mode=ro", uri=True)
    try:
        conn.row_factory = sqlite3.Row
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise SyncError(f"快照完整性檢查失敗：{integrity}")
        version = schema.check_compatible(conn)
        meta = {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM ops_meta")}
        if int(meta["data_version"]) != int(manifest.get("data_version", -1)):
            raise SyncError("快照內的資料版本與 manifest 不符。")
    except IncompatibleDatabase:
        raise
    finally:
        conn.close()
    manifest["verified_schema_version"] = version
    return manifest


def restore_snapshot(snapshots_dir: Path, db_path: Path) -> dict[str, Any]:
    """在本機沒有工作庫時，從資料專案快照還原。已有工作庫時拒絕（由呼叫端先備份再處理）。"""
    if db_path.exists():
        raise SyncError(f"{db_path} 已存在；不會用遠端快照覆蓋既有工作庫。")
    manifest = verify_snapshot(snapshots_dir)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = db_path.with_name(f".{db_path.name}.{secrets.token_hex(4)}.restore.tmp")
    shutil.copyfile(snapshots_dir / SNAPSHOT_NAME, tmp)
    try:
        conn = db.connect(tmp)
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            schema.check_compatible(conn)
        finally:
            conn.close()
        os.replace(tmp, db_path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return manifest
