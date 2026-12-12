"""資料庫 schema：六張內容表（依 Schema規劃.md）＋ ops_ 開頭的運作表。

內容表：domains、memories、memory_revisions、memory_relations、sources、memory_sources。
- memories.suggested_prompt（schema 3 起）：建議 prompt，遇到相同情況時可以直接交給 AI Agent 的指令（E60）。
運作表（工程決定，見 docs/dev/engineering-decisions.md）：
- ops_meta：schema_version、data_version（每次內容寫入加一）、db_uuid。
- ops_write_requests：新增／更新／還原的 request_id 與回覆，用於重送識別（持久保存，服務重啟後仍有效）。
- ops_read_events：任務載入計次的 (request_id, memory_id)，同一邏輯請求重送不重複計次。
- ops_fingerprints：精確內容去重用的指紋。
- ops_batch_jobs／ops_batch_items：批次沉澱（S08）的工作與逐 session 進度（schema 2 起）。
- ops_session_progress：各 session 最近一次成功處理的指紋，避免重複處理未變更的對話（schema 2 起）。
"""

from __future__ import annotations

import sqlite3
import uuid
from pathlib import Path

from ..errors import IncompatibleDatabase
from ..util import utcnow_iso
from . import db

SCHEMA_VERSION = 3

CONTENT_TABLES = (
    "domains",
    "memories",
    "memory_revisions",
    "memory_relations",
    "sources",
    "memory_sources",
)
OPS_TABLES_V1 = ("ops_meta", "ops_write_requests", "ops_read_events", "ops_fingerprints")
OPS_TABLES = OPS_TABLES_V1 + ("ops_batch_jobs", "ops_batch_items", "ops_session_progress")
BATCH_ITEM_STATUSES = ("pending", "running", "done", "failed", "skipped")

# 初始領域名稱由擁有者確認；英文代碼為開發時的工程決定。
INITIAL_DOMAINS = (
    ("engineering", "工程"),
    ("research", "研究"),
    ("product", "產品"),
    ("market", "市場"),
    ("business", "商務"),
    ("management", "管理"),
    ("operations", "營運"),
)

KINDS = ("experience", "preference", "standard", "procedure")
BASES = ("user_directive", "observation", "inference")
VERIFICATION_STATUSES = ("unverified", "verified", "disputed")
STATUSES = ("active", "disabled")
RELATION_TYPES = ("derived_from",)


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


