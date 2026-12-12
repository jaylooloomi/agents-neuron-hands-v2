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


# ---------------------------------------------------------------------- 欄位規則


def get_one(core, mid):
    return core.get({"ids": [mid], "purpose": "maintenance"})["items"][0]


def fields_of(exc):
    return {item["field"] for item in exc.value.details}


@pytest.mark.parametrize("kind", ["procedure", "experience"])
def test_procedure_and_experience_need_a_prompt_on_create(core, kind):
    for value in (None, "   "):
        with pytest.raises(InvalidInput) as exc:
            core.create(memory(kind=kind, suggested_prompt=value))
        assert "suggested_prompt" in fields_of(exc)
    payload = memory(kind=kind)
    payload.pop("suggested_prompt")
    with pytest.raises(InvalidInput) as exc:
        core.create(payload)
    assert "suggested_prompt" in fields_of(exc)
    assert core.data_version() == 0


@pytest.mark.parametrize("kind", ["preference", "standard"])
def test_preference_and_standard_may_skip_the_prompt(core, kind):
    payload = memory(kind=kind)
    payload.pop("suggested_prompt")
    assert get_one(core, core.create(payload)["id"])["suggested_prompt"] is None
    other = core.create(memory(kind=kind, suggested_prompt=None, applies_when="另一個情境。"))["id"]
    assert get_one(core, other)["suggested_prompt"] is None
    with_prompt = core.create(memory(kind=kind, suggested_prompt=PROMPT, applies_when="第三個情境。"))["id"]
    assert get_one(core, with_prompt)["suggested_prompt"] == PROMPT
    with pytest.raises(InvalidInput) as exc:
        core.create(memory(kind=kind, suggested_prompt="  ", applies_when="第四個情境。"))
    assert "suggested_prompt" in fields_of(exc)


def test_prompt_is_trimmed_keeps_lines_and_is_limited(core):
    mid = core.create(memory(suggested_prompt="  第一行\r\n第二行  "))["id"]
    assert get_one(core, mid)["suggested_prompt"] == "第一行\n第二行"
    core.create(memory(suggested_prompt="字" * 2000, applies_when="上限內的情境。"))
    for bad in ("字" * 2001, "含退格\b字元", 123):
        with pytest.raises(InvalidInput) as exc:
            core.create(memory(suggested_prompt=bad, applies_when="其他情境。"))
        assert "suggested_prompt" in fields_of(exc)


def test_update_changes_the_prompt_but_cannot_clear_it(core):
    mid = core.create(memory())["id"]
    result = core.update(
        mid, {"request_id": rid(), "expected_revision": 1, "changes": {"suggested_prompt": PROMPT}, "change_reason": "改 prompt"}
    )
    assert result["result"] == "updated" and result["revision"] == 2 and result["changed_fields"] == ["suggested_prompt"]
    assert get_one(core, mid)["suggested_prompt"] == PROMPT
    for value in (None, "  "):
        with pytest.raises(InvalidInput) as exc:
            core.update(
                mid, {"request_id": rid(), "expected_revision": 2, "changes": {"suggested_prompt": value}, "change_reason": "清空"}
            )
        assert "suggested_prompt" in fields_of(exc)
    core.update(mid, {"request_id": rid(), "expected_revision": 2, "changes": {"summary": "新的摘要。"}, "change_reason": "改摘要"})
    assert get_one(core, mid)["suggested_prompt"] == PROMPT


def test_merge_into_a_procedure_needs_a_prompt(core):
    a = core.create(memory())["id"]
    b = core.create(memory(applies_when="Linux 主機也適用。"))["id"]
    merged = {k: v for k, v in memory(applies_when="Windows 與 Linux 主機。").items() if k not in ("request_id", "sources")}
    merged.pop("suggested_prompt")
    payload = {
        "request_id": rid(),
        "memory": merged,
        "replaces": [{"id": a, "expected_revision": 1}, {"id": b, "expected_revision": 1}],
        "change_reason": "同一做法",
    }
    with pytest.raises(InvalidInput) as exc:
        core.merge(payload)
    assert "suggested_prompt" in fields_of(exc)
    new_id = core.merge(dict(payload, request_id=rid(), memory=dict(merged, suggested_prompt=PROMPT)))["id"]
    assert get_one(core, new_id)["suggested_prompt"] == PROMPT


