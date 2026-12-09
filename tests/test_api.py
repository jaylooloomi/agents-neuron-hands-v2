"""HTTP API 契約：狀態碼、錯誤格式、UTF-8、Host 檢查、計次與同步狀態。"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from hands import API_VERSION, __version__
from hands.api.app import create_app
from helpers import memory, rid


@pytest.fixture
def client(core):
    shutdown_calls = []
    app = create_app(core, admin_token="secret-token", on_shutdown_request=lambda: shutdown_calls.append(1))
    with TestClient(app, base_url="http://127.0.0.1") as test_client:
        test_client.shutdown_calls = shutdown_calls
        yield test_client


def post_json(client, url, payload):
    """模擬 skill 以 UTF-8 JSON 檔案（--data-binary @file）送出。"""
    return client.post(url, content=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json"})


def test_health_reports_versions_and_db(client):
    body = client.get("/v1/health").json()
    assert body["ok"] is True and body["service"] == "hands"
    assert body["version"] == __version__ and body["api_version"] == API_VERSION
    assert body["db_ok"] is True and body["schema_version"] == 1 and body["sync"] == {"enabled": False}


def test_domains(client):
    items = client.get("/v1/domains").json()["items"]
    assert [d["name"] for d in items][:2] == ["工程", "研究"] and items[0]["code"] == "engineering"


def test_create_status_codes(client):
    payload = memory()
    first = post_json(client, "/v1/memories", payload)
    assert first.status_code == 201 and first.json()["result"] == "created"
    replay = post_json(client, "/v1/memories", payload)
    assert replay.status_code == 200 and replay.json()["replayed"] is True
    dup = post_json(client, "/v1/memories", memory())
    assert dup.status_code == 200 and dup.json()["result"] == "duplicate" and dup.json()["saved"] is False
    assert first.json()["sync"] == {"enabled": False}


def test_invalid_input_error_format(client):
    response = post_json(client, "/v1/memories", memory(kind="note", keywords=[]))
    assert response.status_code == 400
    error = response.json()["error"]
    assert response.json()["ok"] is False and error["code"] == "invalid_input" and error["retryable"] is False
    fields = {d["field"] for d in error["details"]}
    assert {"kind", "keywords"} <= fields


def test_malformed_json_and_wrong_body_type(client):
    bad = client.post("/v1/memories", content=b"{not json", headers={"Content-Type": "application/json"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "invalid_input"
    arr = post_json(client, "/v1/memories", [1, 2])
    assert arr.status_code == 400 and arr.json()["error"]["code"] == "invalid_input"


def test_update_conflict_and_not_found(client):
    mid = post_json(client, "/v1/memories", memory()).json()["id"]
    ok = client.patch(f"/v1/memories/{mid}", json={"request_id": rid(), "expected_revision": 1, "changes": {"title": "新標題"}, "change_reason": "修正"})
    assert ok.status_code == 200 and ok.json()["revision"] == 2
    stale = client.patch(f"/v1/memories/{mid}", json={"request_id": rid(), "expected_revision": 1, "changes": {"title": "舊"}, "change_reason": "過時"})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "version_conflict"
    assert stale.json()["error"]["details"]["current_revision"] == 2
    missing = client.patch("/v1/memories/MNOPE00000000", json={"request_id": rid(), "expected_revision": 1, "changes": {"title": "x"}, "change_reason": "r"})
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"


def test_find_get_with_chinese_and_counts(client):
    mid = post_json(client, "/v1/memories", memory()).json()["id"]
    by_query = client.get("/v1/find", params={"q": "碼頁亂碼"}).json()
    assert by_query["items"][0]["id"] == mid and "content_md" not in by_query["items"][0]
    by_body = post_json(client, "/v1/find", {"query": "Windows 中文 curl"}).json()
    assert by_body["items"][0]["id"] == mid
    request = rid()
    loaded = post_json(client, "/v1/get", {"ids": [mid], "purpose": "task", "request_id": request}).json()
    assert loaded["items"][0]["use_count"] == 1 and loaded["items"][0]["content_md"].startswith("## 目標")
    again = post_json(client, "/v1/get", {"ids": [mid], "purpose": "task", "request_id": request}).json()
    assert again["items"][0]["use_count"] == 1
    maint = post_json(client, "/v1/get", {"ids": [mid], "purpose": "maintenance"}).json()
    assert maint["items"][0]["use_count"] == 1


def test_overview_get_and_post(client):
    post_json(client, "/v1/memories", memory())
    assert client.get("/v1/overview").json()["total"] == 1
    assert post_json(client, "/v1/overview", {"include_disabled": True}).json()["by_status"] == {"active": 1, "disabled": 0}


def test_no_match_is_success(client):
    body = client.get("/v1/find", params={"q": "完全不存在的主題"}).json()
    assert body["ok"] is True and body["no_match"] is True and body["items"] == []


def test_host_header_guard(core):
    app = create_app(core)
    with TestClient(app, base_url="http://evil.example") as evil:
        response = evil.get("/v1/health")
    assert response.status_code == 403 and response.json()["error"]["code"] == "forbidden_host"
    with TestClient(app, base_url="http://localhost:48731") as local:
        assert local.get("/v1/health").status_code == 200


def test_shutdown_requires_token(client):
    denied = client.post("/v1/admin/shutdown")
    assert denied.status_code == 403 and client.shutdown_calls == []
    allowed = client.post("/v1/admin/shutdown", headers={"X-Hands-Token": "secret-token"})
    assert allowed.status_code == 200 and client.shutdown_calls == [1]


def test_busy_database_is_retryable_and_unexpected_errors_are_reported(core, monkeypatch):
    import sqlite3

    def locked(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    app = create_app(core)
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        monkeypatch.setattr(core, "find", locked)
        busy = client.get("/v1/find")
        assert busy.status_code == 503
        assert busy.json()["error"]["code"] == "busy" and busy.json()["error"]["retryable"] is True
        monkeypatch.setattr(core, "overview", broken)
        failed = client.get("/v1/overview")
        assert failed.status_code == 500 and failed.json()["error"]["code"] == "internal_error"
        assert "操作未完成" in failed.json()["error"]["message"]


def test_sync_endpoints_without_worker(client):
    assert client.get("/v1/sync").json() == {"ok": True, "sync": {"enabled": False}}
    assert client.post("/v1/sync").json()["sync"] == {"enabled": False}
