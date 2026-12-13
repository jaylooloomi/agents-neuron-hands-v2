"""批次沉澱（S08）的工作與逐 session 進度。

批次沉澱共用單次沉澱的萃取、比對與保存（由 Agent 依 skill 執行），這裡只負責固定規則：
- 建立批次工作時記錄要處理的 sessions。處理過、之後沒有新訊息的 session 標為 skipped，避免重複保存（0.3.3，E64）：
  fingerprint 與上次相同就略過；不同時數上次沉澱之後的新訊息，宿主自己寫的紀錄不算。找不到紀錄檔時仍排進待處理。
- 沒帶 fingerprint 的 session，找得到紀錄檔就補上，處理完記下的沉澱點才準。
- 待處理、處理中或失敗的項目，以前處理過時附上 previous（時間、沉澱點與方式），技能據此只讀新的部分。
- 每個 session 的狀態（pending／running／done／failed／skipped）、嘗試次數、結果摘要與錯誤持久保存，中斷後可接續。
- 進度屬運作資料：不增加資料版本、不觸發快照同步。
"""

from __future__ import annotations

import json
import re
from contextlib import closing
from typing import TYPE_CHECKING, Any

from ..errors import InvalidInput, NotFound
from ..storage import db
from ..storage.schema import BATCH_ITEM_STATUSES
from ..util import canonical_json, new_id, sha256_text, utcnow_iso
from . import transcripts, validate
from .progress import previous, status_of

if TYPE_CHECKING:
    from .service import HandsCore

AGENT_TOOL_RE = re.compile(r"^[a-z0-9][a-z0-9._\-]*$")
JOB_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")
MAX_ITEMS = 500
MAX_RESULT_BYTES = 20000
TERMINAL = ("done", "skipped")


def _job_id(value: Any) -> str:
    if not isinstance(value, str) or not JOB_ID_RE.match(value.strip()):
        raise InvalidInput("批次工作 ID 格式無效", details=[{"field": "job_id", "message": "格式無效"}])
    return value.strip()


def _item_input(index: int, raw: Any, c: validate.Collector) -> dict[str, Any] | None:
    where = f"items[{index}]"
    if not isinstance(raw, dict):
        c.add(where, "必須是物件")
        return None
    validate.reject_unknown(c, raw, ("agent_tool", "session_id", "session_title", "fingerprint"), where=f"{where}.")
    agent_tool = raw.get("agent_tool")
    session_id = raw.get("session_id")
    if not isinstance(agent_tool, str) or not AGENT_TOOL_RE.match(agent_tool) or len(agent_tool) > validate.LIMITS["agent_tool"]:
        c.add(f"{where}.agent_tool", "必須是小寫代碼，例如 claude-code")
    if not isinstance(session_id, str) or not session_id.strip() or len(session_id) > validate.LIMITS["session_id"]:
        c.add(f"{where}.session_id", "為必填文字")
    title = raw.get("session_title")
    if title is not None and (not isinstance(title, str) or len(title) > validate.LIMITS["session_title"]):
        c.add(f"{where}.session_title", "必須是 500 字內的文字")
    fingerprint = raw.get("fingerprint")
    if fingerprint is not None and (not isinstance(fingerprint, str) or len(fingerprint) > 200):
        c.add(f"{where}.fingerprint", "必須是 200 字內的文字")
    if not isinstance(agent_tool, str) or not isinstance(session_id, str):
        return None
    return {
        "agent_tool": agent_tool,
        "session_id": session_id.strip(),
        "session_title": title.strip() if isinstance(title, str) and title.strip() else None,
        "fingerprint": fingerprint,
    }


