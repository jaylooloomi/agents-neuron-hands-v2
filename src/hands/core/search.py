"""文字查找：繁體中文、英文錯誤訊息與關鍵字都能找到同一筆成果。

做法（工程決定，見 docs/dev/engineering-decisions.md）：
- 查詢先做 NFKC＋casefold，拆成英數詞與中日韓連續字串；三字以上的中文詞另取雙字片段作模糊比對。
- 每個詞在標題、關鍵字、摘要、適用條件、正文、建議 prompt 中以子字串比對並加權；關鍵字不是唯一入口。
- 若成果的關鍵字（例如 "database is locked"）整段出現在查詢裡（例如貼上整段錯誤訊息），額外加分。
- 依分數、使用次數、更新時間排序。資料量小（個人成果數千筆內）直接在記憶體掃描；
  若日後超出效能需求，再以 SQLite FTS5 trigram 做候選篩選。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..util import fold

_TOKEN = re.compile(
    r"[a-z0-9_][a-z0-9_.\-]*"
    r"|[㐀-䶿一-鿿豈-﫿぀-ヿ가-힯]+"
)
_CJK = re.compile(r"^[㐀-䶿一-鿿豈-﫿぀-ヿ가-힯]+$")

STOPWORDS = frozenset(
    {
        "a", "an", "the", "is", "are", "was", "were", "be", "been", "to", "of", "in", "on",
        "for", "and", "or", "not", "it", "this", "that", "with", "at", "by", "as", "from",
        "how", "what", "why", "do", "does", "我", "你", "的", "了", "是", "在", "和",
    }
)

FIELD_WEIGHTS = (
    ("title", 6.0),
    ("keywords", 5.0),
    ("summary", 3.0),
    ("applies_when", 2.0),
    ("content", 1.0),
    ("suggested_prompt", 1.0),
)
SOFT_FACTOR = 0.25
PHRASE_BONUS = 6.0
KEYWORD_IN_QUERY_BONUS = 6.0


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def is_cjk(text: str) -> bool:
    return bool(_CJK.match(text))


@dataclass(frozen=True)
class QueryTerms:
    phrase: str
    hard: tuple[str, ...]
    soft: tuple[str, ...]


def analyze(query: str) -> QueryTerms:
    folded = " ".join(fold(query).split())
    tokens: list[str] = []
    for match in _TOKEN.finditer(folded):
        token = match.group(0).strip("._-")
        if not token:
            continue
        tokens.append(token)
        if "." in token or "-" in token:
            tokens.extend(part for part in re.split(r"[.\-]+", token) if part)
    tokens = _unique(tokens)
    hard = [t for t in tokens if len(t) >= 2 and t not in STOPWORDS]
    if not hard:
        hard = [t for t in tokens if t not in STOPWORDS] or tokens
    soft: list[str] = []
    for token in hard:
        if is_cjk(token) and len(token) >= 3:
            soft.extend(token[i : i + 2] for i in range(len(token) - 1))
    soft = [s for s in _unique(soft) if s not in hard]
    return QueryTerms(phrase=folded, hard=tuple(hard), soft=tuple(soft))


@dataclass
class SearchDoc:
    id: str
    kind: str
    domain_id: str | None
    status: str
    updated_at: str
    use_count: int
    fields: dict[str, str] = field(default_factory=dict)
    keywords_folded: tuple[str, ...] = ()


def build_doc(record: dict) -> SearchDoc:
    keywords = record.get("keywords") or []
    return SearchDoc(
        id=record["id"],
        kind=record["kind"],
        domain_id=record.get("domain_id"),
        status=record["status"],
        updated_at=record["updated_at"],
        use_count=int(record.get("use_count") or 0),
        fields={
            "title": fold(record["title"]),
            "keywords": "\n".join(fold(k) for k in keywords),
            "summary": fold(record["summary"]),
            "applies_when": fold(record["applies_when"]),
            "content": fold(record["content_md"]),
            "suggested_prompt": fold(record.get("suggested_prompt") or ""),
        },
        keywords_folded=tuple(" ".join(fold(k).split()) for k in keywords),
    )


def score(doc: SearchDoc, terms: QueryTerms) -> float:
    total = 0.0
    matched = 0
    for term in terms.hard:
        hit = 0.0
        for name, weight in FIELD_WEIGHTS:
            if term in doc.fields[name]:
                hit += weight
        if hit:
            matched += 1
            total += hit
    for term in terms.soft:
        for name, weight in FIELD_WEIGHTS:
            if term in doc.fields[name]:
                total += weight * SOFT_FACTOR
    phrase = terms.phrase
    if len(phrase) >= 2 and len(terms.hard) > 1:
        for name in ("title", "keywords", "summary"):
            if phrase in doc.fields[name]:
                total += PHRASE_BONUS
                break
    for keyword in doc.keywords_folded:
        if len(keyword) >= 4 and keyword in phrase:
            total += KEYWORD_IN_QUERY_BONUS
    if terms.hard and total > 0:
        total *= 0.4 + 0.6 * (matched / len(terms.hard))
    return round(total, 4)


def rank(docs: list[SearchDoc], query: str | None) -> list[tuple[str, float | None]]:
    if not query:
        ordered = sorted(docs, key=lambda d: (d.updated_at, d.id), reverse=True)
        return [(d.id, None) for d in ordered]
    terms = analyze(query)
    scored = [(score(d, terms), d) for d in docs]
    hits = [(s, d) for s, d in scored if s > 0]
    # 穩定排序分三次：分數高→使用次數多→最近更新→ID。
    hits.sort(key=lambda item: item[1].id)
    hits.sort(key=lambda item: item[1].updated_at, reverse=True)
    hits.sort(key=lambda item: (-item[0], -item[1].use_count))
    return [(d.id, s) for s, d in hits]
