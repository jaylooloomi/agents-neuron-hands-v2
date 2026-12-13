"""0.3.3（E64）：已沉澱的對話：處理紀錄、清單、詳情、批次的略過規則與 API。

對話紀錄是虛構的示意內容，寫在 conftest 隔離的 CLAUDE_CONFIG_DIR。
"""

from __future__ import annotations

import json
from contextlib import closing

import pytest

from hands.core import transcripts
from hands.errors import InvalidInput, RequestConflict
from helpers import HOST_ENTRIES, append_entries, assistant_entry, memory, rid, source, user_entry, write_transcript

SID_NEW = "aaaaaaaa-0000-0000-0000-000000000001"  # 批次處理，之後有 2 則新訊息
SID_QUIET = "aaaaaaaa-0000-0000-0000-000000000002"  # 單次沉澱，之後只有宿主紀錄
SID_GONE = "aaaaaaaa-0000-0000-0000-000000000003"  # 批次處理，紀錄檔已不在
SID_SRC = "aaaaaaaa-0000-0000-0000-000000000004"  # 只在成果來源裡，之後有 1 則新訊息
BAD_ID = "legacy session 01"  # 不是一般格式的 session ID
PROJECT = "work-project"
DONE = {"created": ["M1", "M2"], "updated": [], "skipped": 0, "conflicts": 0, "coverage": "讀完 #1–#2"}


def _seed(core, tmp_path) -> str:
    """六段示意對話，涵蓋 4 種狀態與 3 種方式；回傳批次工作 ID。"""
    project = tmp_path / PROJECT
    # 只在成果來源裡：0.3.3 以前的單次沉澱，與不是 Claude Code 的對話
    src_path = write_transcript(project, SID_SRC, [user_entry("整理發版流程", cwd=str(project))])
    core.create(
        memory(
            title="發版流程",
            content_md="## 具體做法\n發版前先跑測試。",
            sources=[source(SID_SRC, session_title="來源的標題"), source("codex-1", agent_tool="codex")],
        )
    )
    append_entries(src_path, [user_entry("之後又補充的要求", "2099-01-01T00:00:00Z")])

    # 批次沉澱：之後有新訊息、紀錄檔已不在、ID 不是一般格式
    new_path = write_transcript(project, SID_NEW, [user_entry("請整理部署流程", cwd=str(project)), assistant_entry("好的")])
    job = core.batches.create(
        {
            "request_id": rid(),
            "title": "示意批次",
            "items": [
                {"agent_tool": "claude-code", "session_id": SID_GONE, "session_title": "已刪除的對話", "fingerprint": "100-1"},
                {"agent_tool": "claude-code", "session_id": BAD_ID, "fingerprint": "50-1"},
                {
                    "agent_tool": "claude-code",
                    "session_id": SID_NEW,
                    "session_title": "批次的標題",
                    "fingerprint": transcripts.fingerprint_of(new_path),
                },
            ],
        }
    )
    for sid in (SID_GONE, BAD_ID, SID_NEW):
        core.batches.update_item(job["id"], {"agent_tool": "claude-code", "session_id": sid, "status": "done", "result": DONE})
    core.create(memory(title="部署流程 A", content_md="## 具體做法\n部署前備份。", sources=[source(SID_NEW, session_title="來源的標題")]))
    append_entries(
        new_path,
        HOST_ENTRIES + [user_entry("第二個要求", "2026-12-10T02:00:00Z"), user_entry("第三個要求", "2026-12-10T02:10:00Z")],
    )

    # 單次沉澱：之後只有宿主紀錄
    quiet_path = write_transcript(project, SID_QUIET, [user_entry("請記下這個習慣", cwd=str(project))])
    core.sessions.record(
        "claude-code",
        SID_QUIET,
        {
            "request_id": rid(),
            "session_title": "單次沉澱的標題",
            "fingerprint": transcripts.fingerprint_of(quiet_path),
            "result": {"created": [], "updated": ["M9"], "coverage": "讀完 #1"},
        },
    )
    core.create(memory(title="部署流程 B", content_md="## 具體做法\n部署後檢查。", sources=[source(SID_NEW), source(SID_QUIET)]))
    append_entries(quiet_path, HOST_ENTRIES)
    return job["id"]


# ---------------------------------------------------------------------- 單次沉澱的處理紀錄


