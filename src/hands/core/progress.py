"""已沉澱的對話（0.3.3，E64）：處理紀錄的記錄、清單與詳情。

處理紀錄存在 ops_session_progress，每段對話只留最近一次：
- 批次沉澱：BatchStore.update_item 在 status=done 時寫入，last_job_id 是批次工作。
- 單次沉澱：record()；last_job_id 是 NULL，result_json 另外記 via="distill" 與標題。
成果來源（sources）裡有、但沒有處理紀錄的對話（0.3.3 以前的單次沉澱）也列出，方式是 source，
時間用最後一次引用它的成果版本建立時間。

狀態看沉澱點之後有沒有新訊息（core/transcripts.py）。處理紀錄屬運作資料：不增加資料版本、不觸發快照同步（Q7）。
回應不含紀錄檔的路徑。
"""

from __future__ import annotations

import json
import re
import threading
from contextlib import closing
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..errors import InvalidInput
from ..storage import db
from ..util import canonical_json, sha256_text, utcnow_iso
from . import transcripts, validate

if TYPE_CHECKING:
    import sqlite3

    from .service import HandsCore

STATUSES = ("new_messages", "no_new", "file_missing", "unknown")
AGENT_TOOL_RE = re.compile(r"[a-z0-9][a-z0-9._\-]*")
MAX_RESULT_BYTES = 20000
TEXT_LIMIT = 2000  # result 的 coverage 與 note
LIST_LIMIT, LIST_MAX = 50, 200
PROJECTS_MAX = 4096
ITEM_KEYS = (
    "agent_tool",
    "session_id",
    "title",
    "project",
    "processed_at",
    "via",
    "job",
    "result",
    "memories",
    "status",
    "new_messages",
    "last_message_at",
    "since",
)

_projects: dict[str, str] = {}
_projects_lock = threading.Lock()


def status_of(
    agent_tool: str, session_id: str, mark: transcripts.Marker, index: dict[str, Path] | None = None
) -> dict[str, Any]:
    """一段對話目前的狀態：{"status", "new_messages", "last_message_at", "path"}。path 只給 core 內部用。"""
    unknown: dict[str, Any] = {"status": "unknown", "new_messages": None, "last_message_at": None, "path": None}
    if agent_tool != transcripts.AGENT_TOOL or not transcripts.valid_session_id(session_id):
        return unknown
    path = transcripts.locate(agent_tool, session_id, index)
    if path is None:
        return {**unknown, "status": "file_missing"}
    try:
        found = transcripts.new_messages(path, mark)
    except FileNotFoundError:
        return {**unknown, "status": "file_missing"}
    except OSError:
        return {**unknown, "path": path}
    count = found["count"]
    status = "unknown" if count is None else "new_messages" if count > 0 else "no_new"
    return {"status": status, "new_messages": count, "last_message_at": found["last_at"], "path": path}


def previous(row: Any) -> dict[str, Any]:
    """上一次處理（ops_session_progress 的一列）：給批次工作的項目決定從哪裡開始讀。"""
    mark = transcripts.marker(row["fingerprint"], row["processed_at"])
    return {"processed_at": row["processed_at"], "since": mark.since, "via": "batch" if row["last_job_id"] else "distill"}


def session_key(agent_tool: Any, session_id: Any) -> tuple[str, str]:
    c = validate.Collector()
    if (
        not isinstance(agent_tool, str)
        or len(agent_tool) > validate.LIMITS["agent_tool"]
        or not AGENT_TOOL_RE.fullmatch(agent_tool)
    ):
        c.add("agent_tool", "必須是小寫代碼，例如 claude-code")
    if not isinstance(session_id, str) or not session_id.strip() or len(session_id) > validate.LIMITS["session_id"]:
        c.add("session_id", "為必填文字（500 字內）")
    elif problem := validate.control_char_message(session_id):
        c.add("session_id", problem)
    c.raise_if_any("對話的識別無效")
    return agent_tool, session_id.strip()


