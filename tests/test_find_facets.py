"""find 的各類型數量（kind_counts）與未指定領域（domain_unassigned）：給三欄網頁畫面用（E61）。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from hands.api.app import create_app
from hands.errors import InvalidInput
from helpers import memory, rid


def seed(core):
    def add(key, **fields):
        ids[key] = core.create(memory(**fields))["id"]

    ids = {}
    add("deploy", title="部署前檢查清單", summary="上線前依序確認測試與回滾方式。", keywords=["部署", "上線"],
        kind="procedure", domain="engineering", content_md="## 步驟\n1. 跑測試。\n2. 部署到正式環境。")
    add("venv", title="建立 Python 開發環境", summary="用 uv 建立虛擬環境。", keywords=["Python", "uv"],
        kind="procedure", domain="engineering", content_md="## 具體做法\n執行 uv venv。")
    add("rollback", title="部署後回滾的教訓", summary="部署失敗時要有現成的回滾指令。", keywords=["部署", "回滾"],
        kind="experience", domain="engineering", content_md="## 背景\n部署失敗後找不到回滾指令。")
    add("notes", title="會議記錄要先寫結論", summary="記錄太長沒人讀，結論放最前面。", keywords=["會議", "結論"],
        kind="experience", domain=None, content_md="## 背景\n會議記錄太長。")
    add("lang", title="回覆一律使用繁體中文", summary="使用者指定回覆與文件用繁體中文。", keywords=["繁體中文"],
        kind="preference", domain=None, basis="user_directive", content_md="## 偏好\n使用者明確指定。")
    add("notice", title="部署公告的格式", summary="公告要寫影響範圍與時間。", keywords=["部署", "公告"],
        kind="standard", domain="product", content_md="## 規範\n公告寫影響範圍。")
    return ids


def counts(experience=0, preference=0, standard=0, procedure=0):
    return {"experience": experience, "preference": preference, "standard": standard, "procedure": procedure}


def test_kind_counts_cover_every_kind_without_filters(core):
    seed(core)
    result = core.find({"limit": 50})
    assert result["kind_counts"] == counts(experience=2, preference=1, standard=1, procedure=2)
    assert sum(result["kind_counts"].values()) == result["total"] == 6


def test_kind_counts_follow_the_query_but_ignore_the_kind_filter(core):
    seed(core)
    by_query = core.find({"query": "部署"})
    assert by_query["total"] == 3
    assert by_query["kind_counts"] == counts(experience=1, standard=1, procedure=1)
    only_procedures = core.find({"query": "部署", "kind": "procedure"})
    assert only_procedures["total"] == 1
    assert only_procedures["kind_counts"] == by_query["kind_counts"]


def test_kind_counts_follow_domain_and_disabled(core):
    ids = seed(core)
    assert core.find({"domain": "engineering"})["kind_counts"] == counts(experience=1, procedure=2)
    core.update(ids["notice"], {"request_id": rid(), "expected_revision": 1, "changes": {"status": "disabled"}, "change_reason": "過時"})
    assert core.find({"query": "部署"})["kind_counts"]["standard"] == 0
    assert core.find({"query": "部署", "include_disabled": True})["kind_counts"]["standard"] == 1


def test_kind_counts_are_independent_of_paging(core):
    seed(core)
    first = core.find({"limit": 2})
    second = core.find({"limit": 2, "offset": 2})
    assert first["kind_counts"] == second["kind_counts"] == counts(experience=2, preference=1, standard=1, procedure=2)


def test_domain_unassigned_returns_only_memories_without_domain(core):
    ids = seed(core)
    result = core.find({"domain_unassigned": True, "limit": 50})
    assert {item["id"] for item in result["items"]} == {ids["notes"], ids["lang"]}
    assert result["domain_unassigned"] is True and result["domain"] is None
    assert result["kind_counts"] == counts(experience=1, preference=1)
    assert core.find({})["domain_unassigned"] is False


def test_domain_unassigned_cannot_be_combined_with_domain(core):
    seed(core)
    with pytest.raises(InvalidInput):
        core.find({"domain": "engineering", "domain_unassigned": True})
    with pytest.raises(InvalidInput):
        core.find({"domain_unassigned": "yes"})


def test_find_get_accepts_domain_unassigned(core):
    ids = seed(core)
    with TestClient(create_app(core), base_url="http://127.0.0.1") as client:
        body = client.get("/v1/find", params={"domain_unassigned": "true", "limit": 50}).json()
        assert body["ok"] is True and body["domain_unassigned"] is True
        assert {item["id"] for item in body["items"]} == {ids["notes"], ids["lang"]}
        assert body["kind_counts"]["preference"] == 1
        plain = client.get("/v1/find").json()
        assert plain["domain_unassigned"] is False and sum(plain["kind_counts"].values()) == 6