class BatchStore:
    def __init__(self, core: "HandsCore") -> None:
        self.core = core

    # ------------------------------------------------------------------ 建立

    def create(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise InvalidInput("請求內容必須是 JSON 物件")
        c = validate.Collector()
        validate.reject_unknown(c, payload, ("request_id", "title", "scope", "items", "skip_processed"))
        c.raise_if_any("批次工作請求無效")
        request_id = validate.request_id(payload.get("request_id"))
        title = payload.get("title")
        if not isinstance(title, str) or not title.strip() or len(title) > validate.LIMITS["title"]:
            raise InvalidInput("title 為必填（200 字內），例如「2026-12-09 的對話」", details=[{"field": "title", "message": "為必填"}])
        scope = payload.get("scope") or {}
        if not isinstance(scope, dict):
            raise InvalidInput("scope 必須是物件（記錄日期、專案等選取條件）", details=[{"field": "scope", "message": "格式無效"}])
        raw_items = payload.get("items")
        if not isinstance(raw_items, list) or not (1 <= len(raw_items) <= MAX_ITEMS):
            raise InvalidInput(f"items 必須是 1–{MAX_ITEMS} 個 session", details=[{"field": "items", "message": "數量無效"}])
        skip_processed = validate.boolean(payload.get("skip_processed"), field="skip_processed", default=True)
        c = validate.Collector()
        items: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for index, raw in enumerate(raw_items):
            item = _item_input(index, raw, c)
            if item and (item["agent_tool"], item["session_id"]) not in seen:
                seen.add((item["agent_tool"], item["session_id"]))
                items.append(item)
        c.raise_if_any("批次工作的 session 清單無效")
        payload_hash = sha256_text(canonical_json({"op": "batch_create", "title": title.strip(), "scope": scope, "items": items, "skip": skip_processed}))
        checked = self._prepare(items, skip_processed)  # 在雜湊之後：重送時補上的 fingerprint 可能不同
        core = self.core
        with core._write_lock, closing(core.connect()) as conn:
            with db.write_txn(conn):
                replay = core._replay(conn, request_id, "batch_create", payload_hash)
                if replay is not None:
                    job_id = replay["id"]
                else:
                    job_id = core._unique_id(conn, "B", "ops_batch_jobs")
                    now = utcnow_iso()
                    conn.execute(
                        "INSERT INTO ops_batch_jobs (id, title, scope_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                        (job_id, title.strip(), canonical_json(scope), now, now),
                    )
                    for position, item in enumerate(items):
                        status, result = "pending", None
                        progress = conn.execute(
                            "SELECT fingerprint, last_job_id, processed_at FROM ops_session_progress WHERE agent_tool = ? AND session_id = ?",
                            (item["agent_tool"], item["session_id"]),
                        ).fetchone()
                        if skip_processed and progress is not None:
                            last = {"last_job_id": progress["last_job_id"], "processed_at": progress["processed_at"]}
                            if item["fingerprint"] is None or item["fingerprint"] == progress["fingerprint"]:
                                status, result = "skipped", {"reason": "already_processed", **last}
                            elif checked.get((item["agent_tool"], item["session_id"])) == (
                                progress["fingerprint"],
                                progress["processed_at"],
                                "no_new",
                            ):
                                since = transcripts.marker(progress["fingerprint"], progress["processed_at"]).since
                                status, result = "skipped", {"reason": "no_new_messages", **last, "since": since}
                        conn.execute(
                            "INSERT INTO ops_batch_items (job_id, position, agent_tool, session_id, session_title, fingerprint, status,"
                            " attempts, result_json, error, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, NULL, ?)",
                            (job_id, position, item["agent_tool"], item["session_id"], item["session_title"], item["fingerprint"], status,
                             canonical_json(result) if result else None, now),
                        )
                    core._remember(conn, request_id, "batch_create", job_id, payload_hash, {"id": job_id})
        job = self.get(job_id)
        job["replayed"] = replay is not None
        return job

    def _prepare(self, items: list[dict[str, Any]], skip_processed: bool) -> dict[tuple[str, str], tuple[Any, Any, str]]:
        """寫入前先讀紀錄檔：可能很大，不在持有寫入鎖時讀。

        - 沒帶 fingerprint、找得到紀錄檔的 session，補上 fingerprint（改動 items）。
        - 處理過、fingerprint 也不同的 session，先算好狀態：{(agent_tool, session_id): (fingerprint, processed_at, 狀態)}。
          交易內確認處理紀錄沒有在這段時間被改過，才依這個狀態略過。
        """
        index = transcripts.session_index()
        with closing(self.core.connect()) as conn:
            rows = {
                (r["agent_tool"], r["session_id"]): r
                for r in conn.execute("SELECT agent_tool, session_id, fingerprint, processed_at FROM ops_session_progress")
            }
        checked: dict[tuple[str, str], tuple[Any, Any, str]] = {}
        for item in items:
            key = (item["agent_tool"], item["session_id"])
            if item["fingerprint"] is None:
                path = transcripts.locate(item["agent_tool"], item["session_id"], index)
                if path is not None:
                    try:
                        item["fingerprint"] = transcripts.fingerprint_of(path)
                    except OSError:
                        pass
            row = rows.get(key)
            if not skip_processed or row is None or item["fingerprint"] is None or item["fingerprint"] == row["fingerprint"]:
                continue
            mark = transcripts.marker(row["fingerprint"], row["processed_at"])
            checked[key] = (row["fingerprint"], row["processed_at"], status_of(key[0], key[1], mark, index)["status"])
        return checked

    # ------------------------------------------------------------------ 讀取

    @staticmethod
    def _counts(conn, job_id: str) -> dict[str, int]:
        counts = {status: 0 for status in BATCH_ITEM_STATUSES}
        for row in conn.execute("SELECT status, COUNT(*) AS n FROM ops_batch_items WHERE job_id = ? GROUP BY status", (job_id,)):
            counts[row["status"]] = row["n"]
        counts["total"] = sum(counts[s] for s in BATCH_ITEM_STATUSES)
        return counts

    @staticmethod
    def _state(counts: dict[str, int]) -> str:
        return "completed" if counts["pending"] == 0 and counts["running"] == 0 and counts["failed"] == 0 else "open"

    def get(self, job_id: str) -> dict[str, Any]:
        job_id = _job_id(job_id)
        with closing(self.core.connect()) as conn:
            job = conn.execute("SELECT * FROM ops_batch_jobs WHERE id = ?", (job_id,)).fetchone()
            if job is None:
                raise NotFound(f"找不到批次工作 {job_id}", details={"id": job_id})
            rows = conn.execute("SELECT * FROM ops_batch_items WHERE job_id = ? ORDER BY position", (job_id,)).fetchall()
            counts = self._counts(conn, job_id)
            processed = {
                (r["agent_tool"], r["session_id"]): r
                for r in conn.execute(
                    "SELECT p.* FROM ops_session_progress p JOIN ops_batch_items i"
                    " ON i.agent_tool = p.agent_tool AND i.session_id = p.session_id WHERE i.job_id = ?",
                    (job_id,),
                )
            }
        items = [
            {
                "agent_tool": r["agent_tool"],
                "session_id": r["session_id"],
                "session_title": r["session_title"],
                "fingerprint": r["fingerprint"],
                "status": r["status"],
                "attempts": r["attempts"],
                "result": json.loads(r["result_json"]) if r["result_json"] else None,
                "error": r["error"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]
        for item in items:
            row = processed.get((item["agent_tool"], item["session_id"]))
            if row is not None and item["status"] in ("pending", "running", "failed"):
                item["previous"] = previous(row)
        next_item = next((i for i in items if i["status"] in ("running", "pending", "failed")), None)
        return {
            "id": job["id"],
            "title": job["title"],
            "scope": json.loads(job["scope_json"]),
            "state": self._state(counts),
            "counts": counts,
            "created_at": job["created_at"],
            "updated_at": job["updated_at"],
            "next": next_item,
            "items": items,
        }

    def list(self, limit: int = 20) -> dict[str, Any]:
        limit = validate.positive_int(limit, field="limit", minimum=1, maximum=100)
        with closing(self.core.connect()) as conn:
            jobs = conn.execute("SELECT id, title, created_at, updated_at FROM ops_batch_jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
            items = []
            for job in jobs:
                counts = self._counts(conn, job["id"])
                items.append({"id": job["id"], "title": job["title"], "state": self._state(counts), "counts": counts, "created_at": job["created_at"], "updated_at": job["updated_at"]})
        return {"items": items}

    # ------------------------------------------------------------------ 更新進度

    def update_item(self, job_id: str, payload: Any) -> dict[str, Any]:
        job_id = _job_id(job_id)
        if not isinstance(payload, dict):
            raise InvalidInput("請求內容必須是 JSON 物件")
        c = validate.Collector()
        validate.reject_unknown(c, payload, ("agent_tool", "session_id", "status", "result", "error", "fingerprint"))
        c.raise_if_any("進度更新無效")
        status = payload.get("status")
        if status not in BATCH_ITEM_STATUSES:
            raise InvalidInput(f"status 必須是 {', '.join(BATCH_ITEM_STATUSES)} 之一", details=[{"field": "status", "message": "值無效"}])
        agent_tool, session_id = payload.get("agent_tool"), payload.get("session_id")
        if not isinstance(agent_tool, str) or not isinstance(session_id, str):
            raise InvalidInput("需要 agent_tool 與 session_id", details=[{"field": "session_id", "message": "為必填"}])
        result = payload.get("result")
        if result is not None and (not isinstance(result, dict) or len(canonical_json(result).encode("utf-8")) > MAX_RESULT_BYTES):
            raise InvalidInput("result 必須是 20KB 內的物件（例如新增／更新的成果 id 清單）", details=[{"field": "result", "message": "格式無效"}])
        error = payload.get("error")
        if status == "failed" and (not isinstance(error, str) or not error.strip()):
            raise InvalidInput("status=failed 時需要 error 說明失敗原因", details=[{"field": "error", "message": "為必填"}])
        if error is not None and (not isinstance(error, str) or len(error) > validate.LIMITS["change_reason"]):
            raise InvalidInput("error 必須是 2000 字內的文字", details=[{"field": "error", "message": "格式無效"}])
        fingerprint = payload.get("fingerprint")
        if fingerprint is not None and (not isinstance(fingerprint, str) or len(fingerprint) > 200):
            raise InvalidInput("fingerprint 必須是 200 字內的文字", details=[{"field": "fingerprint", "message": "格式無效"}])
        core = self.core
        with core._write_lock, closing(core.connect()) as conn:
            with db.write_txn(conn):
                row = conn.execute(
                    "SELECT * FROM ops_batch_items WHERE job_id = ? AND agent_tool = ? AND session_id = ?", (job_id, agent_tool, session_id)
                ).fetchone()
                if row is None:
                    raise NotFound(f"批次工作 {job_id} 沒有 session {agent_tool}:{session_id}", details={"id": job_id, "session_id": session_id})
                now = utcnow_iso()
                attempts = row["attempts"] + (1 if status == "running" else 0)
                fp = fingerprint if isinstance(fingerprint, str) else row["fingerprint"]
                conn.execute(
                    "UPDATE ops_batch_items SET status = ?, attempts = ?, result_json = ?, error = ?, fingerprint = ?, updated_at = ?"
                    " WHERE job_id = ? AND agent_tool = ? AND session_id = ?",
                    (
                        status,
                        attempts,
                        canonical_json(result) if result is not None else row["result_json"],
                        error.strip() if isinstance(error, str) and status == "failed" else None,
                        fp,
                        now,
                        job_id,
                        agent_tool,
                        session_id,
                    ),
                )
                if status == "done":
                    conn.execute(
                        "INSERT INTO ops_session_progress (agent_tool, session_id, fingerprint, last_job_id, result_json, processed_at)"
                        " VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(agent_tool, session_id) DO UPDATE SET fingerprint = excluded.fingerprint,"
                        " last_job_id = excluded.last_job_id, result_json = excluded.result_json, processed_at = excluded.processed_at",
                        (agent_tool, session_id, fp, job_id, canonical_json(result) if result is not None else None, now),
                    )
                conn.execute("UPDATE ops_batch_jobs SET updated_at = ? WHERE id = ?", (now, job_id))
        job = self.get(job_id)
        item = next(i for i in job["items"] if i["agent_tool"] == agent_tool and i["session_id"] == session_id)
        return {"job": {k: job[k] for k in ("id", "title", "state", "counts", "next")}, "item": item}
