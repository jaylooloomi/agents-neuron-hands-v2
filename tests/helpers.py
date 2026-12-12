"""測試用的成果與請求範本。"""

from __future__ import annotations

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