DDL = f"""
CREATE TABLE domains (
  id     TEXT PRIMARY KEY,
  code   TEXT NOT NULL UNIQUE,
  name   TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ({_in(STATUSES)}))
);

CREATE TABLE memories (
  id                  TEXT PRIMARY KEY,
  title               TEXT NOT NULL CHECK (length(trim(title)) > 0),
  summary             TEXT NOT NULL CHECK (length(trim(summary)) > 0),
  keywords            TEXT NOT NULL CHECK (json_valid(keywords) AND json_type(keywords) = 'array'),
  kind                TEXT NOT NULL CHECK (kind IN ({_in(KINDS)})),
  domain_id           TEXT REFERENCES domains(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
  content_md          TEXT NOT NULL CHECK (length(trim(content_md)) > 0),
  applies_when        TEXT NOT NULL CHECK (length(trim(applies_when)) > 0),
  basis               TEXT NOT NULL CHECK (basis IN ({_in(BASES)})),
  verification_status TEXT NOT NULL DEFAULT 'unverified'
                      CHECK (verification_status IN ({_in(VERIFICATION_STATUSES)})),
  status              TEXT NOT NULL DEFAULT 'active' CHECK (status IN ({_in(STATUSES)})),
  current_revision    INTEGER NOT NULL CHECK (current_revision >= 1),
  created_at          TEXT NOT NULL,
  updated_at          TEXT NOT NULL,
  use_count           INTEGER NOT NULL DEFAULT 0 CHECK (use_count >= 0)
);
CREATE INDEX idx_memories_status ON memories(status);
CREATE INDEX idx_memories_kind ON memories(kind);
CREATE INDEX idx_memories_domain ON memories(domain_id);

CREATE TABLE memory_revisions (
  memory_id     TEXT NOT NULL REFERENCES memories(id) ON DELETE RESTRICT,
  revision      INTEGER NOT NULL CHECK (revision >= 1),
  snapshot_json TEXT NOT NULL CHECK (json_valid(snapshot_json)),
  change_reason TEXT NOT NULL CHECK (length(trim(change_reason)) > 0),
  created_at    TEXT NOT NULL,
  PRIMARY KEY (memory_id, revision)
);

CREATE TABLE memory_relations (
  id             TEXT PRIMARY KEY,
  from_memory_id TEXT NOT NULL REFERENCES memories(id) ON DELETE RESTRICT,
  relation_type  TEXT NOT NULL CHECK (relation_type IN ({_in(RELATION_TYPES)})),
  to_memory_id   TEXT NOT NULL REFERENCES memories(id) ON DELETE RESTRICT,
  UNIQUE (from_memory_id, relation_type, to_memory_id),
  CHECK (from_memory_id <> to_memory_id)
);
CREATE INDEX idx_relations_to ON memory_relations(to_memory_id);

CREATE TABLE sources (
  id            TEXT PRIMARY KEY,
  agent_tool    TEXT NOT NULL CHECK (length(trim(agent_tool)) > 0),
  session_id    TEXT NOT NULL CHECK (length(trim(session_id)) > 0),
  session_title TEXT,
  agent_name    TEXT,
  UNIQUE (agent_tool, session_id)
);

CREATE TABLE memory_sources (
  id        TEXT PRIMARY KEY,
  memory_id TEXT NOT NULL,
  revision  INTEGER NOT NULL,
  source_id TEXT NOT NULL REFERENCES sources(id) ON DELETE RESTRICT,
  locator   TEXT NOT NULL DEFAULT '',
  FOREIGN KEY (memory_id, revision) REFERENCES memory_revisions(memory_id, revision) ON DELETE RESTRICT,
  UNIQUE (memory_id, revision, source_id, locator)
);
CREATE INDEX idx_memory_sources_source ON memory_sources(source_id);

CREATE TABLE ops_meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE ops_write_requests (
  request_id    TEXT PRIMARY KEY,
  operation     TEXT NOT NULL,
  target_id     TEXT,
  payload_hash  TEXT NOT NULL,
  response_json TEXT NOT NULL CHECK (json_valid(response_json)),
  created_at    TEXT NOT NULL
);
CREATE INDEX idx_write_requests_created ON ops_write_requests(created_at);

CREATE TABLE ops_read_events (
  request_id TEXT NOT NULL,
  memory_id  TEXT NOT NULL REFERENCES memories(id) ON DELETE RESTRICT,
  counted_at TEXT NOT NULL,
  PRIMARY KEY (request_id, memory_id)
);
CREATE INDEX idx_read_events_counted ON ops_read_events(counted_at);

CREATE TABLE ops_fingerprints (
  memory_id   TEXT PRIMARY KEY REFERENCES memories(id) ON DELETE RESTRICT,
  fingerprint TEXT NOT NULL
);
CREATE INDEX idx_fingerprints_fp ON ops_fingerprints(fingerprint);
"""

