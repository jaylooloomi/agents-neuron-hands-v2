"""HandsCore：所有資料操作的單一入口（HTTP API、管理 CLI、測試共用）。

固定規則都在這裡：範圍、結構、來源、精確去重、重送識別、預期版本、交易、快取失效與同步安排。
語意判斷（萃取、分類、比對、是否值得保存）由 Agent／subagent 負責，不在這裡猜。
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from ..cache import MemoryCache
from ..errors import DuplicateContent, InvalidInput, NotFound, RequestConflict, VersionConflict
from ..storage import db, schema
from ..storage.schema import KINDS
from ..util import canonical_json, new_id, sha256_text, utcnow_iso
from . import records, search, validate
from .batches import BatchStore
from .progress import SessionStore

log = logging.getLogger("hands.core")

# 重送識別與計次去重紀錄的保存天數：同一 request_id 在此期間內（含服務重啟）保證不重複寫入、不重複計次。
RETENTION_DAYS = 30


class HandsCore:
    def __init__(
        self,
        db_path: Path | str,
        *,
        cache: MemoryCache | None = None,
        on_change: Callable[[int], None] | None = None,
    ) -> None:
        self.db_path = Path(db_path)
        self.cache = cache or MemoryCache()
        self.batches = BatchStore(self)
        self.sessions = SessionStore(self)
        self.on_change = on_change
        self._write_lock = threading.RLock()

    # ------------------------------------------------------------------ 基礎

    def connect(self) -> sqlite3.Connection:
        return db.connect(self.db_path)

    def health(self) -> dict[str, Any]:
        with closing(self.connect()) as conn:
            conn.execute("SELECT 1").fetchone()
            meta = schema.read_meta(conn)
        return {
            "db_ok": True,
            "db_path": str(self.db_path),
            "schema_version": int(meta["schema_version"]),
            "data_version": int(meta["data_version"]),
            "db_uuid": meta.get("db_uuid"),
        }

    def data_version(self) -> int:
        with closing(self.connect()) as conn:
            return schema.data_version(conn)

    def _after_write(self, ids: list[str], data_version: int) -> None:
        # 寫入不只改到 ids 本身：新關聯會改變目標成果的 incoming，補上的來源標題會改變共用該來源的成果。
        # 寫入頻率遠低於讀取，提交後整個清空快取，換取讀取不會拿到過時內容。
        self.cache.clear()
        if self.on_change is not None:
            try:
                self.on_change(data_version)
            except Exception:  # 同步安排失敗不影響已提交的保存結果
                log.exception("安排同步失敗（本機保存已成功）")

    def _unique_id(self, conn: sqlite3.Connection, prefix: str, table: str) -> str:
        for _ in range(20):
            candidate = new_id(prefix)
            if conn.execute(f"SELECT 1 FROM {table} WHERE id = ?", (candidate,)).fetchone() is None:
                return candidate
        raise RuntimeError(f"無法為 {table} 產生唯一 ID")

    # ------------------------------------------------------------------ 領域

    def list_domains(self) -> list[dict[str, Any]]:
        with closing(self.connect()) as conn:
            rows = conn.execute("SELECT id, code, name, status FROM domains ORDER BY rowid").fetchall()
        return [records.domain_view(row) for row in rows]

    def _resolve_domain(self, conn: sqlite3.Connection, value: str | None, *, for_write: bool) -> str | None:
        if value is None:
            return None
        row = conn.execute(
            "SELECT id, code, name, status FROM domains WHERE id = ? OR code = ? OR name = ?",
            (value, value.lower(), value),
        ).fetchone()
        if row is None:
            choices = "、".join(
                f"{r['code']}（{r['name']}）"
                for r in conn.execute("SELECT code, name FROM domains WHERE status = 'active' ORDER BY rowid")
            )
            raise InvalidInput(
                f"領域「{value}」不存在；可用領域：{choices}；不確定時填 null 表示未指定",
                details=[{"field": "domain", "message": "不存在"}],
            )
        if for_write and row["status"] != "active":
            raise InvalidInput(
                f"領域「{row['name']}」已停用，新的內容不能使用",
                details=[{"field": "domain", "message": "已停用"}],
            )
        return row["id"]

    # ------------------------------------------------------------------ 重送識別

    def _replay(
        self, conn: sqlite3.Connection, request_id: str, operation: str, payload_hash: str
    ) -> dict[str, Any] | None:
        row = conn.execute(
            "SELECT operation, payload_hash, response_json FROM ops_write_requests WHERE request_id = ?",
            (request_id,),
        ).fetchone()
        if row is None:
            return None
        if row["operation"] != operation or row["payload_hash"] != payload_hash:
            raise RequestConflict(
                f"request_id「{request_id}」已用於另一個內容不同的請求。重送同一請求時內容必須相同；新的請求請改用新的 request_id。",
                details={"request_id": request_id, "original_operation": row["operation"]},
            )
        result = json.loads(row["response_json"])
        result["replayed"] = True
        return result

    def _remember(
        self,
        conn: sqlite3.Connection,
        request_id: str,
        operation: str,
        target_id: str | None,
        payload_hash: str,
        result: dict[str, Any],
    ) -> None:
        conn.execute(
            "INSERT INTO ops_write_requests (request_id, operation, target_id, payload_hash, response_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (request_id, operation, target_id, payload_hash, canonical_json(result), utcnow_iso()),
        )

    # ------------------------------------------------------------------ 來源與關聯

    def _source_id(self, conn: sqlite3.Connection, source: validate.SourceInput) -> str:
        row = conn.execute(
            "SELECT id, session_title, agent_name FROM sources WHERE agent_tool = ? AND session_id = ?",
            (source.agent_tool, source.session_id),
        ).fetchone()
        if row is not None:
            # 來源識別資料只補空缺，不覆寫既有值（變更歷史的處理仍待定）。
            if source.session_title and not row["session_title"]:
                conn.execute("UPDATE sources SET session_title = ? WHERE id = ?", (source.session_title, row["id"]))
            if source.agent_name and not row["agent_name"]:
                conn.execute("UPDATE sources SET agent_name = ? WHERE id = ?", (source.agent_name, row["id"]))
            return row["id"]
        source_id = self._unique_id(conn, "S", "sources")
        conn.execute(
            "INSERT INTO sources (id, agent_tool, session_id, session_title, agent_name) VALUES (?, ?, ?, ?, ?)",
            (source_id, source.agent_tool, source.session_id, source.session_title, source.agent_name),
        )
        return source_id

    def _link_sources(
        self, conn: sqlite3.Connection, memory_id: str, revision: int, links: list[tuple[str, str]]
    ) -> None:
        for source_id, locator in links:
            conn.execute(
                "INSERT INTO memory_sources (id, memory_id, revision, source_id, locator) VALUES (?, ?, ?, ?, ?)",
                (self._unique_id(conn, "L", "memory_sources"), memory_id, revision, source_id, locator),
            )

    def _revision_links(self, conn: sqlite3.Connection, memory_id: str, revision: int) -> list[tuple[str, str]]:
        rows = conn.execute(
            "SELECT source_id, locator FROM memory_sources WHERE memory_id = ? AND revision = ? ORDER BY rowid",
            (memory_id, revision),
        ).fetchall()
        return [(row["source_id"], row["locator"]) for row in rows]

    def _add_relations(
        self, conn: sqlite3.Connection, from_id: str, relations: list[validate.RelationInput]
    ) -> list[dict[str, str]]:
        added: list[dict[str, str]] = []
        for relation in relations:
            if relation.to_memory_id == from_id:
                raise InvalidInput("成果不能和自己建立關聯", details=[{"field": "relations", "message": "自我關聯"}])
            if conn.execute("SELECT 1 FROM memories WHERE id = ?", (relation.to_memory_id,)).fetchone() is None:
                raise InvalidInput(
                    f"關聯目標 {relation.to_memory_id} 不存在",
                    details=[{"field": "relations", "message": f"{relation.to_memory_id} 不存在"}],
                )
            cursor = conn.execute(
                "INSERT OR IGNORE INTO memory_relations (id, from_memory_id, relation_type, to_memory_id)"
                " VALUES (?, ?, ?, ?)",
                (self._unique_id(conn, "R", "memory_relations"), from_id, relation.relation_type, relation.to_memory_id),
            )
            if cursor.rowcount == 1:
                added.append(relation.as_dict())
        return added

    def _check_fingerprint(
        self, conn: sqlite3.Connection, fp: str, exclude_id: str | None = None
    ) -> sqlite3.Row | None:
        return conn.execute(
            "SELECT f.memory_id, m.status, m.current_revision, m.title FROM ops_fingerprints f"
            " JOIN memories m ON m.id = f.memory_id WHERE f.fingerprint = ? AND f.memory_id IS NOT ? LIMIT 1",
            (fp, exclude_id),
        ).fetchone()

    def _insert_memory(
        self,
        conn: sqlite3.Connection,
        fields: dict[str, Any],
        domain_id: str | None,
        sources: list[validate.SourceInput],
        relations: list[validate.RelationInput],
        reason: str,
        fp: str,
        extra_links: list[tuple[str, str]] | None = None,
    ) -> tuple[str, list[tuple[str, str]], list[dict[str, str]]]:
        """在已開啟的寫入交易內新增成果與第 1 版（含來源、關聯與指紋）。呼叫端負責去重檢查與資料版本。"""
        memory_id = self._unique_id(conn, "M", "memories")
        now = utcnow_iso()
        record = {
            "id": memory_id,
            "title": fields["title"],
            "summary": fields["summary"],
            "keywords": fields["keywords"],
            "kind": fields["kind"],
            "domain_id": domain_id,
            "content_md": fields["content_md"],
            "applies_when": fields["applies_when"],
            "basis": fields["basis"],
            "verification_status": fields["verification_status"],
            "suggested_prompt": fields["suggested_prompt"],
            "status": "active",
            "created_at": now,
            "updated_at": now,
        }
        conn.execute(
            "INSERT INTO memories (id, title, summary, keywords, kind, domain_id, content_md, applies_when,"
            " basis, verification_status, suggested_prompt, status, current_revision, created_at, updated_at, use_count)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', 1, ?, ?, 0)",
            (
                memory_id,
                record["title"],
                record["summary"],
                json.dumps(record["keywords"], ensure_ascii=False),
                record["kind"],
                domain_id,
                record["content_md"],
                record["applies_when"],
                record["basis"],
                record["verification_status"],
                record["suggested_prompt"],
                now,
                now,
            ),
        )
        conn.execute(
            "INSERT INTO memory_revisions (memory_id, revision, snapshot_json, change_reason, created_at)"
            " VALUES (?, 1, ?, ?, ?)",
            (memory_id, records.snapshot_json(record, 1), reason, now),
        )
        links: list[tuple[str, str]] = []
        for source in sources:
            link = (self._source_id(conn, source), source.locator)
            if link not in links:
                links.append(link)
        for link in extra_links or []:
            if link not in links:
                links.append(link)
        self._link_sources(conn, memory_id, 1, links)
        added_relations = self._add_relations(conn, memory_id, relations)
        conn.execute("INSERT INTO ops_fingerprints (memory_id, fingerprint) VALUES (?, ?)", (memory_id, fp))
        return memory_id, links, added_relations

    def _write_revision(
        self,
        conn: sqlite3.Connection,
        memory_id: str,
        current: dict[str, Any],
        proposed: dict[str, Any],
        changed_fields: list[str],
        links: list[tuple[str, str]],
        relations: list[validate.RelationInput],
        reason: str,
    ) -> dict[str, Any]:
        """在已開啟的寫入交易內保存新版本：目前內容、完整版本快照、該版全部來源、關聯與指紋。"""
        fp = records.fingerprint(proposed["kind"], proposed["content_md"], proposed["applies_when"])
        if {"kind", "content_md", "applies_when"} & set(changed_fields):
            other = self._check_fingerprint(conn, fp, exclude_id=memory_id)
            if other is not None:
                raise DuplicateContent(
                    f"更新後的內容會與成果 {other['memory_id']}「{other['title']}」完全相同；請改為比對後合併或略過。",
                    details={"id": memory_id, "duplicate_of": other["memory_id"]},
                )
        expected = current["current_revision"]
        revision = expected + 1
        now = utcnow_iso()
        proposed = dict(proposed, updated_at=now)
        cursor = conn.execute(
            "UPDATE memories SET title = ?, summary = ?, keywords = ?, kind = ?, domain_id = ?, content_md = ?,"
            " applies_when = ?, basis = ?, verification_status = ?, suggested_prompt = ?, status = ?,"
            " current_revision = ?, updated_at = ?"
            " WHERE id = ? AND current_revision = ?",
            (
                proposed["title"],
                proposed["summary"],
                json.dumps(proposed["keywords"], ensure_ascii=False),
                proposed["kind"],
                proposed["domain_id"],
                proposed["content_md"],
                proposed["applies_when"],
                proposed["basis"],
                proposed["verification_status"],
                proposed["suggested_prompt"],
                proposed["status"],
                revision,
                now,
                memory_id,
                expected,
            ),
        )
        if cursor.rowcount != 1:  # 理論上不會發生：已在同一個寫入交易內檢查版本
            raise VersionConflict(f"{memory_id} 在保存時版本已改變，請重新讀取。", details={"id": memory_id})
        conn.execute(
            "INSERT INTO memory_revisions (memory_id, revision, snapshot_json, change_reason, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (memory_id, revision, records.snapshot_json(proposed, revision), reason, now),
        )
        self._link_sources(conn, memory_id, revision, links)
        added_relations = self._add_relations(conn, memory_id, relations)
        conn.execute("UPDATE ops_fingerprints SET fingerprint = ? WHERE memory_id = ?", (fp, memory_id))
        return {"revision": revision, "previous_revision": expected, "relations_added": added_relations}

    def _pending_relations(
        self, conn: sqlite3.Connection, memory_id: str, relations: list[validate.RelationInput]
    ) -> list[validate.RelationInput]:
        return [
            r
            for r in relations
            if conn.execute(
                "SELECT 1 FROM memory_relations WHERE from_memory_id = ? AND relation_type = ? AND to_memory_id = ?",
                (memory_id, r.relation_type, r.to_memory_id),
            ).fetchone()
            is None
        ]

    # ------------------------------------------------------------------ 新增

    def create(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise InvalidInput("請求內容必須是 JSON 物件")
        c = validate.Collector()
        allowed = validate.MEMORY_FIELDS + ("request_id", "sources", "relations", "change_reason")
        validate.reject_unknown(c, payload, allowed)
        c.raise_if_any("新增請求無效")
        request_id = validate.request_id(payload.get("request_id"))
        fields = validate.memory_fields({k: payload[k] for k in validate.MEMORY_FIELDS if k in payload}, partial=False)
        sources = validate.sources(payload.get("sources"), required=True)
        relations = validate.relations(payload.get("relations"))
        reason = validate.change_reason(payload, required=False, default="建立成果")
        payload_hash = sha256_text(
            canonical_json(
                {
                    "op": "create",
                    "fields": fields,
                    "sources": [s.as_dict() for s in sources],
                    "relations": [r.as_dict() for r in relations],
                    "change_reason": reason,
                }
            )
        )
        with self._write_lock, closing(self.connect()) as conn:
            with db.write_txn(conn):
                replay = self._replay(conn, request_id, "create", payload_hash)
                if replay is not None:
                    return replay
                domain_id = self._resolve_domain(conn, fields["domain"], for_write=True)
                fp = records.fingerprint(fields["kind"], fields["content_md"], fields["applies_when"])
                duplicate = self._check_fingerprint(conn, fp)
                if duplicate is not None:
                    result = {
                        "result": "duplicate",
                        "saved": False,
                        "id": duplicate["memory_id"],
                        "revision": duplicate["current_revision"],
                        "existing_status": duplicate["status"],
                        "existing_title": duplicate["title"],
                        "message": "內容與既有成果完全相同（類型、正文與適用條件一致），未新增。",
                    }
                    self._remember(conn, request_id, "create", duplicate["memory_id"], payload_hash, result)
                    return {**result, "replayed": False}
                memory_id, links, added_relations = self._insert_memory(conn, fields, domain_id, sources, relations, reason, fp)
                data_version = schema.bump_data_version(conn)
                result = {
                    "result": "created",
                    "saved": True,
                    "id": memory_id,
                    "revision": 1,
                    "data_version": data_version,
                    "sources_linked": len(links),
                    "relations_added": added_relations,
                }
                self._remember(conn, request_id, "create", memory_id, payload_hash, result)
        self._after_write([memory_id], data_version)
        return {**result, "replayed": False}

    # ------------------------------------------------------------------ 更新

    def update(self, memory_id: str, payload: Any) -> dict[str, Any]:
        memory_id = validate.memory_id(memory_id)
        if not isinstance(payload, dict):
            raise InvalidInput("請求內容必須是 JSON 物件")
        c = validate.Collector()
        validate.reject_unknown(
            c, payload, ("request_id", "expected_revision", "changes", "change_reason", "sources", "relations")
        )
        c.raise_if_any("更新請求無效")
        request_id = validate.request_id(payload.get("request_id"))
        expected = validate.positive_int(payload.get("expected_revision"), field="expected_revision")
        changes = validate.memory_fields(payload.get("changes") or {}, partial=True, where="changes.")
        reason = validate.change_reason(payload, required=True)
        new_sources = validate.sources(payload.get("sources"), required=False)
        relations = validate.relations(payload.get("relations"))
        if not changes and not new_sources and not relations:
            raise InvalidInput(
                "沒有任何變更：changes、sources、relations 至少要提供一項",
                details=[{"field": "changes", "message": "為空"}],
            )
        payload_hash = sha256_text(
            canonical_json(
                {
                    "op": "update",
                    "id": memory_id,
                    "expected_revision": expected,
                    "changes": changes,
                    "change_reason": reason,
                    "sources": [s.as_dict() for s in new_sources],
                    "relations": [r.as_dict() for r in relations],
                }
            )
        )
        with self._write_lock, closing(self.connect()) as conn:
            with db.write_txn(conn):
                replay = self._replay(conn, request_id, "update", payload_hash)
                if replay is not None:
                    return replay
                row = conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
                if row is None:
                    raise NotFound(f"找不到成果 {memory_id}", details={"id": memory_id})
                current = records.memory_row(row)
                if current["current_revision"] != expected:
                    raise VersionConflict(
                        f"版本衝突：{memory_id} 目前是第 {current['current_revision']} 版，請求預期第 {expected} 版。"
                        "請重新讀取最新內容、重新比對後再送出，不要直接覆蓋。",
                        details={"id": memory_id, "current_revision": current["current_revision"], "expected_revision": expected},
                    )
                proposed = dict(current)
                for name, value in changes.items():
                    if name == "domain":
                        resolved = self._resolve_domain(conn, value, for_write=False)
                        if resolved != current["domain_id"]:
                            # 改到另一個領域時，該領域必須是啟用中；維持原領域則不受停用影響。
                            resolved = self._resolve_domain(conn, value, for_write=True)
                        proposed["domain_id"] = resolved
                    else:
                        proposed[name] = value
                changed_fields = [name for name in records.CONTENT_FIELDS if proposed[name] != current[name]]
                old_links = self._revision_links(conn, memory_id, current["current_revision"])
                added_links: list[tuple[str, str]] = []
                for source in new_sources:
                    link = (self._source_id(conn, source), source.locator)
                    if link not in old_links and link not in added_links:
                        added_links.append(link)
                pending_relations = self._pending_relations(conn, memory_id, relations)
                if not changed_fields and not added_links and not pending_relations:
                    result = {
                        "result": "no_change",
                        "saved": False,
                        "id": memory_id,
                        "revision": current["current_revision"],
                        "message": "內容、來源與關聯都與目前版本相同，未建立新版本。",
                    }
                    self._remember(conn, request_id, "update", memory_id, payload_hash, result)
                    return {**result, "replayed": False}
                # 每個版本保存當時全部有效來源：沿用上一版的來源，再加上這次新增的來源。
                written = self._write_revision(
                    conn, memory_id, current, proposed, changed_fields, old_links + added_links, pending_relations, reason
                )
                revision = written["revision"]
                added_relations = written["relations_added"]
                data_version = schema.bump_data_version(conn)
                result = {
                    "result": "updated",
                    "saved": True,
                    "id": memory_id,
                    "revision": revision,
                    "previous_revision": current["current_revision"],
                    "changed_fields": changed_fields,
                    "sources_added": len(added_links),
                    "relations_added": added_relations,
                    "data_version": data_version,
                }
                self._remember(conn, request_id, "update", memory_id, payload_hash, result)
        self._after_write([memory_id], data_version)
        return {**result, "replayed": False}

    # ------------------------------------------------------------------ 歷史、單筆還原（S06）

    def _revision_sources(self, conn: sqlite3.Connection, memory_id: str, revision: int) -> list[dict[str, Any]]:
        rows = conn.execute(
            "SELECT ms.source_id, ms.locator, s.agent_tool, s.session_id, s.session_title, s.agent_name"
            " FROM memory_sources ms JOIN sources s ON s.id = ms.source_id"
            " WHERE ms.memory_id = ? AND ms.revision = ? ORDER BY ms.rowid",
            (memory_id, revision),
        ).fetchall()
        return [records.source_view(row) for row in rows]

    def revisions(self, memory_id: str) -> dict[str, Any]:
        """列出成果的全部版本（不含正文），標出每版改了哪些欄位。維護讀取，不計次。"""
        memory_id = validate.memory_id(memory_id)
        with closing(self.connect()) as conn:
            current = conn.execute("SELECT current_revision, title, status FROM memories WHERE id = ?", (memory_id,)).fetchone()
            if current is None:
                raise NotFound(f"找不到成果 {memory_id}", details={"id": memory_id})
            rows = conn.execute(
                "SELECT revision, snapshot_json, change_reason, created_at FROM memory_revisions WHERE memory_id = ? ORDER BY revision",
                (memory_id,),
            ).fetchall()
            items = []
            previous: dict[str, Any] | None = None
            for row in rows:
                snapshot = json.loads(row["snapshot_json"])
                changed = (
                    [name for name in records.CONTENT_FIELDS if previous is not None and snapshot.get(name) != previous.get(name)]
                    if previous is not None
                    else []
                )
                items.append(
                    {
                        "revision": row["revision"],
                        "title": snapshot.get("title"),
                        "status": snapshot.get("status"),
                        "change_reason": row["change_reason"],
                        "created_at": row["created_at"],
                        "changed_fields": changed,
                        "sources": self._revision_sources(conn, memory_id, row["revision"]),
                    }
                )
                previous = snapshot
        return {"id": memory_id, "current_revision": current["current_revision"], "items": items}

    def revision(self, memory_id: str, revision: Any) -> dict[str, Any]:
        """讀取某一版的完整內容快照與該版來源。維護讀取，不計次。"""
        memory_id = validate.memory_id(memory_id)
        number = validate.positive_int(revision, field="revision")
        with closing(self.connect()) as conn:
            row = conn.execute(
                "SELECT r.snapshot_json, r.change_reason, r.created_at, m.current_revision FROM memory_revisions r"
                " JOIN memories m ON m.id = r.memory_id WHERE r.memory_id = ? AND r.revision = ?",
                (memory_id, number),
            ).fetchone()
            if row is None:
                raise NotFound(f"找不到成果 {memory_id} 的第 {number} 版", details={"id": memory_id, "revision": number})
            snapshot = json.loads(row["snapshot_json"])
            domain = None
            if snapshot.get("domain_id"):
                d = conn.execute("SELECT id, code, name, status FROM domains WHERE id = ?", (snapshot["domain_id"],)).fetchone()
                domain = records.domain_view(d)
            return {
                "id": memory_id,
                "revision": number,
                "current_revision": row["current_revision"],
                "is_current": number == row["current_revision"],
                "change_reason": row["change_reason"],
                "created_at": row["created_at"],
                "content": {
                    "title": snapshot.get("title"),
                    "summary": snapshot.get("summary"),
                    "keywords": snapshot.get("keywords"),
                    "kind": snapshot.get("kind"),
                    "domain": domain,
                    "content_md": snapshot.get("content_md"),
                    "applies_when": snapshot.get("applies_when"),
                    "basis": snapshot.get("basis"),
                    "verification_status": snapshot.get("verification_status"),
                    "suggested_prompt": snapshot.get("suggested_prompt"),
                    "status": snapshot.get("status"),
                },
                "sources": self._revision_sources(conn, memory_id, number),
            }

    RESTORE_FIELDS = (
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
    )

    def restore(self, memory_id: str, payload: Any) -> dict[str, Any]:
        """單筆還原：以指定舊版的內容建立新版本（不刪除任何歷史）。啟用／停用狀態維持目前值。"""
        memory_id = validate.memory_id(memory_id)
        if not isinstance(payload, dict):
            raise InvalidInput("請求內容必須是 JSON 物件")
        c = validate.Collector()
        validate.reject_unknown(c, payload, ("request_id", "expected_revision", "revision", "change_reason", "sources"))
        c.raise_if_any("還原請求無效")
        request_id = validate.request_id(payload.get("request_id"))
        expected = validate.positive_int(payload.get("expected_revision"), field="expected_revision")
        target = validate.positive_int(payload.get("revision"), field="revision")
        reason = validate.change_reason(payload, required=True)
        new_sources = validate.sources(payload.get("sources"), required=False)
        payload_hash = sha256_text(
            canonical_json(
                {
                    "op": "restore",
                    "id": memory_id,
                    "expected_revision": expected,
                    "revision": target,
                    "change_reason": reason,
                    "sources": [s.as_dict() for s in new_sources],
                }
            )
        )
        with self._write_lock, closing(self.connect()) as conn:
            with db.write_txn(conn):
                replay = self._replay(conn, request_id, "restore", payload_hash)
                if replay is not None:
                    return replay
                row = conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
                if row is None:
                    raise NotFound(f"找不到成果 {memory_id}", details={"id": memory_id})
                current = records.memory_row(row)
                if current["current_revision"] != expected:
                    raise VersionConflict(
                        f"版本衝突：{memory_id} 目前是第 {current['current_revision']} 版，請求預期第 {expected} 版。請重新讀取後再決定。",
                        details={"id": memory_id, "current_revision": current["current_revision"], "expected_revision": expected},
                    )
                old = conn.execute(
                    "SELECT snapshot_json FROM memory_revisions WHERE memory_id = ? AND revision = ?", (memory_id, target)
                ).fetchone()
                if old is None:
                    raise NotFound(f"找不到成果 {memory_id} 的第 {target} 版", details={"id": memory_id, "revision": target})
                snapshot = json.loads(old["snapshot_json"])
                proposed = dict(current)
                for name in self.RESTORE_FIELDS:
                    proposed[name] = snapshot.get(name)
                notes: list[str] = []
                if proposed["domain_id"] is not None and proposed["domain_id"] != current["domain_id"]:
                    domain = conn.execute("SELECT name, status FROM domains WHERE id = ?", (proposed["domain_id"],)).fetchone()
                    if domain is None or domain["status"] != "active":
                        # 新內容不能使用已停用的領域；還原時保留目前領域並在結果說明。
                        label = domain["name"] if domain is not None else proposed["domain_id"]
                        notes.append(f"第 {target} 版的領域「{label}」已停用或不存在，保留目前領域。")
                        proposed["domain_id"] = current["domain_id"]
                changed_fields = [name for name in records.CONTENT_FIELDS if proposed[name] != current[name]]
                # 還原後的內容以該版當時的來源為依據，另可附上這次的新來源。
                links = self._revision_links(conn, memory_id, target)
                for source in new_sources:
                    link = (self._source_id(conn, source), source.locator)
                    if link not in links:
                        links.append(link)
                current_links = self._revision_links(conn, memory_id, current["current_revision"])
                if not changed_fields and links == current_links:
                    result = {
                        "result": "no_change",
                        "saved": False,
                        "id": memory_id,
                        "revision": current["current_revision"],
                        "message": f"目前內容與第 {target} 版相同，未建立新版本。",
                    }
                    self._remember(conn, request_id, "restore", memory_id, payload_hash, result)
                    return {**result, "replayed": False}
                full_reason = f"還原至第 {target} 版：{reason}"
                written = self._write_revision(conn, memory_id, current, proposed, changed_fields, links, [], full_reason)
                data_version = schema.bump_data_version(conn)
                result = {
                    "result": "restored",
                    "saved": True,
                    "id": memory_id,
                    "revision": written["revision"],
                    "previous_revision": written["previous_revision"],
                    "restored_from": target,
                    "changed_fields": changed_fields,
                    "data_version": data_version,
                }
                if notes:
                    result["notes"] = notes
                self._remember(conn, request_id, "restore", memory_id, payload_hash, result)
        self._after_write([memory_id], data_version)
        return {**result, "replayed": False}

    # ------------------------------------------------------------------ 合併整理（S09）

    def merge(self, payload: Any) -> dict[str, Any]:
        """把多筆成果整併成一筆新成果：同一交易內新增合併成果（derived_from 各原成果、沿用原來源），
        並以修改原因停用被取代的原成果。不刪除任何資料。"""
        if not isinstance(payload, dict):
            raise InvalidInput("請求內容必須是 JSON 物件")
        c = validate.Collector()
        validate.reject_unknown(c, payload, ("request_id", "memory", "replaces", "change_reason"))
        c.raise_if_any("合併請求無效")
        request_id = validate.request_id(payload.get("request_id"))
        reason = validate.change_reason(payload, required=True)
        memory = payload.get("memory")
        if not isinstance(memory, dict):
            raise InvalidInput("memory 必須是合併後成果的內容物件", details=[{"field": "memory", "message": "格式無效"}])
        c = validate.Collector()
        validate.reject_unknown(c, memory, validate.MEMORY_FIELDS + ("sources", "relations", "change_reason"), where="memory.")
        c.raise_if_any("合併後成果內容無效")
        fields = validate.memory_fields({k: memory[k] for k in validate.MEMORY_FIELDS if k in memory}, partial=False, where="memory.")
        sources = validate.sources(memory.get("sources"), required=False)
        relations = validate.relations(memory.get("relations"))
        # 新成果第 1 版也記下整併理由，從新成果本身就能看出為什麼整併（不必順著 derived_from 找原成果）。
        prefix = "整併既有成果："
        room = validate.LIMITS["change_reason"] - len(prefix)
        create_reason = validate.change_reason(
            memory, required=False, default=prefix + (reason if len(reason) <= room else reason[: room - 1] + "…")
        )
        replaces_raw = payload.get("replaces")
        if not isinstance(replaces_raw, list) or not (1 <= len(replaces_raw) <= validate.LIMITS["ids"]):
            raise InvalidInput("replaces 必須是 1 筆以上被取代成果的清單", details=[{"field": "replaces", "message": "格式無效"}])
        replaces: list[tuple[str, int]] = []
        for index, item in enumerate(replaces_raw):
            if not isinstance(item, dict):
                raise InvalidInput("replaces 的每一項都需要 id 與 expected_revision", details=[{"field": f"replaces[{index}]", "message": "格式無效"}])
            replaces.append((validate.memory_id(item.get("id")), validate.positive_int(item.get("expected_revision"), field=f"replaces[{index}].expected_revision")))
        if len({mid for mid, _ in replaces}) != len(replaces):
            raise InvalidInput("replaces 不能重複列同一筆成果", details=[{"field": "replaces", "message": "重複"}])
        payload_hash = sha256_text(
            canonical_json(
                {
                    "op": "merge",
                    "fields": fields,
                    "sources": [s.as_dict() for s in sources],
                    "relations": [r.as_dict() for r in relations],
                    "create_reason": create_reason,
                    "replaces": replaces,
                    "change_reason": reason,
                }
            )
        )
        with self._write_lock, closing(self.connect()) as conn:
            with db.write_txn(conn):
                replay = self._replay(conn, request_id, "merge", payload_hash)
                if replay is not None:
                    return replay
                originals: list[dict[str, Any]] = []
                for memory_id, expected in replaces:
                    row = conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
                    if row is None:
                        raise NotFound(f"找不到成果 {memory_id}", details={"id": memory_id})
                    current = records.memory_row(row)
                    if current["current_revision"] != expected:
                        raise VersionConflict(
                            f"版本衝突：{memory_id} 目前是第 {current['current_revision']} 版，請求預期第 {expected} 版。請重新讀取後再整併。",
                            details={"id": memory_id, "current_revision": current["current_revision"], "expected_revision": expected},
                        )
                    if current["status"] != "active":
                        raise InvalidInput(f"成果 {memory_id} 已停用，不需要再被取代", details=[{"field": "replaces", "message": f"{memory_id} 已停用"}])
                    originals.append(current)
                domain_id = self._resolve_domain(conn, fields["domain"], for_write=True)
                fp = records.fingerprint(fields["kind"], fields["content_md"], fields["applies_when"])
                duplicate = self._check_fingerprint(conn, fp)
                if duplicate is not None:
                    if duplicate["memory_id"] in {mid for mid, _ in replaces}:
                        raise InvalidInput(
                            f"合併後的內容與被取代的 {duplicate['memory_id']} 完全相同：請改為更新該筆並停用其他筆。",
                            details=[{"field": "memory.content_md", "message": "與被取代成果相同"}],
                        )
                    raise DuplicateContent(
                        f"合併後的內容與成果 {duplicate['memory_id']}「{duplicate['title']}」完全相同。",
                        details={"duplicate_of": duplicate["memory_id"]},
                    )
                carried: list[tuple[str, str]] = []
                for original in originals:
                    for link in self._revision_links(conn, original["id"], original["current_revision"]):
                        if link not in carried:
                            carried.append(link)
                derived = [validate.RelationInput("derived_from", original["id"]) for original in originals]
                all_relations = derived + [r for r in relations if r.as_dict() not in [d.as_dict() for d in derived]]
                new_id, links, added_relations = self._insert_memory(
                    conn, fields, domain_id, sources, all_relations, create_reason, fp, extra_links=carried
                )
                disabled = []
                for original in originals:
                    proposed = dict(original, status="disabled")
                    links_now = self._revision_links(conn, original["id"], original["current_revision"])
                    written = self._write_revision(
                        conn, original["id"], original, proposed, ["status"], links_now, [], f"併入 {new_id}：{reason}"
                    )
                    disabled.append({"id": original["id"], "revision": written["revision"]})
                data_version = schema.bump_data_version(conn)
                result = {
                    "result": "merged",
                    "saved": True,
                    "id": new_id,
                    "revision": 1,
                    "sources_linked": len(links),
                    "relations_added": added_relations,
                    "disabled": disabled,
                    "data_version": data_version,
                }
                self._remember(conn, request_id, "merge", new_id, payload_hash, result)
        self._after_write([new_id] + [d["id"] for d in disabled], data_version)
        return {**result, "replayed": False}

    # ------------------------------------------------------------------ 讀取

    def _load_record(self, conn: sqlite3.Connection, memory_id: str) -> dict[str, Any] | None:
        row = conn.execute(
            "SELECT m.*, d.code AS d_code, d.name AS d_name, d.status AS d_status"
            " FROM memories m LEFT JOIN domains d ON d.id = m.domain_id WHERE m.id = ?",
            (memory_id,),
        ).fetchone()
        if row is None:
            return None
        sources = conn.execute(
            "SELECT ms.source_id, ms.locator, s.agent_tool, s.session_id, s.session_title, s.agent_name"
            " FROM memory_sources ms JOIN sources s ON s.id = ms.source_id"
            " WHERE ms.memory_id = ? AND ms.revision = ? ORDER BY ms.rowid",
            (memory_id, row["current_revision"]),
        ).fetchall()
        outgoing = conn.execute(
            "SELECT relation_type, to_memory_id FROM memory_relations WHERE from_memory_id = ? ORDER BY rowid",
            (memory_id,),
        ).fetchall()
        incoming = conn.execute(
            "SELECT relation_type, from_memory_id FROM memory_relations WHERE to_memory_id = ? ORDER BY rowid",
            (memory_id,),
        ).fetchall()
        domain = None
        if row["domain_id"] is not None:
            domain = {"id": row["domain_id"], "code": row["d_code"], "name": row["d_name"], "status": row["d_status"]}
        return {
            "id": row["id"],
            "title": row["title"],
            "summary": row["summary"],
            "keywords": json.loads(row["keywords"]),
            "kind": row["kind"],
            "domain": domain,
            "content_md": row["content_md"],
            "applies_when": row["applies_when"],
            "basis": row["basis"],
            "verification_status": row["verification_status"],
            "suggested_prompt": row["suggested_prompt"],
            "status": row["status"],
            "current_revision": row["current_revision"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "sources": [records.source_view(s) for s in sources],
            "relations": {
                "outgoing": [{"type": r["relation_type"], "to": r["to_memory_id"]} for r in outgoing],
                "incoming": [{"type": r["relation_type"], "from": r["from_memory_id"]} for r in incoming],
            },
        }

    def get(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise InvalidInput("請求內容必須是 JSON 物件")
        c = validate.Collector()
        validate.reject_unknown(c, payload, ("ids", "purpose", "request_id"))
        c.raise_if_any("讀取請求無效")
        ids = validate.memory_ids(payload.get("ids"))
        purpose = validate.purpose(payload.get("purpose"))
        request_id = None
        if purpose == "task":
            request_id = validate.request_id(payload.get("request_id"))
        found: dict[str, dict[str, Any]] = {}
        missing: list[str] = []
        generation = self.cache.generation()
        for memory_id in ids:
            cached = self.cache.get_item(memory_id)
            if cached is not None:
                found[memory_id] = cached
            else:
                missing.append(memory_id)
        not_found: list[str] = []
        if missing:
            with closing(self.connect()) as conn, db.read_txn(conn):
                for memory_id in missing:
                    record = self._load_record(conn, memory_id)
                    if record is None:
                        not_found.append(memory_id)
                        continue
                    found[memory_id] = record
                    self.cache.put_item(memory_id, record, generation)
        loadable = [memory_id for memory_id in ids if memory_id in found]
        unavailable: list[dict[str, str]] = []
        if purpose == "task":
            # 任務載入只提供啟用中的成果；停用的成果只能用維護讀取查看。
            unavailable = [
                {"id": memory_id, "status": found[memory_id]["status"]}
                for memory_id in loadable
                if found[memory_id]["status"] != "active"
            ]
            loadable = [memory_id for memory_id in loadable if found[memory_id]["status"] == "active"]
            counts, counted, already = self._count_task_loads(loadable, request_id)
        else:
            counts, counted, already = self._read_use_counts(loadable), [], []
        items = [dict(found[memory_id], use_count=counts.get(memory_id, 0)) for memory_id in loadable]
        return {
            "purpose": purpose,
            "request_id": request_id,
            "items": items,
            "not_found": not_found,
            "unavailable": unavailable,
            "counted": counted,
            "already_counted": already,
        }

    def _read_use_counts(self, ids: list[str]) -> dict[str, int]:
        if not ids:
            return {}
        marks = ", ".join("?" for _ in ids)
        with closing(self.connect()) as conn:
            rows = conn.execute(f"SELECT id, use_count FROM memories WHERE id IN ({marks})", ids).fetchall()
        return {row["id"]: row["use_count"] for row in rows}

    def _count_task_loads(
        self, ids: list[str], request_id: str | None
    ) -> tuple[dict[str, int], list[str], list[str]]:
        """任務載入計次：每個 (request_id, 成果) 只計一次，紀錄與累加在同一個短交易內提交。"""
        if not ids or request_id is None:
            return {}, [], []
        counted: list[str] = []
        already: list[str] = []
        now = utcnow_iso()
        with self._write_lock, closing(self.connect()) as conn:
            with db.write_txn(conn):
                for memory_id in ids:
                    cursor = conn.execute(
                        "INSERT OR IGNORE INTO ops_read_events (request_id, memory_id, counted_at) VALUES (?, ?, ?)",
                        (request_id, memory_id, now),
                    )
                    if cursor.rowcount == 1:
                        conn.execute("UPDATE memories SET use_count = use_count + 1 WHERE id = ?", (memory_id,))
                        counted.append(memory_id)
                    else:
                        already.append(memory_id)
                marks = ", ".join("?" for _ in ids)
                rows = conn.execute(f"SELECT id, use_count FROM memories WHERE id IN ({marks})", ids).fetchall()
        return {row["id"]: row["use_count"] for row in rows}, counted, already

    # ------------------------------------------------------------------ 查找與概覽

    def _corpus(self) -> tuple[dict[str, dict[str, Any]], list[search.SearchDoc]]:
        cached = self.cache.get_corpus()
        if cached is not None:
            return cached
        generation = self.cache.generation()
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT m.id, m.title, m.summary, m.keywords, m.kind, m.domain_id, m.applies_when, m.content_md,"
                " m.suggested_prompt, m.status, m.current_revision, m.updated_at, m.use_count, d.code AS d_code, d.name AS d_name"
                " FROM memories m LEFT JOIN domains d ON d.id = m.domain_id"
            ).fetchall()
        views: dict[str, dict[str, Any]] = {}
        docs: list[search.SearchDoc] = []
        for row in rows:
            record = dict(row)
            record["keywords"] = json.loads(record["keywords"])
            docs.append(search.build_doc(record))
            views[record["id"]] = {
                "id": record["id"],
                "title": record["title"],
                "summary": record["summary"],
                "keywords": record["keywords"],
                "kind": record["kind"],
                "domain": {"code": record["d_code"], "name": record["d_name"]} if record["domain_id"] else None,
                "applies_when": record["applies_when"],
                "status": record["status"],
                "current_revision": record["current_revision"],
                "updated_at": record["updated_at"],
            }
        value = (views, docs)
        self.cache.put_corpus(value, generation)
        return value

    def find(self, payload: Any) -> dict[str, Any]:
        payload = payload or {}
        if not isinstance(payload, dict):
            raise InvalidInput("請求內容必須是 JSON 物件")
        c = validate.Collector()
        validate.reject_unknown(
            c, payload, ("query", "kind", "domain", "domain_unassigned", "limit", "offset", "include_disabled")
        )
        c.raise_if_any("查找條件無效")
        query = validate.query_text(payload.get("query"))
        kind = payload.get("kind")
        if kind is not None and kind not in KINDS:
            raise InvalidInput(f"kind「{kind}」無效，可用值：{', '.join(KINDS)}", details=[{"field": "kind", "message": "值無效"}])
        limit = validate.positive_int(payload.get("limit", 10), field="limit", minimum=1, maximum=50)
        offset = validate.positive_int(payload.get("offset", 0), field="offset", minimum=0)
        include_disabled = validate.boolean(payload.get("include_disabled"), field="include_disabled", default=False)
        unassigned = validate.boolean(payload.get("domain_unassigned"), field="domain_unassigned", default=False)
        domain_id = None
        domain_value = payload.get("domain")
        if domain_value is not None:
            if unassigned:
                raise InvalidInput(
                    "domain 與 domain_unassigned 不能同時使用",
                    details=[{"field": "domain_unassigned", "message": "不能與 domain 同時使用"}],
                )
            if not isinstance(domain_value, str) or not domain_value.strip():
                raise InvalidInput("domain 必須是領域代碼或名稱", details=[{"field": "domain", "message": "格式無效"}])
            with closing(self.connect()) as conn:
                domain_id = self._resolve_domain(conn, domain_value.strip(), for_write=False)
        phrase = search.analyze(query).phrase if query else ""
        generation = self.cache.generation()
        views, docs = self._corpus()

        def ranked_for(kind_filter: str | None) -> list:
            key = ("find", phrase, kind_filter, domain_id, unassigned, include_disabled)
            ranked = self.cache.get_search(key)
            if ranked is None:
                filtered = [
                    doc
                    for doc in docs
                    if (include_disabled or doc.status == "active")
                    and (kind_filter is None or doc.kind == kind_filter)
                    and (domain_id is None or doc.domain_id == domain_id)
                    and (not unassigned or doc.domain_id is None)
                ]
                ranked = search.rank(filtered, query)
                self.cache.put_search(key, ranked, generation)
            return ranked

        ranked = ranked_for(kind)
        # 各類型數量：同樣的關鍵字、領域與停用條件，但不套用類型，讓畫面顯示「改選別的類型會有幾筆」（E61）。
        every_kind = ranked if kind is None else ranked_for(None)
        kind_counts = {name: 0 for name in KINDS}
        for memory_id, _ in every_kind:
            view = views.get(memory_id)
            if view is not None:
                kind_counts[view["kind"]] += 1
        total = len(ranked)
        page = ranked[offset : offset + limit]
        items = [dict(views[memory_id], score=score) for memory_id, score in page if memory_id in views]
        return {
            "query": query,
            "kind": kind,
            "domain": domain_id,
            "domain_unassigned": unassigned,
            "include_disabled": include_disabled,
            "total": total,
            "offset": offset,
            "limit": limit,
            "next_offset": offset + limit if offset + limit < total else None,
            "no_match": total == 0,
            "kind_counts": kind_counts,
            "items": items,
        }

    def overview(self, payload: Any = None) -> dict[str, Any]:
        payload = payload or {}
        if not isinstance(payload, dict):
            raise InvalidInput("請求內容必須是 JSON 物件")
        c = validate.Collector()
        validate.reject_unknown(c, payload, ("include_disabled",))
        c.raise_if_any("概覽條件無效")
        include_disabled = validate.boolean(payload.get("include_disabled"), field="include_disabled", default=False)
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT kind, domain_id, status, COUNT(*) AS n FROM memories GROUP BY kind, domain_id, status"
            ).fetchall()
            domains = conn.execute("SELECT id, code, name, status FROM domains ORDER BY rowid").fetchall()
        by_kind = {kind: 0 for kind in KINDS}
        by_domain: dict[str | None, int] = {row["id"]: 0 for row in domains}
        by_domain[None] = 0
        by_status = {"active": 0, "disabled": 0}
        for row in rows:
            by_status[row["status"]] += row["n"]
            if row["status"] != "active" and not include_disabled:
                continue
            by_kind[row["kind"]] += row["n"]
            by_domain[row["domain_id"]] = by_domain.get(row["domain_id"], 0) + row["n"]
        domain_list = [
            {"code": row["code"], "name": row["name"], "status": row["status"], "count": by_domain.get(row["id"], 0)}
            for row in domains
        ]
        domain_list.append({"code": None, "name": "未指定", "status": None, "count": by_domain[None]})
        result: dict[str, Any] = {
            "scope": "maintenance" if include_disabled else "active",
            "total": sum(by_kind.values()),
            "by_kind": by_kind,
            "by_domain": domain_list,
        }
        if include_disabled:
            result["by_status"] = by_status
        return result

    # ------------------------------------------------------------------ 維運

    def prune_ops(self, days: int = RETENTION_DAYS) -> dict[str, int]:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        with self._write_lock, closing(self.connect()) as conn:
            with db.write_txn(conn):
                writes = conn.execute("DELETE FROM ops_write_requests WHERE created_at < ?", (cutoff,)).rowcount
                reads = conn.execute("DELETE FROM ops_read_events WHERE counted_at < ?", (cutoff,)).rowcount
        return {"write_requests": writes, "read_events": reads}