def _is_memory_id(value: Any) -> bool:
    try:
        validate.memory_id(value)
    except InvalidInput:
        return False
    return True


def _result_input(value: Any, c: validate.Collector) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        c.add("result", '必須是物件，例如 {"created": [...], "updated": [...], "coverage": "..."}')
        return None
    if len(canonical_json(value).encode("utf-8")) > MAX_RESULT_BYTES:
        c.add("result", "必須在 20KB 內")
    for name in ("created", "updated"):
        ids = value.get(name)
        if ids is not None and (not isinstance(ids, list) or not all(_is_memory_id(i) for i in ids)):
            c.add(f"result.{name}", "必須是成果 ID 的清單")
    for name in ("skipped", "conflicts"):
        number = value.get(name)
        if number is not None and (isinstance(number, bool) or not isinstance(number, int) or number < 0):
            c.add(f"result.{name}", "必須是 0 以上的整數")
    for name in ("coverage", "note"):
        text = value.get(name)
        if text is not None and (not isinstance(text, str) or len(text) > TEXT_LIMIT):
            c.add(f"result.{name}", f"必須是 {TEXT_LIMIT} 字內的文字")
    return value


def _number(value: Any) -> int | None:
    if isinstance(value, list):
        return len(value)
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _result_summary(stored: Any) -> dict[str, Any] | None:
    """處理結果的摘要：成果 ID 清單換成數量。批次的結果由 Agent 自由填寫，型別不對的欄位當成沒有。"""
    if not isinstance(stored, dict):
        return None
    summary: dict[str, Any] = {name: _number(stored.get(name)) for name in ("created", "updated", "skipped", "conflicts")}
    for name in ("coverage", "note"):
        text = stored.get(name)
        summary[name] = text.strip()[:TEXT_LIMIT] if isinstance(text, str) and text.strip() else None
    return summary if any(value is not None for value in summary.values()) else None


def _loads(text: str | None) -> Any:
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _clean(text: Any) -> str | None:
    return " ".join(text.split()) if isinstance(text, str) and text.strip() else None


def _project_of(path: Path) -> str | None:
    """紀錄檔的專案資料夾（cwd）。對話的 cwd 不會變，找到後快取；還找不到時下次再讀。"""
    key = str(path)
    with _projects_lock:
        if key in _projects:
            return _projects[key]
    value = transcripts.project_dir(path)
    if value is not None:
        with _projects_lock:
            if len(_projects) >= PROJECTS_MAX:
                _projects.clear()
            _projects[key] = value
    return value


def _project_name(directory: str | None) -> str | None:
    if not directory:
        return None
    return re.split(r"[\\/]", directory.rstrip("\\/"))[-1] or directory


def _decorate(record: dict[str, Any], index: dict[str, Path] | None) -> Path | None:
    """補上狀態、新訊息與專案；回傳紀錄檔路徑（只給 core 內部用）。"""
    found = status_of(record["agent_tool"], record["session_id"], record["mark"], index)
    path = found.pop("path")
    record.update(found)
    record["since"] = record["mark"].since
    record["project_dir"] = _project_of(path) if path is not None else None
    record["project"] = _project_name(record["project_dir"])
    return path


