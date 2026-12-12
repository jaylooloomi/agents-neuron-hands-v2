"""資料列與輸出格式、版本快照、精確去重指紋。"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from typing import Any

from ..util import canonical_json, normalize_newlines, sha256_text

# 2：加入 suggested_prompt（schema 3）；讀舊快照時缺這一欄視為 NULL。
SNAPSHOT_FORMAT = 2

# 進入版本快照的業務欄位；use_count 是運作統計，刻意排除。
SNAPSHOT_FIELDS = (
    "id",
    "title",
    "summary",
    "keywords",
    "kind",
    "domain_id",
    "content_md",
    "applies_when",
    "basis",
    "verification_status",
    "suggested_prompt",
    "status",
    "created_at",
    "updated_at",
)

# 會影響內容版本的欄位（status 也算正式修改：啟停會增加版本）。
CONTENT_FIELDS = (
    "title",
    "summary",
    "keywords",
    "kind",
    "domain_id",
    "content_md",
    "applies_when",
    "basis",
    "verification_status",
    "suggested_prompt",
    "status",
)


def memory_row(row: sqlite3.Row) -> dict[str, Any]:
    record = dict(row)
    record["keywords"] = json.loads(record["keywords"])
    return record


def snapshot_json(record: dict[str, Any], revision: int) -> str:
    snapshot = {name: record[name] for name in SNAPSHOT_FIELDS}
    snapshot["revision"] = revision
    snapshot["snapshot_format"] = SNAPSHOT_FORMAT
    return canonical_json(snapshot)


_SPACES_BEFORE_NEWLINE = re.compile(r"[ \t]+\n")
_MANY_NEWLINES = re.compile(r"\n{3,}")


def _normalize_for_fingerprint(text: str) -> str:
    text = unicodedata.normalize("NFKC", normalize_newlines(text))
    text = _SPACES_BEFORE_NEWLINE.sub("\n", text)
    text = _MANY_NEWLINES.sub("\n\n", text)
    return text.strip()


def fingerprint(kind: str, content_md: str, applies_when: str) -> str:
    """精確去重指紋：類型＋正文＋適用條件。標題、摘要、關鍵字不同不影響；適用條件不同視為不同情境，可並存。"""
    payload = [kind, _normalize_for_fingerprint(content_md), _normalize_for_fingerprint(applies_when)]
    return sha256_text(canonical_json(payload))


def domain_view(row: sqlite3.Row | dict | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {"id": row["id"], "code": row["code"], "name": row["name"], "status": row["status"]}


def source_view(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "source_id": row["source_id"],
        "agent_tool": row["agent_tool"],
        "session_id": row["session_id"],
        "session_title": row["session_title"],
        "agent_name": row["agent_name"],
        "locator": row["locator"],
    }