def test_record_distill_progress(core, tmp_path):
    path = write_transcript(tmp_path / PROJECT, SID_QUIET, [user_entry("請幫我整理部署流程")])
    fingerprint = transcripts.fingerprint_of(path)
    payload = {
        "request_id": rid(),
        "session_title": "部署流程",
        "fingerprint": fingerprint,
        "result": {"created": ["M1"], "updated": [], "skipped": 1, "conflicts": 0, "coverage": "讀完 #1"},
    }
    first = core.sessions.record("claude-code", SID_QUIET, payload)
    session = first["session"]
    assert first["replayed"] is False
    assert session["distilled"] is True and session["via"] == "distill" and session["job"] is None
    assert session["title"] == "部署流程" and session["fingerprint"] == fingerprint
    assert session["result"] == {"created": 1, "updated": 0, "skipped": 1, "conflicts": 0, "coverage": "讀完 #1", "note": None}
    assert session["status"] == "no_new" and session["new_messages"] == 0
    assert session["since"] == transcripts.marker(fingerprint).since

    again = core.sessions.record("claude-code", SID_QUIET, dict(payload))
    assert again["replayed"] is True
    with closing(core.connect()) as conn:
        rows = conn.execute("SELECT last_job_id, result_json FROM ops_session_progress").fetchall()
    assert len(rows) == 1 and rows[0]["last_job_id"] is None
    stored = json.loads(rows[0]["result_json"])
    assert stored["via"] == "distill" and stored["title"] == "部署流程" and stored["created"] == ["M1"]
    with pytest.raises(RequestConflict):
        core.sessions.record("claude-code", SID_QUIET, dict(payload, session_title="另一個標題"))
    assert core.data_version() == 0  # 處理紀錄屬運作資料，不增加資料版本、不觸發同步


def test_record_replaces_the_previous_progress(core, tmp_path):
    core.sessions.record("claude-code", SID_QUIET, {"request_id": rid(), "result": {"note": "沒有值得保存的內容"}})
    core.sessions.record("claude-code", SID_QUIET, {"request_id": rid(), "fingerprint": "10-1", "result": {"created": ["M3"]}})
    session = core.sessions.get("claude-code", SID_QUIET)["session"]
    assert session["fingerprint"] == "10-1" and session["result"]["created"] == 1 and session["result"]["note"] is None
    assert session["title"] is None and session["status"] == "file_missing"


@pytest.mark.parametrize(
    "change",
    [
        {"extra": 1},
        {"request_id": "short"},
        {"session_title": "x" * 501},
        {"session_title": "有控制字元\x07"},
        {"fingerprint": "x" * 201},
        {"fingerprint": 123},
        {"result": []},
        {"result": {"created": "M1"}},
        {"result": {"created": ["不是 ID!"]}},
        {"result": {"skipped": -1}},
        {"result": {"conflicts": True}},
        {"result": {"coverage": 5}},
        {"result": {"note": "x" * 2001}},
        {"result": {"detail": "x" * 20001}},
    ],
)
def test_record_rejects_bad_input(core, change):
    payload = {"request_id": rid(), "session_title": "標題", "fingerprint": "1-1", "result": {"created": []}}
    payload.update(change)
    with pytest.raises(InvalidInput):
        core.sessions.record("claude-code", SID_QUIET, payload)


@pytest.mark.parametrize(
    ("agent_tool", "session_id"),
    [("Claude Code", SID_QUIET), ("claude-code\n", SID_QUIET), ("claude-code", ""), ("claude-code", "x" * 501), ("claude-code", "a\x07b")],
)
def test_record_rejects_bad_session(core, agent_tool, session_id):
    with pytest.raises(InvalidInput):
        core.sessions.record(agent_tool, session_id, {"request_id": rid()})


# ---------------------------------------------------------------------- 清單與詳情


