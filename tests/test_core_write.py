"""新增、更新、版本、來源、重送與精確去重。"""

from __future__ import annotations

import json
import sqlite3

import pytest

from hands.core.service import HandsCore
from hands.errors import DuplicateContent, InvalidInput, NotFound, RequestConflict, VersionConflict
from helpers import memory, rid, source


def rows(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def test_create_saves_content_revision_and_sources_together(core, db_path):
    result = core.create(memory())
    assert result["result"] == "created" and result["saved"] is True
    assert result["revision"] == 1 and result["replayed"] is False
    mid = result["id"]
    mem = rows(db_path, "SELECT * FROM memories WHERE id = ?", (mid,))[0]
    assert mem["current_revision"] == 1 and mem["use_count"] == 0 and mem["status"] == "active"
    assert json.loads(mem["keywords"])[0] == "curl"
    revs = rows(db_path, "SELECT * FROM memory_revisions WHERE memory_id = ?", (mid,))
    assert len(revs) == 1 and revs[0]["change_reason"] == "建立成果"
    snap = json.loads(revs[0]["snapshot_json"])
    assert snap["title"] == mem["title"] and snap["revision"] == 1 and "use_count" not in snap
    links = rows(db_path, "SELECT * FROM memory_sources WHERE memory_id = ? AND revision = 1", (mid,))
    assert len(links) == 1
    src = rows(db_path, "SELECT * FROM sources WHERE id = ?", (links[0]["source_id"],))[0]
    assert src["agent_tool"] == "claude-code" and src["session_id"] == "sess-0001"
    assert core.data_version() == 1


def test_update_keeps_every_revision_and_reason(core, db_path):
    mid = core.create(memory())["id"]
    result = core.update(
        mid,
        {
            "request_id": rid(),
            "expected_revision": 1,
            "changes": {"summary": "改用 --data-binary 讀檔，並補上 Content-Type 標頭。"},
            "change_reason": "後續對話補充：必須加 Content-Type，否則伺服器不解析 JSON。",
        },
    )
    assert result["result"] == "updated" and result["revision"] == 2 and result["changed_fields"] == ["summary"]
    revs = rows(db_path, "SELECT revision, change_reason, snapshot_json FROM memory_revisions WHERE memory_id = ? ORDER BY revision", (mid,))
    assert [r["revision"] for r in revs] == [1, 2]
    assert "Content-Type" in revs[1]["change_reason"]
    assert json.loads(revs[0]["snapshot_json"])["summary"].startswith("在 Windows")
    assert json.loads(revs[1]["snapshot_json"])["summary"].startswith("改用")
    mem = rows(db_path, "SELECT current_revision, created_at, updated_at FROM memories WHERE id = ?", (mid,))[0]
    assert mem["current_revision"] == 2 and mem["updated_at"] >= mem["created_at"]


def test_version_conflict_does_not_overwrite(core, db_path):
    mid = core.create(memory())["id"]
    core.update(mid, {"request_id": rid(), "expected_revision": 1, "changes": {"title": "第二版標題"}, "change_reason": "修正標題"})
    with pytest.raises(VersionConflict) as exc:
        core.update(mid, {"request_id": rid(), "expected_revision": 1, "changes": {"title": "過時的修改"}, "change_reason": "根據舊版修改"})
    assert exc.value.details["current_revision"] == 2
    assert rows(db_path, "SELECT title FROM memories WHERE id = ?", (mid,))[0]["title"] == "第二版標題"
    assert len(rows(db_path, "SELECT 1 FROM memory_revisions WHERE memory_id = ?", (mid,))) == 2


def test_update_without_real_change_reports_no_change(core):
    created = core.create(memory())
    mid = created["id"]
    result = core.update(
        mid,
        {"request_id": rid(), "expected_revision": 1, "changes": {"title": memory()["title"]}, "change_reason": "重複送出相同標題"},
    )
    assert result["result"] == "no_change" and result["revision"] == 1 and result["saved"] is False
    assert core.data_version() == 1


def test_status_change_is_a_new_revision(core, db_path):
    mid = core.create(memory())["id"]
    result = core.update(mid, {"request_id": rid(), "expected_revision": 1, "changes": {"status": "disabled"}, "change_reason": "使用者要求停用：已改用新流程"})
    assert result["changed_fields"] == ["status"] and result["revision"] == 2
    snap = json.loads(rows(db_path, "SELECT snapshot_json FROM memory_revisions WHERE memory_id = ? AND revision = 2", (mid,))[0][0])
    assert snap["status"] == "disabled"


def test_update_unknown_memory_is_not_found(core):
    with pytest.raises(NotFound):
        core.update("MDOESNOTEXIST", {"request_id": rid(), "expected_revision": 1, "changes": {"title": "x"}, "change_reason": "r"})


@pytest.mark.parametrize(
    "mutate, field",
    [
        (lambda p: p.pop("title"), "title"),
        (lambda p: p.update(kind="note"), "kind"),
        (lambda p: p.update(keywords="SQLite"), "keywords"),
        (lambda p: p.update(keywords=["  "]), "keywords"),
        (lambda p: p.update(basis="guess"), "basis"),
        (lambda p: p.update(applies_when="   "), "applies_when"),
        (lambda p: p.update(content="typo field"), "content"),
        (lambda p: p.update(verification_status="maybe"), "verification_status"),
        (lambda p: p.pop("sources"), "sources"),
        (lambda p: p.update(sources=[{"agent_tool": "Claude Code!", "session_id": "x"}]), "sources[0].agent_tool"),
        (lambda p: p.update(sources=[{"agent_tool": "claude-code"}]), "sources[0].session_id"),
    ],
)
def test_invalid_input_is_rejected_with_field_details(core, mutate, field):
    payload = memory()
    mutate(payload)
    with pytest.raises(InvalidInput) as exc:
        core.create(payload)
    assert any(item["field"] == field for item in exc.value.details), exc.value.details
    assert core.data_version() == 0


def test_bad_request_id_and_unknown_domain(core):
    with pytest.raises(InvalidInput):
        core.create(memory(request_id="short"))
    with pytest.raises(InvalidInput) as exc:
        core.create(memory(domain="宇宙"))
    assert "可用領域" in exc.value.message
    assert core.create(memory(domain="工程"))["result"] == "created"  # 中文名稱也可以


def test_disabled_domain_cannot_receive_new_content(core, db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE domains SET status = 'disabled' WHERE code = 'market'")
    conn.commit()
    conn.close()
    with pytest.raises(InvalidInput):
        core.create(memory(domain="market"))


def test_exact_duplicate_is_skipped_but_different_scenario_coexists(core):
    first = core.create(memory())
    dup = core.create(memory(title="換個標題但內容一樣", keywords=["不同關鍵字"]))
    assert dup["result"] == "duplicate" and dup["id"] == first["id"] and dup["saved"] is False
    other = core.create(memory(applies_when="macOS 終端機也遇到相同問題時。"))
    assert other["result"] == "created" and other["id"] != first["id"]
    assert core.data_version() == 2


def test_resend_same_request_replays_without_new_writes_even_after_restart(core, db_path):
    payload = memory()
    first = core.create(payload)
    again = core.create(dict(payload))
    assert again["replayed"] is True and again["id"] == first["id"] and again["result"] == "created"
    restarted = HandsCore(db_path)
    after_restart = restarted.create(dict(payload))
    assert after_restart["replayed"] is True and after_restart["id"] == first["id"]
    assert len(rows(db_path, "SELECT 1 FROM memories")) == 1
    assert restarted.data_version() == 1


def test_request_id_reused_for_different_content_is_rejected(core):
    payload = memory()
    core.create(payload)
    with pytest.raises(RequestConflict):
        core.create(memory(request_id=payload["request_id"], title="另一件事"))


def test_update_resend_is_idempotent(core, db_path):
    mid = core.create(memory())["id"]
    update = {"request_id": rid(), "expected_revision": 1, "changes": {"title": "新標題"}, "change_reason": "修正"}
    first = core.update(mid, update)
    second = core.update(mid, dict(update))
    assert first["revision"] == 2 and second["replayed"] is True and second["revision"] == 2
    assert len(rows(db_path, "SELECT 1 FROM memory_revisions WHERE memory_id = ?", (mid,))) == 2


def test_each_revision_keeps_its_full_source_set(core, db_path):
    mid = core.create(memory(sources=[source("sess-A", locator="turns 3-9")]))["id"]
    core.update(
        mid,
        {
            "request_id": rid(),
            "expected_revision": 1,
            "changes": {"content_md": memory()["content_md"] + "\n\n## 補充\n另一段對話也驗證過。"},
            "change_reason": "另一段對話驗證同一做法",
            "sources": [source("sess-B", session_title="第二段對話")],
        },
    )
    rev1 = rows(db_path, "SELECT s.session_id, ms.locator FROM memory_sources ms JOIN sources s ON s.id = ms.source_id WHERE memory_id = ? AND revision = 1", (mid,))
    rev2 = rows(db_path, "SELECT s.session_id FROM memory_sources ms JOIN sources s ON s.id = ms.source_id WHERE memory_id = ? AND revision = 2 ORDER BY ms.rowid", (mid,))
    assert [(r["session_id"], r["locator"]) for r in rev1] == [("sess-A", "turns 3-9")]
    assert [r["session_id"] for r in rev2] == ["sess-A", "sess-B"]


def test_adding_only_a_source_creates_a_revision(core, db_path):
    mid = core.create(memory())["id"]
    result = core.update(mid, {"request_id": rid(), "expected_revision": 1, "change_reason": "新對話再次支持此做法", "sources": [source("sess-NEW")]})
    assert result["result"] == "updated" and result["sources_added"] == 1 and result["changed_fields"] == []


def test_derived_from_relation(core, db_path):
    exp = core.create(memory(kind="experience", title="一次亂碼事故", content_md="## 背景\n中文參數變成亂碼。\n\n## 教訓\n改用檔案送出。"))["id"]
    std = core.create(
        memory(kind="standard", title="含中文的請求一律用檔案送出", content_md="## 規範\n含非 ASCII 的請求必須寫入 UTF-8 檔案再送出。", relations=[{"type": "derived_from", "to": exp}])
    )
    assert std["relations_added"] == [{"type": "derived_from", "to": exp}]
    rel = rows(db_path, "SELECT from_memory_id, relation_type, to_memory_id FROM memory_relations")
    assert [tuple(r) for r in rel] == [(std["id"], "derived_from", exp)]
    with pytest.raises(InvalidInput):
        core.create(memory(title="x", content_md="y", relations=[{"type": "derived_from", "to": "MNOPE00000000"}]))


def test_failed_transaction_leaves_no_partial_rows(core, db_path, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("模擬保存途中失敗")

    monkeypatch.setattr(core, "_link_sources", boom)
    payload = memory()
    with pytest.raises(RuntimeError):
        core.create(payload)
    for table in ("memories", "memory_revisions", "memory_sources", "sources", "ops_write_requests", "ops_fingerprints"):
        assert rows(db_path, f"SELECT COUNT(*) FROM {table}")[0][0] == 0, table
    assert core.data_version() == 0
    monkeypatch.undo()
    assert core.create(payload)["result"] == "created"  # 同一 request_id 失敗後可重送


def test_update_that_would_duplicate_another_memory_is_rejected(core):
    a = core.create(memory())["id"]
    b = core.create(memory(content_md="## 具體做法\n另一個做法。"))["id"]
    with pytest.raises(DuplicateContent) as exc:
        core.update(b, {"request_id": rid(), "expected_revision": 1, "changes": {"content_md": memory()["content_md"]}, "change_reason": "誤改成相同內容"})
    assert exc.value.details["duplicate_of"] == a
