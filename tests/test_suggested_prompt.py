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