def test_list_merges_progress_and_sources(core, tmp_path):
    job_id = _seed(core, tmp_path)
    listed = core.sessions.list()
    assert listed["counts"] == {"all": 6, "new_messages": 2, "no_new": 1, "file_missing": 1, "unknown": 2}
    assert listed["total"] == 6 and listed["next_offset"] is None
    by_id = {i["session_id"]: i for i in listed["items"]}
    assert set(by_id) == {SID_NEW, SID_QUIET, SID_GONE, SID_SRC, BAD_ID, "codex-1"}

    new = by_id[SID_NEW]
    assert (new["title"], new["project"], new["via"], new["memories"]) == ("批次的標題", PROJECT, "batch", 2)
    assert new["job"] == {"id": job_id, "title": "示意批次"}
    assert new["result"] == {"created": 2, "updated": 0, "skipped": 0, "conflicts": 0, "coverage": "讀完 #1–#2", "note": None}
    assert (new["status"], new["new_messages"], new["last_message_at"]) == ("new_messages", 2, "2026-12-10T02:10:00.000Z")

    quiet = by_id[SID_QUIET]
    assert (quiet["title"], quiet["via"], quiet["status"], quiet["new_messages"], quiet["memories"]) == (
        "單次沉澱的標題", "distill", "no_new", 0, 1
    )
    assert quiet["result"]["updated"] == 1 and quiet["result"]["skipped"] is None

    gone = by_id[SID_GONE]
    assert (gone["title"], gone["status"], gone["new_messages"], gone["project"], gone["memories"]) == (
        "已刪除的對話", "file_missing", None, None, 0
    )
    assert by_id[BAD_ID]["status"] == "unknown" and by_id[BAD_ID]["title"] is None

    src = by_id[SID_SRC]
    assert (src["title"], src["via"], src["job"], src["result"], src["memories"]) == ("來源的標題", "source", None, None, 1)
    assert (src["status"], src["new_messages"]) == ("new_messages", 1)
    assert src["since"] == src["processed_at"]
    assert by_id["codex-1"]["agent_tool"] == "codex" and by_id["codex-1"]["status"] == "unknown"

    times = [i["processed_at"] for i in listed["items"]]
    assert times == sorted(times, reverse=True) and listed["items"][0]["session_id"] == SID_QUIET
    assert {i["session_id"] for i in listed["items"][-2:]} == {SID_SRC, "codex-1"}
    assert set(listed["items"][0]) == {
        "agent_tool", "session_id", "title", "project", "processed_at", "via", "job", "result", "memories",
        "status", "new_messages", "last_message_at", "since",
    }


def test_list_filters_and_pages(core, tmp_path):
    _seed(core, tmp_path)
    fresh = core.sessions.list(status="new_messages")
    assert fresh["total"] == 2 and {i["session_id"] for i in fresh["items"]} == {SID_NEW, SID_SRC}
    assert fresh["counts"]["all"] == 6
    first = core.sessions.list(limit=4)
    assert len(first["items"]) == 4 and first["next_offset"] == 4
    rest = core.sessions.list(limit=4, offset=4)
    assert len(rest["items"]) == 2 and rest["next_offset"] is None
    assert core.sessions.list(status="all")["total"] == 6
    for bad in ({"status": "done"}, {"limit": 0}, {"limit": 201}, {"offset": -1}):
        with pytest.raises(InvalidInput):
            core.sessions.list(**bad)


def test_get_session_detail(core, tmp_path):
    _seed(core, tmp_path)
    found = core.sessions.get("claude-code", SID_NEW)
    detail = found["session"]
    path = transcripts.locate("claude-code", SID_NEW)
    assert detail["distilled"] is True and detail["status"] == "new_messages" and detail["new_messages"] == 2
    assert detail["project"] == PROJECT and detail["project_dir"] == str(tmp_path / PROJECT)
    assert detail["file"]["size_bytes"] == path.stat().st_size and detail["file"]["modified_at"].endswith("Z")
    assert [m["title"] for m in detail["memory_list"]] == ["部署流程 B", "部署流程 A"]
    assert all(set(m) == {"id", "title", "kind", "status", "revision"} for m in detail["memory_list"])
    assert detail["memories"] == len(detail["memory_list"])
    assert ".jsonl" not in json.dumps(found, ensure_ascii=False)  # 回應不含紀錄檔的路徑

    gone = core.sessions.get("claude-code", SID_GONE)["session"]
    assert gone["status"] == "file_missing" and gone["file"] is None and gone["project_dir"] is None
    assert gone["memory_list"] == []
    src = core.sessions.get("claude-code", SID_SRC)["session"]
    assert src["via"] == "source" and src["fingerprint"] is None and [m["title"] for m in src["memory_list"]] == ["發版流程"]

    missing = core.sessions.get("claude-code", "bbbbbbbb-0000")
    assert missing == {"session": {"agent_tool": "claude-code", "session_id": "bbbbbbbb-0000", "distilled": False}}
    with pytest.raises(InvalidInput):
        core.sessions.get("claude-code", "")


