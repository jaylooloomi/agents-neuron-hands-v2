"""單程序記憶體快取，有容量上限。

- 單筆快取：成果目前內容與來源（不含 use_count；計次每次從資料庫讀）。
- 搜尋快取：查詢條件 → 排序後的 ID 清單；搜尋語料（全部成果的可搜尋欄位）。
- 失效：寫入交易提交後由核心呼叫 clear()，清掉全部單筆與搜尋快取並把世代號加一（關聯與共用來源會影響其他成果的讀取結果）；invalidate(ids) 保留給只影響指定成果的情況。
- 回填競爭：讀取前記下世代號，回填時世代號已變就放棄回填，避免把寫入前讀到的舊資料放回快取。
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Any, Hashable


class MemoryCache:
    def __init__(self, max_items: int = 1024, max_searches: int = 256) -> None:
        self._lock = threading.Lock()
        self._generation = 0
        self._items: OrderedDict[str, Any] = OrderedDict()
        self._searches: OrderedDict[Hashable, Any] = OrderedDict()
        self._corpus: Any = None
        self.max_items = max_items
        self.max_searches = max_searches
        self.hits = 0
        self.misses = 0

    def generation(self) -> int:
        with self._lock:
            return self._generation

    def get_item(self, key: str) -> Any:
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                self.hits += 1
                return self._items[key]
            self.misses += 1
            return None

    def put_item(self, key: str, value: Any, read_generation: int) -> bool:
        with self._lock:
            if read_generation != self._generation:
                return False
            self._items[key] = value
            self._items.move_to_end(key)
            while len(self._items) > self.max_items:
                self._items.popitem(last=False)
            return True

    def get_search(self, key: Hashable) -> Any:
        with self._lock:
            if key in self._searches:
                self._searches.move_to_end(key)
                self.hits += 1
                return self._searches[key]
            self.misses += 1
            return None

    def put_search(self, key: Hashable, value: Any, read_generation: int) -> bool:
        with self._lock:
            if read_generation != self._generation:
                return False
            self._searches[key] = value
            self._searches.move_to_end(key)
            while len(self._searches) > self.max_searches:
                self._searches.popitem(last=False)
            return True

    def get_corpus(self) -> Any:
        with self._lock:
            return self._corpus

    def put_corpus(self, value: Any, read_generation: int) -> bool:
        with self._lock:
            if read_generation != self._generation:
                return False
            self._corpus = value
            return True

    def invalidate(self, ids: list[str] | tuple[str, ...] = ()) -> int:
        with self._lock:
            self._generation += 1
            for key in ids:
                self._items.pop(key, None)
            self._searches.clear()
            self._corpus = None
            return self._generation

    def clear(self) -> None:
        with self._lock:
            self._generation += 1
            self._items.clear()
            self._searches.clear()
            self._corpus = None

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "generation": self._generation,
                "items": len(self._items),
                "searches": len(self._searches),
                "corpus_loaded": int(self._corpus is not None),
                "hits": self.hits,
                "misses": self.misses,
            }
