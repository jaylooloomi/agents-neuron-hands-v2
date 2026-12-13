"""測試用的成果與請求範本。"""

from __future__ import annotations

import json
import uuid
from typing import Any


def rid() -> str:
    return str(uuid.uuid4())


def source(session_id: str = "sess-0001", **extra: Any) -> dict[str, Any]:
    data = {"agent_tool": "claude-code", "session_id": session_id, "session_title": "測試對話"}
    data.update(extra)
    return data


def memory(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "request_id": rid(),
        "title": "Windows 上以 UTF-8 JSON 檔案呼叫本機 API",
        "summary": "在 Windows 以 curl 送出含中文的請求時，把 JSON 寫進 UTF-8 檔案再用 --data-binary 送出，避免碼頁轉換造成亂碼。",
        "keywords": ["curl", "UTF-8", "碼頁", "亂碼", "Windows"],
        "kind": "procedure",
        "domain": "engineering",
        "content_md": (
            "## 目標\n讓含中文的請求正確送到本機 API。\n\n"
            "## 具體做法\n1. 用 Write 工具把 JSON 寫到 UTF-8 檔案。\n"
            "2. 執行 `curl -sS -X POST $BASE/v1/find -H 'Content-Type: application/json' --data-binary @req.json`。\n\n"
            "## 實際結果\n中文查詢可正確命中。"
        ),
        "applies_when": "Windows 主機、命令列參數含非 ASCII 文字時。",
        "basis": "observation",
        "suggested_prompt": "照這筆成果的具體做法逐步執行，每一步完成後確認結果，最後回報做了哪些事。",
        "sources": [source()],
    }
    payload.update(overrides)
    return payload


# ---------------------------------------------------------------------- 示意的對話紀錄（0.3.3）


def write_transcript(project: Any, session_id: str, entries: list[dict[str, Any]], *, spaced: bool = False) -> Any:
    """在 conftest 隔離的 CLAUDE_CONFIG_DIR 寫一份示意的對話紀錄（一行一個 JSON），回傳路徑。"""
    from hands.core import transcripts

    directory = transcripts.projects_root() / transcripts.encode_project(project)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{session_id}.jsonl"
    separators = (", ", ": ") if spaced else (",", ":")
    path.write_text(
        "".join(json.dumps(e, ensure_ascii=False, separators=separators) + "\n" for e in entries), encoding="utf-8"
    )
    return path


def jsonl_line(entry: dict[str, Any]) -> str:
    return json.dumps(entry, ensure_ascii=False, separators=(",", ":"))


def append_entries(path: Any, entries: list[dict[str, Any]]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for entry in entries:
            handle.write(jsonl_line(entry) + "\n")


def user_entry(content: Any, at: str | None = "2026-12-10T01:00:00Z", **extra: Any) -> dict[str, Any]:
    return {"type": "user", "timestamp": at, "message": {"role": "user", "content": content}, **extra}


def assistant_entry(text: str, at: str = "2026-12-10T01:00:05Z") -> dict[str, Any]:
    return {"type": "assistant", "timestamp": at, "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def cross_entry(text: str, at: str = "2026-12-10T01:10:00Z", **extra: Any) -> dict[str, Any]:
    body = f'<cross-session-message from="abc" from-name="另一段">{text}</cross-session-message>'
    return {"type": "user", "isMeta": True, "timestamp": at, "message": {"role": "user", "content": body}, **extra}


HOST_ENTRIES = [  # 宿主自己寫的紀錄：不是新訊息
    {"type": "cost-state", "costUSD": 1.2},
    {"type": "custom-title", "customTitle": "示意標題"},
    {"type": "last-prompt", "lastPrompt": "示意"},
    {"type": "attachment", "attachment": {"type": "tools-used"}},
]
