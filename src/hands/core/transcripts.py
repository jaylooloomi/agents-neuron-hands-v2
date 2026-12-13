"""Claude Code 對話紀錄的共用讀法（0.3.3，E64）。

紀錄檔在 <CLAUDE_CONFIG_DIR>/projects/<編碼的專案路徑>/<session_id>.jsonl，一行一個 JSON 條目，只往後加。
`hands sessions`（CLI）與服務（已沉澱的對話、批次沉澱的略過規則）都從這裡讀，「使用者訊息」只有一個定義。

新訊息：沉澱點之後，使用者本人的訊息與其他 session 傳來的訊息。宿主自己寫的紀錄（cost-state、custom-title、
attachment 等）、助手訊息與工具結果都不算。沉澱點由 fingerprint（「大小-修改時間 ns」）取得：
- 位置：當時的檔案大小。從這裡往後讀，讀到的就是沉澱之後新增的內容。
- 時間：沒有位置，或檔案比位置還小（被改寫）時，從頭讀，只數時間晚於沉澱點的訊息。

只讀取，不修改宿主檔案。紀錄格式屬於宿主內部格式（R6），無法辨識的行略過。
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from ..paths import claude_config_dir

AGENT_TOOL = "claude-code"
SESSION_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
_FINGERPRINT_RE = re.compile(r"(\d{1,15})-(\d{1,25})")
PROJECT_SCAN_LINES = 200  # 找專案資料夾時最多讀幾行
SCAN_CACHE_MAX = 1024  # 新訊息的快取最多幾筆，滿了就清空


def projects_root() -> Path:
    return claude_config_dir() / "projects"


def encode_project(path: str | os.PathLike) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(Path(path).resolve()))


def entries(path: Path) -> Iterator[dict[str, Any]]:
    """逐行讀出 JSON 條目；空行、無法解析或不是物件的行略過。"""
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


def text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text")
    return ""


_CROSS_SESSION = re.compile(r"<cross-session-message\b([^>]*)>(.*?)(?:</cross-session-message>|\Z)", re.S)
_ATTRIBUTE = re.compile(r'([\w-]+)="([^"]*)"')


def cross_session(entry: dict[str, Any]) -> tuple[str, str] | None:
    """其他 session 傳來的訊息：宿主把它存成 isMeta 的 user 訊息，內文包在 <cross-session-message> 裡。

    回傳（來源 session, 內文）；不是這類訊息時回傳 None。
    """
    if entry.get("type") != "user" or not entry.get("isMeta"):
        return None
    found = _CROSS_SESSION.search(text_of((entry.get("message") or {}).get("content")))
    if not found:
        return None
    attributes = dict(_ATTRIBUTE.findall(found.group(1)))
    name, session = attributes.get("from-name"), attributes.get("from")
    source = f"{name}（{session}）" if name and session else name or session or "來源不明"
    return source, found.group(2).strip()


def user_text(entry: dict[str, Any]) -> str | None:
    """使用者本人輸入的訊息文字；不是時回傳 None。

    排除 sidechain（subagent 內部）、isMeta（宿主附加）、壓縮摘要、只有工具結果的條目，以及空白或以 < 開頭的內容
    （指令與宿主標記）。`sessions list` 的使用者輪數與新訊息都用這個定義。
    """
    if entry.get("type") != "user" or entry.get("isSidechain") or entry.get("isMeta") or entry.get("isCompactSummary"):
        return None
    text = text_of((entry.get("message") or {}).get("content")).strip()
    if not text or text.startswith("<"):
        return None
    return text


def is_user_message(entry: dict[str, Any]) -> bool:
    return user_text(entry) is not None


def counts_as_new(entry: dict[str, Any]) -> bool:
    """算不算新訊息：使用者本人的訊息，或其他 session 傳來的訊息（subagent 內部的不算）。"""
    if entry.get("type") != "user" or entry.get("isSidechain"):
        return False
    return cross_session(entry) is not None or user_text(entry) is not None


# ---------------------------------------------------------------------- 時間與沉澱點


def parse_time(value: Any) -> datetime | None:
    """ISO 時間（可以有 Z）；沒有時區的當成 UTC。無法解析時回傳 None。"""
    if not isinstance(value, str) or not value:
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def iso(moment: datetime) -> str:
    """UTC ISO 時間，到毫秒，以 Z 結尾（與 utcnow_iso 相同）。"""
    return moment.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def iso_from_ns(ns: int) -> str:
    seconds, rest = divmod(ns, 1_000_000_000)
    return iso(datetime.fromtimestamp(seconds, tz=timezone.utc) + timedelta(microseconds=rest // 1000))


@dataclass(frozen=True)
class Marker:
    """沉澱點。offset：當時的檔案大小，從這裡往後讀；since：當時的時間（UTC ISO，到毫秒）。"""

    offset: int | None
    since: str | None


def parse_fingerprint(value: Any) -> tuple[int, int] | None:
    """fingerprint「<大小>-<修改時間 ns>」（與 `sessions list` 相同）拆成兩個整數；格式不對時回傳 None。"""
    if not isinstance(value, str):
        return None
    found = _FINGERPRINT_RE.fullmatch(value)
    return (int(found.group(1)), int(found.group(2))) if found else None


def fingerprint_of(path: Path) -> str:
    stat = path.stat()
    return f"{stat.st_size}-{stat.st_mtime_ns}"


def marker(fingerprint: Any, fallback_time: str | None = None) -> Marker:
    """由 fingerprint 取得沉澱點；沒有 fingerprint 或格式不對時，只有時間（fallback_time，通常是處理時間）。"""
    parsed = parse_fingerprint(fingerprint)
    if parsed is None:
        return Marker(None, fallback_time or None)
    try:
        since = iso_from_ns(parsed[1])
    except (OverflowError, OSError, ValueError):
        since = fallback_time or None
    return Marker(parsed[0], since)


# ---------------------------------------------------------------------- 找紀錄檔


def valid_session_id(value: Any) -> bool:
    """一般格式的 session ID：英數字開頭，只有英數字、底線與連字號，最多 128 字。不能有路徑字元。"""
    return isinstance(value, str) and SESSION_ID_RE.fullmatch(value) is not None


def _project_dirs() -> list[Path]:
    try:
        return sorted(p for p in projects_root().iterdir() if p.is_dir())
    except OSError:
        return []


def session_index() -> dict[str, Path]:
    """各專案資料夾裡的紀錄檔：session ID → 路徑。同一個 ID 在多個資料夾時，取資料夾名稱排序的第一個。"""
    index: dict[str, Path] = {}
    for directory in _project_dirs():
        try:
            for path in directory.glob("*.jsonl"):
                index.setdefault(path.stem, path)
        except OSError:
            continue
    return index


def locate(agent_tool: str, session_id: str, index: dict[str, Path] | None = None) -> Path | None:
    """找一段對話的紀錄檔。不是 Claude Code 的對話、ID 不是一般格式或找不到時，回傳 None。"""
    if agent_tool != AGENT_TOOL or not valid_session_id(session_id):
        return None
    if index is not None:
        return index.get(session_id)
    for directory in _project_dirs():
        candidate = directory / f"{session_id}.jsonl"
        if candidate.is_file():
            return candidate
    return None


def project_dir(path: Path, max_lines: int = PROJECT_SCAN_LINES) -> str | None:
    """對話的專案資料夾：前面幾行裡第一個 cwd。讀不到或沒有時回傳 None。"""
    try:
        with open(path, "rb") as handle:
            for number, raw in enumerate(handle):
                if number >= max_lines:
                    break
                if b'"cwd"' not in raw:
                    continue
                entry = _parse(raw)
                if entry is not None and isinstance(entry.get("cwd"), str) and entry["cwd"]:
                    return entry["cwd"]
    except OSError:
        return None
    return None


# ---------------------------------------------------------------------- 新訊息


@dataclass
class _Scan:
    basis: str  # offset 或 time
    position: int  # 已經讀過的位置（完整的行）
    size: int
    mtime_ns: int
    count: int
    last: datetime | None


_scans: dict[tuple[str, int | None, str | None], _Scan] = {}
_scans_lock = threading.Lock()


def new_messages(path: Path, mark: Marker) -> dict[str, Any]:
    """數沉澱點之後的新訊息：{"count", "last_at", "basis"}。

    basis 是 offset（依位置）、time（依時間）或 unknown（沒有位置也沒有時間，count 是 None）。
    紀錄檔只往後加：同一個沉澱點再查時，從上次讀到的位置接著讀，很大、還在寫入的紀錄檔也不必每次從頭讀；
    檔案比上次讀到的位置還小（被改寫）時，從頭重算。讀不到檔案時丟出 OSError。
    """
    stat = path.stat()
    key = (str(path), mark.offset, mark.since)
    with _scans_lock:
        cached = _scans.get(key)
    if cached is not None and cached.size == stat.st_size and cached.mtime_ns == stat.st_mtime_ns:
        return _result(cached)
    if cached is None or stat.st_size < cached.position:
        scan = _start(mark, stat.st_size)
        if scan is None:
            return {"count": None, "last_at": None, "basis": "unknown"}
    else:
        scan = dataclasses.replace(cached)
    after = parse_time(mark.since) if scan.basis == "time" else None
    scan.position, scan.count, scan.last = _count(path, scan.position, after, scan.count, scan.last)
    scan.size, scan.mtime_ns = stat.st_size, stat.st_mtime_ns
    with _scans_lock:
        if len(_scans) >= SCAN_CACHE_MAX and key not in _scans:
            _scans.clear()
        _scans[key] = scan
    return _result(scan)


def _start(mark: Marker, size: int) -> _Scan | None:
    if mark.offset is not None and 0 <= mark.offset <= size:
        return _Scan("offset", mark.offset, -1, -1, 0, None)
    if parse_time(mark.since) is not None:
        return _Scan("time", 0, -1, -1, 0, None)
    return None


def _parse(raw: bytes) -> dict[str, Any] | None:
    try:
        entry = json.loads(raw)
    except ValueError:
        return None
    return entry if isinstance(entry, dict) else None


def _count(
    path: Path, position: int, after: datetime | None, count: int, last: datetime | None
) -> tuple[int, int, datetime | None]:
    """從 position 讀到檔案結尾，累加新訊息。after 有值時只數時間晚於它的訊息。回傳（讀到的位置, 數量, 最後一則的時間）。"""
    with open(path, "rb") as handle:
        handle.seek(position)
        for raw in handle:
            if raw.endswith(b"\n"):
                entry = _parse(raw) if b'"user"' in raw else None
            else:
                # 最後一行沒有換行：能解析就是完整的一行；不能解析就是還在寫入，下次從這行的開頭再讀。
                entry = _parse(raw)
                if entry is None:
                    break
            position += len(raw)
            if entry is None or not counts_as_new(entry):
                continue
            when = parse_time(entry.get("timestamp"))
            if after is not None and (when is None or when <= after):
                continue
            count += 1
            if when is not None and (last is None or when > last):
                last = when
    return position, count, last


def _result(scan: _Scan) -> dict[str, Any]:
    return {"count": scan.count, "last_at": iso(scan.last) if scan.last else None, "basis": scan.basis}
