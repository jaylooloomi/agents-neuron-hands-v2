"""查找：繁體中文、英文錯誤訊息、關鍵字不是唯一入口、篩選與分頁。"""

from __future__ import annotations

from helpers import memory, rid


def seed(core):
    ids = {}
    ids["lock"] = core.create(
        memory(
            title="SQLite 寫入衝突時的處理",
            summary="多個程序同時寫入 SQLite 出現鎖定錯誤時，改用 BEGIN IMMEDIATE、busy_timeout 與有限重試。",
            keywords=["SQLite", "database is locked", "並行寫入", "鎖定"],
            kind="experience",
            content_md="## 背景\n兩個程序同時寫入時出現 sqlite3.OperationalError。\n\n## 做法\n設定 busy_timeout 並重試。",
            applies_when="本機 SQLite 有多個寫入者時。",
        )
    )["id"]
    ids["deploy"] = core.create(
        memory(
            title="部署前檢查清單",
            summary="上線前依序確認測試、版本號與回滾方式。",
            keywords=["上線", "release"],
            content_md="## 步驟\n1. 跑完整測試。\n2. 確認版本號。\n3. 準備回滾指令。",
            applies_when="每次部署正式環境前。",
        )
    )["id"]
    ids["venv"] = core.create(
        memory(
            title="建立 Python 開發環境",
            summary="用 uv 建立虛擬環境並安裝開發相依套件。",
            keywords=["Python"],
            kind="procedure",
            domain="engineering",
            content_md="## 具體做法\n執行 `uv venv .venv` 後再 `uv pip install -e .[dev]`。",
            applies_when="新 clone 的 Python 專案。",
        )
    )["id"]
    ids["pref"] = core.create(
        memory(
            title="回覆一律使用繁體中文",
            summary="使用者明確指定所有回覆與文件使用繁體中文。",
            keywords=["繁體中文", "語言"],
            kind="preference",
            domain=None,
            basis="user_directive",
            content_md="## 偏好\n使用者明確指定。\n\n## 如何遵循\n回覆、文件與 skill 文字都用繁體中文。",
            applies_when="所有對話與文件。",
        )
    )["id"]
    return ids


def top_ids(result, n=1):
    return [item["id"] for item in result["items"][:n]]


def test_two_character_chinese_query(core):
    ids = seed(core)
    assert top_ids(core.find({"query": "部署"})) == [ids["deploy"]]
    assert top_ids(core.find({"query": "鎖定"})) == [ids["lock"]]


def test_chinese_phrase_without_spaces_uses_partial_matching(core):
    ids = seed(core)
    result = core.find({"query": "並行寫入衝突怎麼處理"})
    assert top_ids(result) == [ids["lock"]]


def test_pasted_english_error_message_finds_keyword_match(core):
    ids = seed(core)
    result = core.find({"query": "sqlite3.OperationalError: database is locked"})
    assert top_ids(result) == [ids["lock"]]


def test_keywords_are_not_the_only_entry(core):
    ids = seed(core)
    # 「uv venv」只出現在正文，不在關鍵字或標題。
    assert top_ids(core.find({"query": "uv venv"})) == [ids["venv"]]
    # 只出現在適用條件。
    assert ids["deploy"] in [i["id"] for i in core.find({"query": "正式環境"})["items"]]


def test_fullwidth_and_case_are_normalized(core):
    ids = seed(core)
    assert top_ids(core.find({"query": "ＳＱＬＩＴＥ"})) == [ids["lock"]]


def test_filters_pagination_and_no_match(core):
    ids = seed(core)
    prefs = core.find({"kind": "preference"})
    assert [i["id"] for i in prefs["items"]] == [ids["pref"]]
    eng = core.find({"domain": "工程"})
    assert ids["pref"] not in [i["id"] for i in eng["items"]] and eng["total"] == 3
    page1 = core.find({"limit": 2})
    page2 = core.find({"limit": 2, "offset": page1["next_offset"]})
    assert page1["next_offset"] == 2 and page2["next_offset"] is None
    assert len({i["id"] for i in page1["items"] + page2["items"]}) == 4
    empty = core.find({"query": "量子糾纏"})
    assert empty["no_match"] is True and empty["items"] == []


def test_find_returns_summary_fields_only(core):
    seed(core)
    item = core.find({"query": "部署"})["items"][0]
    assert {"id", "title", "summary", "keywords", "applies_when", "current_revision"} <= set(item)
    assert "content_md" not in item


def test_disabled_memories_hidden_unless_maintenance(core):
    ids = seed(core)
    core.update(ids["deploy"], {"request_id": rid(), "expected_revision": 1, "changes": {"status": "disabled"}, "change_reason": "過時"})
    assert core.find({"query": "部署"})["no_match"] is True
    assert top_ids(core.find({"query": "部署", "include_disabled": True})) == [ids["deploy"]]