# ---------------------------------------------------------------------- 版本與還原


def test_prompt_changes_are_versioned_and_restorable(core):
    mid = core.create(memory(suggested_prompt="第一版 prompt"))["id"]
    core.update(
        mid, {"request_id": rid(), "expected_revision": 1, "changes": {"suggested_prompt": "第二版 prompt"}, "change_reason": "改 prompt"}
    )
    assert core.revisions(mid)["items"][1]["changed_fields"] == ["suggested_prompt"]
    assert core.revision(mid, 1)["content"]["suggested_prompt"] == "第一版 prompt"
    restored = core.restore(mid, {"request_id": rid(), "expected_revision": 2, "revision": 1, "change_reason": "回到第一版"})
    assert restored["changed_fields"] == ["suggested_prompt"]
    assert get_one(core, mid)["suggested_prompt"] == "第一版 prompt"


def test_restoring_a_version_from_before_the_field_clears_the_prompt(db_path):
    mid = HandsCore(db_path).create(memory())["id"]
    # 模擬升級前就存在的流程：資料列沒有 prompt，舊版快照也沒有這個欄位。
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE memories SET suggested_prompt = NULL WHERE id = ?", (mid,))
    conn.execute(
        "UPDATE memory_revisions SET snapshot_json = json_remove(snapshot_json, '$.suggested_prompt') WHERE memory_id = ?",
        (mid,),
    )
    conn.commit()
    conn.close()
    core = HandsCore(db_path)
    core.update(
        mid, {"request_id": rid(), "expected_revision": 1, "changes": {"suggested_prompt": PROMPT}, "change_reason": "補建議 prompt：依全文整理"}
    )
    assert core.revisions(mid)["items"][1]["changed_fields"] == ["suggested_prompt"]
    assert core.revision(mid, 1)["content"]["suggested_prompt"] is None
    restored = core.restore(mid, {"request_id": rid(), "expected_revision": 2, "revision": 1, "change_reason": "回到舊版"})
    assert restored["changed_fields"] == ["suggested_prompt"]
    assert get_one(core, mid)["suggested_prompt"] is None


# ---------------------------------------------------------------------- 讀取


def test_get_returns_the_prompt_but_find_summaries_do_not(core):
    mid = core.create(memory())["id"]
    assert get_one(core, mid)["suggested_prompt"] == memory()["suggested_prompt"]
    found = core.find({"query": "Windows curl"})
    assert found["items"][0]["id"] == mid and "suggested_prompt" not in found["items"][0]


def test_search_matches_words_in_the_prompt(core):
    hit = core.create(memory(suggested_prompt="幫我用 shellcheck 檢查〔腳本檔〕，把警告逐條列出，不要自動修改。"))["id"]
    core.create(memory(applies_when="沒有提到檢查工具的情境。"))
    assert [item["id"] for item in core.find({"query": "shellcheck"})["items"]] == [hit]


# ---------------------------------------------------------------------- API


@pytest.fixture
def client(core):
    with TestClient(create_app(core), base_url="http://127.0.0.1") as test_client:
        yield test_client


def send(client, method, url, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return client.request(method, url, content=body, headers={"Content-Type": "application/json"})


def test_prompt_round_trip_over_http(client):
    created = send(client, "POST", "/v1/memories", memory())
    assert created.status_code == 201
    mid = created.json()["id"]
    patched = send(
        client,
        "PATCH",
        f"/v1/memories/{mid}",
        {"request_id": rid(), "expected_revision": 1, "changes": {"suggested_prompt": PROMPT}, "change_reason": "改 prompt"},
    )
    assert patched.status_code == 200 and patched.json()["changed_fields"] == ["suggested_prompt"]
    item = send(client, "POST", "/v1/get", {"ids": [mid], "purpose": "maintenance"}).json()["items"][0]
    assert item["suggested_prompt"] == PROMPT
    assert client.get(f"/v1/memories/{mid}/revisions/1").json()["content"]["suggested_prompt"] == memory()["suggested_prompt"]
    payload = memory(applies_when="其他情境。")
    payload.pop("suggested_prompt")
    missing = send(client, "POST", "/v1/memories", payload)
    assert missing.status_code == 400
    assert "suggested_prompt" in {d["field"] for d in missing.json()["error"]["details"]}
