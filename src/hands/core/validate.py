"""輸入驗證：所有入口共用同一套結構規則與繁體中文錯誤訊息。

這裡只做固定規則（型別、值域、長度、必填、未知欄位），不判斷語意正確性。
必填規則依 Schema規劃.md 的授權由開發時決定，理由見 docs/dev/engineering-decisions.md。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

from ..errors import InvalidInput
from ..storage.schema import BASES, KINDS, RELATION_TYPES, STATUSES, VERIFICATION_STATUSES
from ..util import fold, normalize_newlines

PURPOSES = ("task", "maintenance")

LIMITS = {
    "title": 200,
    "summary": 1000,
    "content_md": 100_000,
    "applies_when": 4000,
    "suggested_prompt": 2000,
    "change_reason": 2000,
    "keyword": 100,
    "keywords": 30,
    "locator": 1000,
    "session_title": 500,
    "agent_name": 200,
    "agent_tool": 100,
    "session_id": 500,
    "sources": 50,
    "relations": 50,
    "ids": 50,
    "query": 1000,
}

# 文字欄位只允許 tab、換行兩種控制字元（\r 先由 normalize_newlines 轉成 \n）。其他控制字元在正常文字中
# 幾乎不會出現，最常見的來源是宿主 Bash 工具把指令裡的 \\ 合併成 \，讓 JSON 的 \\b、\\f 變成退格、換頁。
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_CONTROL_HINT = (
    "；常見原因是指令中的反斜線被宿主合併（例如 \\\\b 變成退格）。"
    "請用 Write 工具把請求寫成 UTF-8 檔案，再以 --file 重送"
)


def control_char_message(value: str) -> str | None:
    found = _CONTROL.search(value)
    if not found:
        return None
    return f"含控制字元 U+{ord(found.group()):04X}" + _CONTROL_HINT


_REQUEST_ID = re.compile(r"^[A-Za-z0-9._:\-]{8,200}$")
_AGENT_TOOL = re.compile(r"^[a-z0-9][a-z0-9._\-]*$")
_MEMORY_ID = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")

MEMORY_FIELDS = (
    "title",
    "summary",
    "keywords",
    "kind",
    "domain",
    "content_md",
    "applies_when",
    "basis",
    "verification_status",
    "suggested_prompt",
)
UPDATABLE_FIELDS = MEMORY_FIELDS + ("status",)
# 新增（含整併）時必須附建議 prompt 的類型（使用者決定，2026-12-12；E60）。
PROMPT_REQUIRED_KINDS = ("procedure", "experience")


class Collector:
    def __init__(self) -> None:
        self.errors: list[dict[str, str]] = []

    def add(self, field: str, message: str) -> None:
        self.errors.append({"field": field, "message": message})

    def raise_if_any(self, summary: str = "輸入無效") -> None:
        if not self.errors:
            return
        preview = "；".join(f"{item['field']}：{item['message']}" for item in self.errors[:6])
        if len(self.errors) > 6:
            preview += f"；另有 {len(self.errors) - 6} 項"
        raise InvalidInput(f"{summary}（{preview}）", details=self.errors)


def reject_unknown(c: Collector, data: dict, allowed: Iterable[str], where: str = "") -> None:
    allowed_set = set(allowed)
    for key in data:
        if key not in allowed_set:
            c.add(f"{where}{key}", f"不是允許的欄位；可用欄位：{', '.join(sorted(allowed_set))}")


def _text(
    c: Collector,
    data: dict,
    name: str,
    *,
    required: bool,
    single_line: bool = False,
    field_label: str | None = None,
) -> str | None:
    label = field_label or name
    if name not in data or data[name] is None:
        if required:
            c.add(label, "為必填")
        return None
    value = data[name]
    if not isinstance(value, str):
        c.add(label, "必須是字串")
        return None
    value = normalize_newlines(value).strip()
    if single_line:
        value = " ".join(value.split())
    if not value:
        if required:
            c.add(label, "不可為空白")
        return None
    limit = LIMITS.get(name)
    if limit and len(value) > limit:
        c.add(label, f"長度 {len(value)} 超過上限 {limit} 字元")
    problem = control_char_message(value)
    if problem:
        c.add(label, problem)
    return value


def _enum(c: Collector, data: dict, name: str, allowed: tuple[str, ...], *, required: bool) -> str | None:
    if name not in data or data[name] is None:
        if required:
            c.add(name, f"為必填，可用值：{', '.join(allowed)}")
        return None
    value = data[name]
    if not isinstance(value, str) or value.strip() not in allowed:
        c.add(name, f"值「{value}」無效，可用值：{', '.join(allowed)}")
        return None
    return value.strip()


def _keywords(c: Collector, data: dict, *, required: bool) -> list[str] | None:
    if "keywords" not in data or data["keywords"] is None:
        if required:
            c.add("keywords", "為必填（JSON 字串陣列，至少一個詞）")
        return None
    value = data["keywords"]
    if not isinstance(value, list):
        c.add("keywords", "必須是 JSON 字串陣列")
        return None
    seen: set[str] = set()
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str):
            c.add(f"keywords[{index}]", "必須是字串")
            continue
        word = " ".join(item.split())
        if not word:
            continue
        if len(word) > LIMITS["keyword"]:
            c.add(f"keywords[{index}]", f"長度超過上限 {LIMITS['keyword']} 字元")
            continue
        problem = control_char_message(word)
        if problem:
            c.add(f"keywords[{index}]", problem)
            continue
        key = fold(word)
        if key in seen:
            continue
        seen.add(key)
        result.append(word)
    if required and not result:
        c.add("keywords", "至少需要一個非空白關鍵字")
    if len(result) > LIMITS["keywords"]:
        c.add("keywords", f"最多 {LIMITS['keywords']} 個關鍵字")
    return result


def memory_fields(data: Any, *, partial: bool, where: str = "") -> dict[str, Any]:
    """驗證成果欄位。partial=True 用於更新：只驗證有出現的欄位。"""
    c = Collector()
    if not isinstance(data, dict):
        raise InvalidInput(f"{where or '成果內容'}必須是 JSON 物件")
    allowed = UPDATABLE_FIELDS if partial else MEMORY_FIELDS
    reject_unknown(c, data, allowed, where)
    required = not partial
    out: dict[str, Any] = {}

    def present(name: str) -> bool:
        return not partial or name in data

    if present("title"):
        out["title"] = _text(c, data, "title", required=True, single_line=True)
    if present("summary"):
        out["summary"] = _text(c, data, "summary", required=True)
    if present("keywords"):
        out["keywords"] = _keywords(c, data, required=True)
    if present("kind"):
        out["kind"] = _enum(c, data, "kind", KINDS, required=True)
    if "domain" in data:
        domain = data["domain"]
        if domain is not None and not isinstance(domain, str):
            c.add("domain", "必須是字串（領域代碼或名稱）或 null")
        else:
            out["domain"] = domain.strip() if isinstance(domain, str) and domain.strip() else None
    elif required:
        out["domain"] = None
    if present("content_md"):
        out["content_md"] = _text(c, data, "content_md", required=True)
    if present("applies_when"):
        out["applies_when"] = _text(c, data, "applies_when", required=True)
    if present("basis"):
        out["basis"] = _enum(c, data, "basis", BASES, required=True)
    if "verification_status" in data:
        out["verification_status"] = _enum(c, data, "verification_status", VERIFICATION_STATUSES, required=True)
    elif required:
        out["verification_status"] = "unverified"
    if "suggested_prompt" in data and data["suggested_prompt"] is not None:
        out["suggested_prompt"] = _text(c, data, "suggested_prompt", required=True)
    elif partial and "suggested_prompt" in data:
        c.add("suggested_prompt", "修改不能清空建議 prompt；要修改就給新的內容")
    elif required:
        out["suggested_prompt"] = None
        if out.get("kind") in PROMPT_REQUIRED_KINDS:
            c.add("suggested_prompt", "新增流程或經驗時必填：遇到相同情況時，可以直接交給 AI Agent 的一段指令")
    if partial and "status" in data:
        out["status"] = _enum(c, data, "status", STATUSES, required=True)
    c.raise_if_any("成果欄位無效")
    return out


@dataclass(frozen=True)
class SourceInput:
    agent_tool: str
    session_id: str
    session_title: str | None
    agent_name: str | None
    locator: str

    def as_dict(self) -> dict:
        return {
            "agent_tool": self.agent_tool,
            "session_id": self.session_id,
            "session_title": self.session_title,
            "agent_name": self.agent_name,
            "locator": self.locator,
        }


def sources(value: Any, *, required: bool) -> list[SourceInput]:
    c = Collector()
    if value is None:
        if required:
            c.add("sources", "為必填：至少一個來源對話（agent_tool 與 session_id），成果才能追溯")
        c.raise_if_any("來源無效")
        return []
    if not isinstance(value, list):
        raise InvalidInput("sources 必須是陣列", details=[{"field": "sources", "message": "必須是陣列"}])
    if required and not value:
        c.add("sources", "至少需要一個來源對話")
    if len(value) > LIMITS["sources"]:
        c.add("sources", f"最多 {LIMITS['sources']} 個來源")
    result: list[SourceInput] = []
    seen: set[tuple[str, str, str]] = set()
    allowed = ("agent_tool", "session_id", "session_title", "agent_name", "locator")
    for index, item in enumerate(value):
        where = f"sources[{index}]."
        if not isinstance(item, dict):
            c.add(f"sources[{index}]", "必須是 JSON 物件")
            continue
        reject_unknown(c, item, allowed, where)
        tool = _text(c, item, "agent_tool", required=True, single_line=True, field_label=where + "agent_tool")
        if tool is not None:
            tool = tool.lower()
            if not _AGENT_TOOL.match(tool):
                c.add(where + "agent_tool", "只能用小寫英數字與 . _ -，例如 claude-code")
        session_id = _text(c, item, "session_id", required=True, single_line=True, field_label=where + "session_id")
        title = _text(c, item, "session_title", required=False, single_line=True, field_label=where + "session_title")
        agent_name = _text(c, item, "agent_name", required=False, single_line=True, field_label=where + "agent_name")
        locator = _text(c, item, "locator", required=False, field_label=where + "locator") or ""
        if tool and session_id:
            key = (tool, session_id, locator)
            if key in seen:
                continue
            seen.add(key)
            result.append(SourceInput(tool, session_id, title, agent_name, locator))
    c.raise_if_any("來源無效")
    return result


@dataclass(frozen=True)
class RelationInput:
    relation_type: str
    to_memory_id: str

    def as_dict(self) -> dict:
        return {"type": self.relation_type, "to": self.to_memory_id}


def relations(value: Any) -> list[RelationInput]:
    if value is None:
        return []
    c = Collector()
    if not isinstance(value, list):
        raise InvalidInput("relations 必須是陣列", details=[{"field": "relations", "message": "必須是陣列"}])
    if len(value) > LIMITS["relations"]:
        c.add("relations", f"最多 {LIMITS['relations']} 個關聯")
    result: list[RelationInput] = []
    seen: set[tuple[str, str]] = set()
    for index, item in enumerate(value):
        where = f"relations[{index}]."
        if not isinstance(item, dict):
            c.add(f"relations[{index}]", "必須是 JSON 物件")
            continue
        reject_unknown(c, item, ("type", "to"), where)
        rel_type = _enum(c, item, "type", RELATION_TYPES, required=True)
        target = item.get("to")
        if not isinstance(target, str) or not _MEMORY_ID.match(target.strip()):
            c.add(where + "to", "必須是既有成果 ID")
            continue
        if rel_type:
            key = (rel_type, target.strip())
            if key not in seen:
                seen.add(key)
                result.append(RelationInput(rel_type, target.strip()))
    c.raise_if_any("關聯無效")
    return result


def request_id(value: Any, *, field: str = "request_id") -> str:
    if not isinstance(value, str) or not _REQUEST_ID.match(value.strip()):
        raise InvalidInput(
            f"{field} 必須是 8–200 字元的識別碼（英數字與 . _ : -），建議每個邏輯請求使用一個 UUID，重送時沿用同一個值",
            details=[{"field": field, "message": "格式無效"}],
        )
    return value.strip()


def memory_id(value: Any, *, field: str = "id") -> str:
    if not isinstance(value, str) or not _MEMORY_ID.match(value.strip()):
        raise InvalidInput(f"{field} 不是有效的成果 ID", details=[{"field": field, "message": "格式無效"}])
    return value.strip()


def memory_ids(value: Any) -> list[str]:
    if not isinstance(value, list) or not value:
        raise InvalidInput("ids 必須是非空的成果 ID 陣列", details=[{"field": "ids", "message": "必須是非空陣列"}])
    if len(value) > LIMITS["ids"]:
        raise InvalidInput(f"ids 一次最多 {LIMITS['ids']} 筆", details=[{"field": "ids", "message": "數量過多"}])
    result: list[str] = []
    for index, item in enumerate(value):
        mid = memory_id(item, field=f"ids[{index}]")
        if mid not in result:
            result.append(mid)
    return result


def positive_int(value: Any, *, field: str, minimum: int = 1, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidInput(f"{field} 必須是整數", details=[{"field": field, "message": "必須是整數"}])
    if value < minimum or (maximum is not None and value > maximum):
        bound = f"{minimum}–{maximum}" if maximum is not None else f"≥ {minimum}"
        raise InvalidInput(f"{field} 必須在 {bound} 之間", details=[{"field": field, "message": "超出範圍"}])
    return value


def change_reason(data: dict, *, required: bool, default: str | None = None) -> str | None:
    c = Collector()
    value = _text(c, data, "change_reason", required=required)
    c.raise_if_any("變更原因無效")
    return value or default


def purpose(value: Any) -> str:
    if value not in PURPOSES:
        raise InvalidInput(
            "purpose 必須是 task（主動載入全文供當前任務使用，會計次）或 maintenance（維護、比對、核對，不計次）",
            details=[{"field": "purpose", "message": "值無效"}],
        )
    return value


def query_text(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise InvalidInput("query 必須是字串", details=[{"field": "query", "message": "必須是字串"}])
    text = " ".join(normalize_newlines(value).split())
    if len(text) > LIMITS["query"]:
        raise InvalidInput(f"query 超過 {LIMITS['query']} 字元", details=[{"field": "query", "message": "過長"}])
    return text or None


def boolean(value: Any, *, field: str, default: bool) -> bool:
    if value is None:
        return default
    if not isinstance(value, bool):
        raise InvalidInput(f"{field} 必須是 true 或 false", details=[{"field": field, "message": "必須是布林值"}])
    return value
