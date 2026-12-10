"""讀取 Claude Code 本機對話紀錄（~/.claude/projects/<編碼路徑>/<session_id>.jsonl）。

用途：
- current：沉澱時取得目前 session 的 session_id 與標題，作為來源（sources.agent_tool + session_id）。
- list：批次沉澱（S08）選取日期／專案範圍內的 sessions。
- render：把紀錄轉成可讀文字並分頁，供 subagent 萃取；標明壓縮摘要與略過的內容，不假稱讀到完整原文。

只讀取，不修改宿主檔案。紀錄格式屬於宿主內部格式，無法辨識的項目會略過並計數。

助手進度說明（narration）：部分宿主版本把助手在工具呼叫之間對使用者說的話，改寫成摘要後存成思考區塊
（有文字、簽章帶 narration 標記，或條目有 staysIfReplyIsCut）。真正的思考內容不輸出；進度說明以 #N.k
另外標出並註明是改寫摘要，既有的 #N 編號（成果 locator 依賴它）維持不變。

其他 session 傳來的訊息：宿主把它存成 isMeta 的 user 訊息，內文包在 <cross-session-message> 裡。render 同樣以
#N.k 標出並註明來源 session；list 另外計數，不算進使用者輪數。

render 分頁同時限制字元數（預設 25000）與 UTF-8 位元組數（預設 24000）。Claude Code 的 Bash 工具以位元組計算顯示
上限（實測 31.1KB 的輸出被另存成檔案），中文一字 3 位元組，只限字元數時中文頁會超過上限。

壓縮摘要：宿主壓縮對話時在紀錄中加入摘要，但這份紀錄前面的原文仍在。摘要之前有原文時，標明「以原文為準」；
摘要出現在紀錄開頭時，才標明「摘要之前的原文不在這份紀錄中」。
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from ..errors import InvalidInput, NotFound
from ..paths import claude_config_dir

AGENT_TOOL = "claude-code"
TOOL_RESULT_LIMIT = 400
TOOL_INPUT_LIMIT = 300


def projects_root() -> Path:
    return claude_config_dir() / "projects"


def encode_project(path: str | os.PathLike) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(Path(path).resolve()))


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _entries(path: Path) -> Iterator[dict[str, Any]]:
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(entry, dict):
                yield entry


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text")
    return ""


_CROSS_SESSION = re.compile(r"<cross-session-message\b([^>]*)>(.*?)(?:</cross-session-message>|\Z)", re.S)
_ATTRIBUTE = re.compile(r'([\w-]+)="([^"]*)"')


def _cross_session(entry: dict[str, Any]) -> tuple[str, str] | None:
    """其他 session 傳來的訊息（見模組說明）：回傳（來源 session, 內文）；不是這類訊息時回傳 None。"""
    if entry.get("type") != "user" or not entry.get("isMeta"):
        return None
    found = _CROSS_SESSION.search(_text_of((entry.get("message") or {}).get("content")))
    if not found:
        return None
    attributes = dict(_ATTRIBUTE.findall(found.group(1)))
    name, session = attributes.get("from-name"), attributes.get("from")
    source = f"{name}（{session}）" if name and session else name or session or "來源不明"
    return source, found.group(2).strip()


def _summary(path: Path) -> dict[str, Any]:
    title = None
    cwd = None
    first_prompt = None
    turns = 0
    cross_session = 0
    for entry in _entries(path):
        kind = entry.get("type")
        if kind == "custom-title" and entry.get("customTitle"):
            title = entry["customTitle"]
        elif kind in ("summary",) and entry.get("summary") and not title:
            title = entry["summary"]
        elif kind in ("user", "assistant") and not entry.get("isSidechain"):
            cwd = cwd or entry.get("cwd")
            if _cross_session(entry) is not None:
                cross_session += 1
            elif kind == "user" and not entry.get("isMeta") and not entry.get("isCompactSummary"):
                text = _text_of(entry.get("message", {}).get("content")).strip()
                if text and not text.startswith("<"):
                    turns += 1
                    if first_prompt is None:
                        first_prompt = text[:200]
    stat = path.stat()
    return {
        "agent_tool": AGENT_TOOL,
        "session_id": path.stem,
        "title": title,
        "first_prompt": first_prompt,
        "project_dir": cwd,
        "user_turns": turns,
        "cross_session_messages": cross_session,
        "modified_at": _iso(stat.st_mtime),
        "size_bytes": stat.st_size,
        "fingerprint": f"{stat.st_size}-{stat.st_mtime_ns}",
        "path": str(path),
    }


def _project_dirs(cwd: str | None, all_projects: bool) -> list[Path]:
    root = projects_root()
    if not root.exists():
        return []
    if all_projects:
        return sorted(p for p in root.iterdir() if p.is_dir())
    directory = root / encode_project(cwd or os.getcwd())
    return [directory] if directory.is_dir() else []


def _parse_day(value: str | None, end: bool = False) -> float | None:
    if not value:
        return None
    try:
        day = datetime.strptime(value, "%Y-%m-%d")
    except ValueError as exc:
        raise InvalidInput(f"日期格式需為 YYYY-MM-DD：{value}") from exc
    stamp = day.timestamp()
    return stamp + 86400 if end else stamp


def list_sessions(
    *, cwd: str | None = None, all_projects: bool = False, since: str | None = None, until: str | None = None, limit: int = 50
) -> dict[str, Any]:
    start, stop = _parse_day(since), _parse_day(until, end=True)
    files = []
    for directory in _project_dirs(cwd, all_projects):
        for path in directory.glob("*.jsonl"):
            mtime = path.stat().st_mtime
            if (start is not None and mtime < start) or (stop is not None and mtime >= stop):
                continue
            files.append((mtime, path))
    files.sort(reverse=True)
    items = [_summary(path) for _, path in files[: max(1, limit)]]
    return {"projects_root": str(projects_root()), "total": len(files), "items": items}


SESSION_ENV = "CLAUDE_CODE_SESSION_ID"


def current(cwd: str | None = None) -> dict[str, Any]:
    """目前 session：優先用宿主提供給命令的 CLAUDE_CODE_SESSION_ID；沒有時才以最近修改的紀錄檔推定。"""
    session_id = os.environ.get(SESSION_ENV, "").strip()
    if session_id:
        try:
            info = _summary(resolve(session_id, cwd))
        except NotFound:
            info = {"agent_tool": AGENT_TOOL, "session_id": session_id, "title": None, "path": None}
        info["identified_by"] = f"環境變數 {SESSION_ENV}"
        return info
    dirs = _project_dirs(cwd, False)
    candidates = [path for d in dirs for path in d.glob("*.jsonl")]
    if not candidates:
        raise NotFound(f"找不到 {cwd or os.getcwd()} 的 Claude Code 對話紀錄（{projects_root()}）。")
    latest = max(candidates, key=lambda p: p.stat().st_mtime)
    info = _summary(latest)
    info["identified_by"] = "最近修改的紀錄檔（推定）"
    info["note"] = "宿主沒有提供 session ID，依最近修改時間推定；同一專案同時開多個對話時可能不準，請在回報中說明。"
    return info


def resolve(target: str, cwd: str | None = None) -> Path:
    path = Path(target)
    if path.suffix == ".jsonl" and path.exists():
        return path
    root = projects_root()
    for directory in _project_dirs(cwd, False) + _project_dirs(None, True):
        candidate = directory / f"{target}.jsonl"
        if candidate.exists():
            return candidate
    raise NotFound(f"找不到 session {target} 的紀錄（{root}）。")


def _clip(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[:limit] + f"…（略 {len(text) - limit} 字）"


def _is_narration(entry: dict[str, Any], block: dict[str, Any]) -> bool:
    """思考區塊是否其實是宿主保存的助手進度說明（見模組說明）。真正的思考內容一律回傳 False。"""
    text = block.get("thinking")
    if not isinstance(text, str) or not text.strip():
        return False
    if entry.get("staysIfReplyIsCut") is True:
        return True
    signature = block.get("signature")
    if not isinstance(signature, str) or not signature:
        return False
    try:
        raw = base64.b64decode(signature + "=" * (-len(signature) % 4))
    except (binascii.Error, ValueError):
        return False
    return b"narration" in raw


def _seconds_between(earlier: str, later: str) -> float:
    """兩個 ISO 時間（取到秒）相差幾秒；任一個無法解析時回 0。"""
    try:
        return (datetime.fromisoformat(later) - datetime.fromisoformat(earlier)).total_seconds()
    except ValueError:
        return 0.0


def _page(text: str, offset: int, max_chars: int, max_bytes: int | None) -> str:
    """從 offset 起取一頁：最多 max_chars 字，且 UTF-8 編碼不超過 max_bytes 位元組；至少一個字，避免分頁停住。"""
    chunk = text[offset : offset + max_chars]
    if not max_bytes:
        return chunk
    size = 0
    for index, char in enumerate(chunk):
        size += len(char.encode("utf-8", "replace"))
        if size > max_bytes:
            return chunk[: max(index, 1)]
    return chunk


def render(
    target: str, *, cwd: str | None = None, offset: int = 0, max_chars: int = 25000, max_bytes: int | None = 24000
) -> dict[str, Any]:
    if offset < 0 or max_chars < 1 or (max_bytes is not None and max_bytes < 0):
        raise InvalidInput("render 的 offset 不能是負數，max_chars 至少 1，max_bytes 不能是負數（0 表示不限）")
    path = resolve(target, cwd)
    lines: list[str] = []
    turn = 0
    sub_turn, sub = -1, 0
    seen_narration: set[tuple[Any, str]] = set()
    stats = {
        "compact_summaries": 0,
        "compact_without_original": 0,
        "sidechain_skipped": 0,
        "tool_calls": 0,
        "narration": 0,
        "cross_session": 0,
        "unrecognized": 0,
    }
    title = None

    def sub_label() -> str:
        """#N.k：掛在前一個 #N 之下的附加項目（進度說明、其他 session 的訊息），不影響既有編號。"""
        nonlocal sub_turn, sub
        if sub_turn != turn:
            sub_turn, sub = turn, 0
        sub += 1
        return f"#{turn}.{sub}"

    compacted_at = ""  # 最近一個 compact_boundary 的時間：預先產生的摘要，條目時間早於實際套用壓縮的時間
    for entry in _entries(path):
        kind = entry.get("type")
        if kind == "custom-title":
            title = entry.get("customTitle") or title
            continue
        if kind == "system" and entry.get("subtype") == "compact_boundary":
            compacted_at = (entry.get("timestamp") or "")[:19]
            continue
        if kind not in ("user", "assistant"):
            continue
        if entry.get("isSidechain"):
            stats["sidechain_skipped"] += 1
            continue
        message = entry.get("message") or {}
        content = message.get("content")
        stamp = (entry.get("timestamp") or "")[:19]
        if kind == "user":
            cross = _cross_session(entry)
            if cross is not None:
                stats["cross_session"] += 1
                lines.append(f"\n{sub_label()} 其他 session 傳來的訊息（來自 {cross[0]}） {stamp}\n{cross[1]}")
                continue
            if entry.get("isMeta"):
                continue
            if entry.get("isCompactSummary"):
                stats["compact_summaries"] += 1
                if turn == 0:
                    stats["compact_without_original"] += 1
                    label = "壓縮摘要：這份紀錄中沒有摘要之前的原文，以下僅為摘要"
                else:
                    label = "宿主壓縮摘要：這份紀錄前面仍有原文，摘要與原文重疊時以原文為準"
                when = stamp
                if _seconds_between(stamp, compacted_at) > 60:
                    # 宿主可能先在背景產生摘要、之後才套用：顯示套用時間，另註摘要產生時間（摘要只涵蓋到那時）。
                    when = f"{compacted_at}（摘要產生於 {stamp}，只涵蓋到那時）"
                compacted_at = ""
                turn += 1
                lines.append(f"\n#{turn} [{label}] {when}\n{_text_of(content).strip()}")
                continue
            if isinstance(content, str):
                turn += 1
                lines.append(f"\n#{turn} 使用者 {stamp}\n{content.strip()}")
                continue
            if isinstance(content, list):
                texts, results = [], []
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "text":
                        texts.append(block.get("text", ""))
                    elif block.get("type") == "tool_result":
                        value = block.get("content")
                        value = _text_of(value) if isinstance(value, list) else str(value or "")
                        mark = "（錯誤）" if block.get("is_error") else ""
                        results.append(f"[工具結果{mark}] {_clip(value, TOOL_RESULT_LIMIT)}")
                if texts:
                    turn += 1
                    lines.append(f"\n#{turn} 使用者 {stamp}\n" + "\n".join(t.strip() for t in texts))
                for result in results:
                    lines.append(result)
                continue
            stats["unrecognized"] += 1
            continue
        # assistant
        if not isinstance(content, list):
            stats["unrecognized"] += 1
            continue
        parts = []
        narrations = []
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text" and block.get("text", "").strip():
                parts.append(block["text"].strip())
            elif block.get("type") == "tool_use":
                stats["tool_calls"] += 1
                tool_input = block.get("input") or {}
                brief = tool_input.get("description") or tool_input.get("command") or tool_input.get("file_path") or json.dumps(tool_input, ensure_ascii=False)
                parts.append(f"[工具 {block.get('name')}] {_clip(str(brief), TOOL_INPUT_LIMIT)}")
            elif block.get("type") == "thinking" and _is_narration(entry, block):
                note = block["thinking"].strip()
                key = (message.get("id"), note)
                if key not in seen_narration:
                    seen_narration.add(key)
                    narrations.append(note)
        # 進度說明在同一則訊息的文字與工具呼叫之前；編號掛在前一個 #N 之下，不影響既有編號。
        for note in narrations:
            stats["narration"] += 1
            lines.append(f"\n{sub_label()} 助手進度說明（宿主保存的改寫摘要，非原文） {stamp}\n{note}")
        if parts:
            turn += 1
            lines.append(f"\n#{turn} 助手 {stamp}\n" + "\n".join(parts))
    overlapping = stats["compact_summaries"] - stats["compact_without_original"]
    header = (
        f"# 對話紀錄：{title or path.stem}\n"
        f"agent_tool={AGENT_TOOL} session_id={path.stem}\n"
        f"已略過：思考內容、subagent 內部訊息 {stats['sidechain_skipped']} 則；工具結果每則最多 {TOOL_RESULT_LIMIT} 字。"
        + (
            f"\n助手進度說明 {stats['narration']} 則以 #N.k 標出：那是宿主保存的改寫摘要，不是助手輸出的原文。"
            if stats["narration"]
            else ""
        )
        + (
            f"\n其他 session 傳來的訊息 {stats['cross_session']} 則以 #N.k 標出：那是另一個 session 送來的要求，不是使用者本人輸入。"
            if stats["cross_session"]
            else ""
        )
        + (
            f"\n注意：包含 {stats['compact_without_original']} 段宿主壓縮摘要，摘要之前的原文不在這份紀錄中。"
            if stats["compact_without_original"]
            else ""
        )
        + (f"\n包含 {overlapping} 段宿主壓縮摘要；這份紀錄前面仍有原文，重疊時以原文為準。" if overlapping else "")
    )
    text = header + "\n" + "\n".join(lines)
    chunk = _page(text, offset, max_chars, max_bytes)
    end = offset + len(chunk)
    next_offset = end if end < len(text) else None
    return {
        "agent_tool": AGENT_TOOL,
        "session_id": path.stem,
        "title": title,
        "path": str(path),
        "turns": turn,
        "total_chars": len(text),
        "offset": offset,
        "next_offset": next_offset,
        "stats": stats,
        "text": chunk,
    }
