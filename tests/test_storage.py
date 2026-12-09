"""Schema：六張內容表＋運作表、外鍵、初始領域、相容性檢查。"""

from __future__ import annotations

import sqlite3

import pytest

from hands.errors import IncompatibleDatabase
from hands.storage import db, schema


def test_initialize_creates_tables_domains_and_meta(db_path):
    info = schema.open_checked(db_path)
    assert info["schema_version"] == schema.SCHEMA_VERSION and info["data_version"] == 0
    conn = sqlite3.connect(db_path)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert set(schema.CONTENT_TABLES) <= tables and set(schema.OPS_TABLES) <= tables
    names = [r[0] for r in conn.execute("SELECT name FROM domains ORDER BY rowid")]
    assert names == ["工程", "研究", "產品", "市場", "商務", "管理", "營運"]
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    conn.close()


def test_initialize_refuses_to_overwrite_existing(db_path):
    with pytest.raises(IncompatibleDatabase):
        schema.initialize(db_path)


def test_foreign_keys_and_checks_are_enforced(db_path):
    conn = db.connect(db_path)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO memories (id,title,summary,keywords,kind,domain_id,content_md,applies_when,basis,current_revision,created_at,updated_at)"
            " VALUES ('M1','t','s','[]','experience','no-such-domain','c','a','observation',1,'x','x')"
        )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO memories (id,title,summary,keywords,kind,content_md,applies_when,basis,current_revision,created_at,updated_at)"
            " VALUES ('M2','t','s','not-json','experience','c','a','observation',1,'x','x')"
        )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO memories (id,title,summary,keywords,kind,content_md,applies_when,basis,current_revision,created_at,updated_at)"
            " VALUES ('M3','t','s','[]','soul','c','a','observation',1,'x','x')"
        )
    conn.close()


def test_newer_schema_is_reported_not_modified(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE ops_meta SET value = '99' WHERE key = 'schema_version'")
    conn.commit()
    conn.close()
    with pytest.raises(IncompatibleDatabase) as exc:
        schema.open_checked(db_path)
    assert "比這版工具支援的" in exc.value.message
    conn = sqlite3.connect(db_path)
    assert conn.execute("SELECT value FROM ops_meta WHERE key='schema_version'").fetchone()[0] == "99"
    conn.close()


def test_foreign_database_is_rejected(tmp_path):
    other = tmp_path / "other.sqlite"
    conn = sqlite3.connect(other)
    conn.execute("CREATE TABLE notes (x)")
    conn.commit()
    conn.close()
    with pytest.raises(IncompatibleDatabase):
        schema.open_checked(other)