class SessionStore:
    def __init__(self, core: "HandsCore") -> None:
        self.core = core

    # ------------------------------------------------------------------ 記錄（單次沉澱）

    def record(self, agent_tool: Any, session_id: Any, payload: Any) -> dict[str, Any]:
        agent_tool, session_id = session_key(agent_tool, session_id)
        if not isinstance(payload, dict):
            raise InvalidInput("請求內容必須是 JSON 物件")
        c = validate.Collector()
        validate.reject_unknown(c, payload, ("request_id", "session_title", "fingerprint", "result"))
        c.raise_if_any("處理紀錄無效")
        request_id = validate.request_id(payload.get("request_id"))
        c = validate.Collector()
        title = payload.get("session_title")
        if title is not None and (not isinstance(title, str) or len(title) > validate.LIMITS["session_title"]):
            c.add("session_title", "必須是 500 字內的文字")
        elif isinstance(title, str) and (problem := validate.control_char_message(title)):
            c.add("session_title", problem)
        fingerprint = payload.get("fingerprint")
        if fingerprint is not None and (not isinstance(fingerprint, str) or len(fingerprint) > 200):
            c.add("fingerprint", "必須是 200 字內的文字（sessions current 的 fingerprint）")
        result = _result_input(payload.get("result"), c)
        c.raise_if_any("處理紀錄無效")
        title = _clean(title)
        stored = {**(result or {}), "via": "distill", "title": title}
        payload_hash = sha256_text(
            canonical_json(
                {
                    "op": "session_record",
                    "agent_tool": agent_tool,
                    "session_id": session_id,
                    "title": title,
                    "fingerprint": fingerprint,
                    "result": result,
                }
            )
        )
        core = self.core
        with core._write_lock, closing(core.connect()) as conn:
            with db.write_txn(conn):
                replay = core._replay(conn, request_id, "session_record", payload_hash)
                if replay is None:
                    conn.execute(
                        "INSERT INTO ops_session_progress (agent_tool, session_id, fingerprint, last_job_id, result_json, processed_at)"
                        " VALUES (?, ?, ?, NULL, ?, ?) ON CONFLICT(agent_tool, session_id) DO UPDATE SET"
                        " fingerprint = excluded.fingerprint, last_job_id = NULL, result_json = excluded.result_json,"
                        " processed_at = excluded.processed_at",
                        (agent_tool, session_id, fingerprint, canonical_json(stored), utcnow_iso()),
                    )
                    core._remember(
                        conn,
                        request_id,
                        "session_record",
                        f"{agent_tool}:{session_id}",
                        payload_hash,
                        {"agent_tool": agent_tool, "session_id": session_id},
                    )
        return {**self.get(agent_tool, session_id), "replayed": replay is not None}

    # ------------------------------------------------------------------ 讀取

    def _records(self, conn: "sqlite3.Connection", key: tuple[str, str] | None = None) -> list[dict[str, Any]]:
        """處理紀錄與成果來源合成每段對話一筆（還沒有狀態）。"""
        progress_where = " WHERE p.agent_tool = ? AND p.session_id = ?" if key else ""
        source_where = " WHERE s.agent_tool = ? AND s.session_id = ?" if key else ""
        params = key or ()
        records: dict[tuple[str, str], dict[str, Any]] = {}
        for row in conn.execute(
            "SELECT p.agent_tool, p.session_id, p.fingerprint, p.last_job_id, p.result_json, p.processed_at,"
            " j.title AS job_title,"
            " COALESCE("
            "  (SELECT i.session_title FROM ops_batch_items i WHERE i.job_id = p.last_job_id"
            "    AND i.agent_tool = p.agent_tool AND i.session_id = p.session_id),"
            "  (SELECT i.session_title FROM ops_batch_items i WHERE i.agent_tool = p.agent_tool"
            "    AND i.session_id = p.session_id AND i.session_title IS NOT NULL ORDER BY i.updated_at DESC LIMIT 1)"
            " ) AS item_title"
            " FROM ops_session_progress p LEFT JOIN ops_batch_jobs j ON j.id = p.last_job_id" + progress_where,
            params,
        ):
            stored = _loads(row["result_json"])
            batch = row["last_job_id"] is not None
            own_title = stored.get("title") if isinstance(stored, dict) and not batch else None
            records[(row["agent_tool"], row["session_id"])] = {
                "agent_tool": row["agent_tool"],
                "session_id": row["session_id"],
                "title": _clean(own_title) or _clean(row["item_title"]),
                "processed_at": row["processed_at"],
                "via": "batch" if batch else "distill",
                "job": {"id": row["last_job_id"], "title": row["job_title"]} if batch else None,
                "result": _result_summary(stored),
                "memories": 0,
                "fingerprint": row["fingerprint"],
                "mark": transcripts.marker(row["fingerprint"], row["processed_at"]),
            }
        for row in conn.execute(
            "SELECT s.agent_tool, s.session_id, s.session_title, COUNT(DISTINCT ms.memory_id) AS memories,"
            " MAX(r.created_at) AS last_cited"
            " FROM sources s JOIN memory_sources ms ON ms.source_id = s.id"
            " JOIN memory_revisions r ON r.memory_id = ms.memory_id AND r.revision = ms.revision"
            + source_where
            + " GROUP BY s.id",
            params,
        ):
            record = records.get((row["agent_tool"], row["session_id"]))
            if record is not None:
                record["memories"] = row["memories"]
                record["title"] = record["title"] or _clean(row["session_title"])
                continue
            records[(row["agent_tool"], row["session_id"])] = {
                "agent_tool": row["agent_tool"],
                "session_id": row["session_id"],
                "title": _clean(row["session_title"]),
                "processed_at": row["last_cited"],
                "via": "source",
                "job": None,
                "result": None,
                "memories": row["memories"],
                "fingerprint": None,
                "mark": transcripts.Marker(None, row["last_cited"]),
            }
        return list(records.values())

    def list(self, *, status: str | None = None, limit: int = LIST_LIMIT, offset: int = 0) -> dict[str, Any]:
        if status in (None, "", "all"):
            status = None
        elif status not in STATUSES:
            raise InvalidInput(
                f"status 必須是 {', '.join(STATUSES)} 之一", details=[{"field": "status", "message": "值無效"}]
            )
        limit = validate.positive_int(limit, field="limit", minimum=1, maximum=LIST_MAX)
        offset = validate.positive_int(offset, field="offset", minimum=0)
        with closing(self.core.connect()) as conn:
            records = self._records(conn)
        index = transcripts.session_index()
        for record in records:
            _decorate(record, index)
        records.sort(key=lambda r: (r["processed_at"] or "", r["agent_tool"], r["session_id"]), reverse=True)
        counts = {"all": len(records), **{name: 0 for name in STATUSES}}
        for record in records:
            counts[record["status"]] += 1
        selected = [r for r in records if status is None or r["status"] == status]
        end = offset + limit
        return {
            "items": [{k: r[k] for k in ITEM_KEYS} for r in selected[offset:end]],
            "total": len(selected),
            "counts": counts,
            "next_offset": end if end < len(selected) else None,
        }

    def get(self, agent_tool: Any, session_id: Any) -> dict[str, Any]:
        agent_tool, session_id = session_key(agent_tool, session_id)
        with closing(self.core.connect()) as conn:
            records = self._records(conn, (agent_tool, session_id))
            memory_rows = conn.execute(
                "SELECT id, title, kind, status, current_revision FROM memories WHERE id IN ("
                " SELECT ms.memory_id FROM memory_sources ms JOIN sources s ON s.id = ms.source_id"
                " WHERE s.agent_tool = ? AND s.session_id = ?) ORDER BY updated_at DESC, id",
                (agent_tool, session_id),
            ).fetchall()
        if not records:
            return {"session": {"agent_tool": agent_tool, "session_id": session_id, "distilled": False}}
        record = records[0]
        path = _decorate(record, None)
        file_info = None
        if path is not None:
            try:
                stat = path.stat()
                file_info = {"modified_at": transcripts.iso_from_ns(stat.st_mtime_ns), "size_bytes": stat.st_size}
            except OSError:
                file_info = None
        session = {k: record[k] for k in ITEM_KEYS}
        session.update(
            distilled=True,
            project_dir=record["project_dir"],
            file=file_info,
            fingerprint=record["fingerprint"],
            memory_list=[
                {"id": r["id"], "title": r["title"], "kind": r["kind"], "status": r["status"], "revision": r["current_revision"]}
                for r in memory_rows
            ],
        )
        return {"session": session}