# schema 2：批次沉澱進度（只新增運作表，內容表不變）。
DDL_V2 = f"""
CREATE TABLE ops_batch_jobs (
  id          TEXT PRIMARY KEY,
  title       TEXT NOT NULL,
  scope_json  TEXT NOT NULL CHECK (json_valid(scope_json)),
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);
CREATE TABLE ops_batch_items (
  job_id        TEXT NOT NULL REFERENCES ops_batch_jobs(id) ON DELETE CASCADE,
  position      INTEGER NOT NULL,
  agent_tool    TEXT NOT NULL,
  session_id    TEXT NOT NULL,
  session_title TEXT,
  fingerprint   TEXT,
  status        TEXT NOT NULL CHECK (status IN ({_in(BATCH_ITEM_STATUSES)})),
  attempts      INTEGER NOT NULL DEFAULT 0,
  result_json   TEXT CHECK (result_json IS NULL OR json_valid(result_json)),
  error         TEXT,
  updated_at    TEXT NOT NULL,
  PRIMARY KEY (job_id, agent_tool, session_id)
);
CREATE INDEX idx_batch_items_status ON ops_batch_items(job_id, status);
CREATE TABLE ops_session_progress (
  agent_tool   TEXT NOT NULL,
  session_id   TEXT NOT NULL,
  fingerprint  TEXT,
  last_job_id  TEXT,
  result_json  TEXT CHECK (result_json IS NULL OR json_valid(result_json)),
  processed_at TEXT NOT NULL,
  PRIMARY KEY (agent_tool, session_id)
);
"""

# schema 3：成果新增建議 prompt（只加欄位，既有內容不變；既有成果為 NULL）。
# 新建的資料庫也走同一段 ALTER，新建與升級的結構相同。
DDL_V3 = """
ALTER TABLE memories ADD COLUMN suggested_prompt TEXT
  CHECK (suggested_prompt IS NULL OR length(trim(suggested_prompt)) > 0)
"""