def test_detail_marks_disabled_memories(core, tmp_path):
    _seed(core, tmp_path)
    detail = core.sessions.get("claude-code", SID_NEW)["session"]
    target = next(m for m in detail["memory_list"] if m["title"] == "部署流程 A")
    core.update(
        target["id"],
        {"request_id": rid(), "expected_revision": target["revision"], "changes": {"status": "disabled"}, "change_reason": "示意：停用"},
    )
    after = core.sessions.get("claude-code", SID_NEW)["session"]
    status = {m["title"]: m["status"] for m in after["memory_list"]}
    assert status == {"部署流程 A": "disabled", "部署流程 B": "active"} and after["memories"] == 2


# ---------------------------------------------------------------------- 批次的略過規則


def _job(core, items: list[dict], **extra) -> dict:
    return core.batches.create({"request_id": rid(), "title": "示意批次", "items": items, **extra})


def _item(sid: str, path=None, **extra) -> dict:
    item = {"agent_tool": "claude-code", "session_id": sid, **extra}
    if path is not None:
        item["fingerprint"] = transcripts.fingerprint_of(path)
    return item


def _done(core, job_id: str, sid: str) -> None:
    core.batches.update_item(job_id, {"agent_tool": "claude-code", "session_id": sid, "status": "done", "result": DONE})


def test_batch_skips_sessions_with_only_host_entries(core, tmp_path):
    path = write_transcript(tmp_path / PROJECT, SID_NEW, [user_entry("請整理部署流程")])
    first = _job(core, [_item(SID_NEW, path)])
    _done(core, first["id"], SID_NEW)
    append_entries(path, HOST_ENTRIES + [assistant_entry("宿主之後補寫的助手訊息")])
    item = _job(core, [_item(SID_NEW, path)])["items"][0]
    assert item["status"] == "skipped" and item["result"]["reason"] == "no_new_messages"
    assert item["result"]["last_job_id"] == first["id"] and "previous" not in item


def test_batch_queues_sessions_with_new_messages(core, tmp_path):
    path = write_transcript(tmp_path / PROJECT, SID_NEW, [user_entry("請整理部署流程")])
    first = _job(core, [_item(SID_NEW, path)])
    marker = transcripts.marker(first["items"][0]["fingerprint"])
    _done(core, first["id"], SID_NEW)
    processed_at = core.sessions.get("claude-code", SID_NEW)["session"]["processed_at"]
    append_entries(path, [user_entry("新的要求", "2026-12-10T02:00:00Z"), user_entry("再一個", "2026-12-10T02:05:00Z")])
    job = _job(core, [_item(SID_NEW, path)])
    item = job["items"][0]
    assert item["status"] == "pending"
    assert item["previous"] == {"processed_at": processed_at, "since": marker.since, "via": "batch"}
    assert job["next"]["previous"] == item["previous"]


def test_batch_queues_sessions_whose_file_the_service_cannot_find(core):
    first = _job(core, [_item(SID_GONE, fingerprint="100-1")])
    _done(core, first["id"], SID_GONE)
    item = _job(core, [_item(SID_GONE, fingerprint="200-2")])["items"][0]
    assert item["status"] == "pending" and item["previous"]["via"] == "batch"


def test_batch_fills_in_missing_fingerprints(core, tmp_path):
    path = write_transcript(tmp_path / PROJECT, SID_NEW, [user_entry("請整理部署流程")])
    request = {"request_id": rid(), "title": "只給 session ID", "items": [_item(SID_NEW), _item(SID_GONE)]}
    job = core.batches.create(request)
    filled, missing = job["items"]
    assert filled["fingerprint"] == transcripts.fingerprint_of(path) and filled["status"] == "pending"
    assert missing["fingerprint"] is None and missing["status"] == "pending"
    append_entries(path, HOST_ENTRIES)  # 紀錄檔變了，再補一次會是不同的 fingerprint
    replay = core.batches.create(dict(request))
    assert replay["replayed"] is True and replay["id"] == job["id"]
    _done(core, job["id"], SID_NEW)
    assert core.sessions.get("claude-code", SID_NEW)["session"]["fingerprint"] == filled["fingerprint"]
    item = _job(core, [_item(SID_NEW)])["items"][0]
    assert item["status"] == "skipped" and item["result"]["reason"] == "no_new_messages"


