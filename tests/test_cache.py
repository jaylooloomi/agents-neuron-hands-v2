"""快取：更新後讀不到過時內容；回填競爭不會放回舊資料。"""

from __future__ import annotations

from hands.cache import MemoryCache
from helpers import memory, rid


def test_find_and_get_are_fresh_after_update(core):
    mid = core.create(memory())["id"]
    core.find({"query": "curl"})
    core.get({"ids": [mid], "purpose": "maintenance"})
    assert core.cache.stats()["items"] == 1 and core.cache.stats()["searches"] == 1
    core.update(
        mid,
        {"request_id": rid(), "expected_revision": 1, "changes": {"title": "改名後的標題", "keywords": ["httpie"]}, "change_reason": "改名"},
    )
    got = core.get({"ids": [mid], "purpose": "maintenance"})["items"][0]
    assert got["title"] == "改名後的標題" and got["current_revision"] == 2
    found = core.find({"query": "httpie"})
    assert [i["id"] for i in found["items"]] == [mid] and found["items"][0]["current_revision"] == 2


def test_cache_hit_still_counts_task_load(core):
    mid = core.create(memory())["id"]
    core.get({"ids": [mid], "purpose": "maintenance"})  # 先放進快取
    result = core.get({"ids": [mid], "purpose": "task", "request_id": rid()})
    assert result["items"][0]["use_count"] == 1
    assert core.cache.hits >= 1


def test_stale_fill_is_rejected_after_invalidation():
    cache = MemoryCache()
    gen = cache.generation()
    stale = {"title": "寫入前讀到的舊內容"}
    cache.invalidate(["M1"])  # 寫入提交後失效
    assert cache.put_item("M1", stale, gen) is False
    assert cache.get_item("M1") is None
    assert cache.put_item("M1", {"title": "新內容"}, cache.generation()) is True


def test_capacity_is_bounded():
    cache = MemoryCache(max_items=3, max_searches=2)
    gen = cache.generation()
    for i in range(10):
        cache.put_item(f"M{i}", i, gen)
        cache.put_search(("q", i), [i], gen)
    stats = cache.stats()
    assert stats["items"] == 3 and stats["searches"] == 2