def initialize(path: Path) -> dict:
    """建立新資料庫。呼叫端必須先確認檔案不存在；已有資料庫不得以初始化覆蓋。"""
    path = Path(path)
    if path.exists() and path.stat().st_size > 0:
        raise IncompatibleDatabase(f"{path} 已存在，拒絕以初始化覆蓋既有資料庫。")
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = db.connect(path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        db_uuid = str(uuid.uuid4())
        now = utcnow_iso()
        with db.write_txn(conn):
            for statement in _statements(DDL) + _statements(DDL_V2) + _statements(DDL_V3):
                conn.execute(statement)
            conn.executemany(
                "INSERT INTO domains (id, code, name, status) VALUES (?, ?, ?, 'active')",
                [(code, code, name) for code, name in INITIAL_DOMAINS],
            )
            conn.executemany(
                "INSERT INTO ops_meta (key, value) VALUES (?, ?)",
                [
                    ("schema_version", str(SCHEMA_VERSION)),
                    ("data_version", "0"),
                    ("db_uuid", db_uuid),
                    ("created_at", now),
                ],
            )
        return {"schema_version": SCHEMA_VERSION, "data_version": 0, "db_uuid": db_uuid}
    finally:
        conn.close()


def _statements(script: str) -> list[str]:
    return [part.strip() for part in script.split(";") if part.strip()]


def has_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    return any(row[1] == column for row in conn.execute(f"PRAGMA table_info({table})"))


def read_meta(conn: sqlite3.Connection) -> dict[str, str]:
    try:
        rows = conn.execute("SELECT key, value FROM ops_meta").fetchall()
    except sqlite3.OperationalError as exc:
        raise IncompatibleDatabase("不是 hands v2 資料庫（缺少 ops_meta）。") from exc
    return {row["key"]: row["value"] for row in rows}


def check_compatible(conn: sqlite3.Connection) -> int:
    """回傳資料庫 schema 版本；不相容時拋出 IncompatibleDatabase，不嘗試修改資料。

    舊版（較小的 schema_version）視為相容但需要遷移，由 ensure_current() 備份後遷移。
    """
    meta = read_meta(conn)
    if "schema_version" not in meta:
        raise IncompatibleDatabase("資料庫缺少 schema_version，無法判斷相容性。")
    version = int(meta["schema_version"])
    if version > SCHEMA_VERSION:
        raise IncompatibleDatabase(
            f"資料庫 schema 版本 {version} 比這版工具支援的 {SCHEMA_VERSION} 新；請先更新工具，不要覆蓋資料。"
        )
    if version < 1:
        raise IncompatibleDatabase(f"無法辨識的 schema 版本 {version}。")
    required = CONTENT_TABLES + (OPS_TABLES if version >= 2 else OPS_TABLES_V1)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    missing = [name for name in required if name not in tables]
    if missing:
        raise IncompatibleDatabase(f"資料庫缺少資料表：{', '.join(missing)}。")
    if version >= 3 and not has_column(conn, "memories", "suggested_prompt"):
        raise IncompatibleDatabase("資料庫標示為第 3 版，但成果表缺少 suggested_prompt 欄位。")
    return version


def migrate(conn: sqlite3.Connection, from_version: int) -> list[str]:
    """依序套用遷移（在單一寫入交易內）。只新增結構，不改動既有內容。"""
    applied: list[str] = []
    with db.write_txn(conn):
        # 在寫入交易內重新讀取版本：另一個程序可能已先完成遷移（例如服務啟動與安裝同時發生）。
        row = conn.execute("SELECT value FROM ops_meta WHERE key = 'schema_version'").fetchone()
        version = int(row[0]) if row is not None else from_version
        if version >= SCHEMA_VERSION:
            return applied
        if version < 2:
            for statement in _statements(DDL_V2):
                conn.execute(statement)
            applied.append("2：新增批次沉澱運作表")
            version = 2
        if version < 3:
            if not has_column(conn, "memories", "suggested_prompt"):
                for statement in _statements(DDL_V3):
                    conn.execute(statement)
                applied.append("3：成果新增建議 prompt 欄位")
            version = 3
        if version != SCHEMA_VERSION:
            raise IncompatibleDatabase(f"沒有從 schema {version} 遷移到 {SCHEMA_VERSION} 的程序。")
        conn.execute("UPDATE ops_meta SET value = ? WHERE key = 'schema_version'", (str(SCHEMA_VERSION),))
    return applied


def backup_database(path: Path, backup_dir: Path, label: str) -> Path:
    """以 SQLite 線上備份 API 複製一份（遷移或還原前使用；備份不自動刪除）。"""
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = utcnow_iso().replace(":", "").replace("-", "").replace(".", "")
    target = backup_dir / f"hands-{stamp}-{label}.sqlite"
    source = db.connect(path)
    try:
        dest = sqlite3.connect(str(target))
        try:
            source.backup(dest)
        finally:
            dest.close()
    finally:
        source.close()
    return target


def ensure_current(path: Path, backup_dir: Path) -> dict:
    """開啟檢查；舊版 schema 先備份再遷移到目前版本。回傳 open_checked 摘要與遷移紀錄。"""
    info = open_checked(path)
    if info["schema_version"] == SCHEMA_VERSION:
        return {**info, "migrated": []}
    backup = backup_database(path, backup_dir, f"before-schema{SCHEMA_VERSION}")
    conn = db.connect(path)
    try:
        applied = migrate(conn, info["schema_version"])
    finally:
        conn.close()
    return {**open_checked(path), "migrated": applied, "backup": str(backup)}


def open_checked(path: Path) -> dict:
    """開啟既有資料庫並做完整性與相容性檢查，回傳摘要。不修改資料。"""
    conn = db.connect(path)
    try:
        integrity = conn.execute("PRAGMA quick_check").fetchone()[0]
        if integrity != "ok":
            raise IncompatibleDatabase(f"資料庫完整性檢查失敗：{integrity}")
        version = check_compatible(conn)
        meta = read_meta(conn)
        counts = {name: conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in CONTENT_TABLES}
        return {
            "schema_version": version,
            "data_version": int(meta.get("data_version", "0")),
            "db_uuid": meta.get("db_uuid"),
            "counts": counts,
        }
    finally:
        conn.close()


def data_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM ops_meta WHERE key = 'data_version'").fetchone()
    return int(row[0]) if row else 0


def bump_data_version(conn: sqlite3.Connection) -> int:
    """在目前交易內把資料版本加一並回傳新值。只能在 write_txn 內呼叫。"""
    conn.execute(
        "UPDATE ops_meta SET value = CAST(CAST(value AS INTEGER) + 1 AS TEXT) WHERE key = 'data_version'"
    )
    return data_version(conn)