def test_batch_previous_after_a_single_distill(core, tmp_path):
    path = write_transcript(tmp_path / PROJECT, SID_QUIET, [user_entry("請記下這個習慣")])
    core.sessions.record("claude-code", SID_QUIET, {"request_id": rid(), "fingerprint": transcripts.fingerprint_of(path)})
    append_entries(path, [user_entry("補充一個例外", "2026-12-10T03:00:00Z")])
    item = _job(core, [_item(SID_QUIET)])["items"][0]
    assert item["status"] == "pending" and item["previous"]["via"] == "distill"


def test_batch_reads_source_only_sessions_from_the_start(core, tmp_path):
    # 只在成果來源裡的對話沒有沉澱點：成果的新版本會沿用原有的來源，推定的時間可能晚於實際沉澱，
    # 不能當成起點，所以批次項目不附 previous，從頭讀（PR #17 審查）。
    _seed(core, tmp_path)
    detail = core.sessions.get("claude-code", SID_SRC)["session"]
    assert (detail["via"], detail["status"]) == ("source", "new_messages")
    item = _job(core, [_item(SID_SRC)])["items"][0]
    assert item["status"] == "pending" and "previous" not in item


def test_batch_without_skip_still_reports_previous(core, tmp_path):
    path = write_transcript(tmp_path / PROJECT, SID_NEW, [user_entry("請整理部署流程")])
    first = _job(core, [_item(SID_NEW, path)])
    _done(core, first["id"], SID_NEW)
    job = _job(core, [_item(SID_NEW, path)], skip_processed=False)
    assert job["items"][0]["status"] == "pending" and job["items"][0]["previous"]["via"] == "batch"
    core.batches.update_item(job["id"], {"agent_tool": "claude-code", "session_id": SID_NEW, "status": "running"})
    assert "previous" in core.batches.get(job["id"])["items"][0]
    _done(core, job["id"], SID_NEW)
    assert "previous" not in core.batches.get(job["id"])["items"][0]
    assert core.data_version() == 0


# ---------------------------------------------------------------------- API


@pytest.fixture
def client(core):
    from fastapi.testclient import TestClient

    from hands.api.app import create_app

    with TestClient(create_app(core), base_url="http://127.0.0.1") as test_client:
        yield test_client


def test_sessions_api(client, core, tmp_path):
    _seed(core, tmp_path)
    listed = client.get("/v1/sessions").json()
    assert listed["ok"] is True and listed["counts"]["all"] == 6 and len(listed["items"]) == 6
    page = client.get("/v1/sessions", params={"status": "new_messages", "limit": 1}).json()
    assert page["total"] == 2 and len(page["items"]) == 1 and page["next_offset"] == 1
    bad = client.get("/v1/sessions", params={"status": "bad"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "invalid_input"
    assert client.get("/v1/sessions", params={"limit": "x"}).status_code == 400
    detail = client.get(f"/v1/sessions/claude-code/{SID_NEW}").json()
    assert detail["ok"] is True and detail["session"]["memories"] == 2 and detail["session"]["status"] == "new_messages"
    missing = client.get("/v1/sessions/claude-code/bbbbbbbb-0000").json()
    assert missing["ok"] is True and missing["session"]["distilled"] is False


def test_record_progress_api(client):
    payload = {"request_id": rid(), "session_title": "部署流程", "result": {"created": []}}
    first = client.post(f"/v1/sessions/claude-code/{SID_QUIET}/progress", json=payload)
    assert first.status_code == 201
    assert first.json()["session"]["via"] == "distill" and first.json()["replayed"] is False
    again = client.post(f"/v1/sessions/claude-code/{SID_QUIET}/progress", json=payload)
    assert again.status_code == 200 and again.json()["replayed"] is True
    assert client.post(f"/v1/sessions/claude-code/{SID_QUIET}/progress", json={"request_id": "short"}).status_code == 400
    assert client.post("/v1/sessions/Claude/x/progress", json={"request_id": rid()}).status_code == 400
