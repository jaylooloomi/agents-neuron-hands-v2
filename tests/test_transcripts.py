"""0.3.3（E64）：對話紀錄的共用讀法與新訊息的數法（core/transcripts.py）。

內容都是虛構的示意對話，寫在 conftest 隔離的 CLAUDE_CONFIG_DIR。
"""

import json
from pathlib import Path

import pytest

from hands.core import transcripts
from hands.core.transcripts import Marker

SID = "11111111-2222-3333-4444-555555555555"
T1 = "2026-12-10T01:00:00Z"
T2 = "2026-12-10T01:00:05Z"
T3 = "2026-12-10T01:10:00Z"


def _write(project: Path, sid: str, entries: list[dict], *, spaced: bool = False) -> Path:
    directory = transcripts.projects_root() / transcripts.encode_project(project)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{sid}.jsonl"
    separators = (", ", ": ") if spaced else (",", ":")
    path.write_text(
        "".join(json.dumps(e, ensure_ascii=False, separators=separators) + "\n" for e in entries), encoding="utf-8"
    )
    return path


def _line(entry: dict) -> str:
    return json.dumps(entry, ensure_ascii=False, separators=(",", ":"))


def _append(path: Path, entries: list[dict]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for entry in entries:
            handle.write(_line(entry) + "\n")


def user(content, at=T1, **extra) -> dict:
    return {"type": "user", "timestamp": at, "message": {"role": "user", "content": content}, **extra}


def assistant(text: str, at: str = T2) -> dict:
    return {"type": "assistant", "timestamp": at, "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def cross(text: str, at: str = T3, **extra) -> dict:
    body = f'<cross-session-message from="abc" from-name="另一段">{text}</cross-session-message>'
    return {"type": "user", "isMeta": True, "timestamp": at, "message": {"role": "user", "content": body}, **extra}


HOST = [  # 宿主自己寫的紀錄：不是新訊息
    {"type": "cost-state", "costUSD": 1.2},
    {"type": "custom-title", "customTitle": "示意標題", "sessionId": SID},
    {"type": "last-prompt", "lastPrompt": "示意"},
    {"type": "attachment", "attachment": {"type": "tools-used"}},
]


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        (user("以後部署前先跑測試"), True),
        (user([{"type": "text", "text": "清單形式的訊息"}]), True),
        (user("   "), False),
        (user("<command-name>/clear</command-name>"), False),
        (user("宿主附加的內容", isMeta=True), False),
        (user("壓縮摘要", isCompactSummary=True), False),
        (user("subagent 內部的訊息", isSidechain=True), False),
        (user([{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]), False),
        (assistant("好的"), False),
        ({"type": "user", "timestamp": T1, "message": None}, False),
    ],
)
def test_user_message_rule(entry, expected):
    assert transcripts.is_user_message(entry) is expected


def test_counts_as_new():
    assert transcripts.counts_as_new(user("新的要求"))
    assert transcripts.counts_as_new(cross("另一段送來的要求"))
    assert not transcripts.counts_as_new(cross("subagent 裡的", isSidechain=True))
    assert not transcripts.counts_as_new(assistant("回覆"))
    for entry in HOST:
        assert not transcripts.counts_as_new(entry)


def test_new_messages_after_offset(tmp_path):
    path = _write(tmp_path / "proj", SID, [user("第一則"), assistant("好"), user("第二則", T3)])
    mark = transcripts.marker(transcripts.fingerprint_of(path), None)
    assert mark.offset == path.stat().st_size
    assert transcripts.new_messages(path, mark) == {"count": 0, "last_at": None, "basis": "offset"}

    _append(path, HOST + [assistant("宿主之後補寫的助手訊息")])
    assert transcripts.new_messages(path, mark)["count"] == 0

    _append(path, [user("第三則", "2026-12-10T02:00:00Z"), assistant("收到"), cross("請幫忙", "2026-12-10T02:05:00.250Z")])
    assert transcripts.new_messages(path, mark) == {"count": 2, "last_at": "2026-12-10T02:05:00.250Z", "basis": "offset"}


def test_new_messages_reads_spaced_json(tmp_path):
    path = _write(tmp_path / "proj", SID, [user("一"), assistant("二"), user("三", T3)], spaced=True)
    assert transcripts.new_messages(path, Marker(0, None))["count"] == 2


def test_new_messages_waits_for_a_partial_line(tmp_path):
    path = _write(tmp_path / "proj", SID, [user("一")])
    mark = Marker(path.stat().st_size, None)
    line = _line(user("寫到一半的訊息", "2026-12-10T04:00:00Z"))
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line[:30])
    assert transcripts.new_messages(path, mark)["count"] == 0
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line[30:] + "\n")
    assert transcripts.new_messages(path, mark) == {"count": 1, "last_at": "2026-12-10T04:00:00.000Z", "basis": "offset"}


def test_new_messages_counts_a_last_line_without_newline(tmp_path):
    path = _write(tmp_path / "proj", SID, [user("一")])
    mark = Marker(path.stat().st_size, None)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(_line(user("最後一行沒有換行", T3)))
    assert transcripts.new_messages(path, mark)["count"] == 1
    _append(path, [user("下一則", "2026-12-10T05:00:00Z")])
    assert transcripts.new_messages(path, mark)["count"] == 2


def test_new_messages_falls_back_to_time(tmp_path):
    path = _write(tmp_path / "proj", SID, [user("之前", T1), user("之後", "2026-12-10T03:00:00Z"), user("沒有時間", None)])
    since = "2026-12-10T02:00:00.000Z"
    expected = {"count": 1, "last_at": "2026-12-10T03:00:00.000Z", "basis": "time"}
    assert transcripts.new_messages(path, Marker(None, since)) == expected
    # 檔案比沉澱點的位置還小（被改寫）：改用時間
    assert transcripts.new_messages(path, Marker(path.stat().st_size + 1000, since)) == expected


def test_new_messages_recounts_after_a_rewrite(tmp_path):
    path = _write(tmp_path / "proj", SID, [user("一", T1), user("二", T3), user("三", "2026-12-10T03:00:00Z")])
    mark = Marker(0, "2026-12-10T01:05:00.000Z")
    assert transcripts.new_messages(path, mark)["count"] == 3
    _write(tmp_path / "proj", SID, [user("改寫後只剩一則", "2026-12-10T03:00:00Z")])
    assert transcripts.new_messages(path, mark) == {"count": 1, "last_at": "2026-12-10T03:00:00.000Z", "basis": "offset"}


def test_new_messages_unknown_without_a_marker(tmp_path):
    path = _write(tmp_path / "proj", SID, [user("一")])
    unknown = {"count": None, "last_at": None, "basis": "unknown"}
    assert transcripts.new_messages(path, Marker(None, None)) == unknown
    assert transcripts.new_messages(path, Marker(path.stat().st_size + 1, None)) == unknown
    with pytest.raises(OSError):
        transcripts.new_messages(tmp_path / "missing.jsonl", Marker(0, None))


def test_marker_from_fingerprint():
    assert transcripts.marker("123-1765603531123000000", "2026-01-01T00:00:00.000Z") == Marker(
        123, "2025-12-13T05:25:31.123Z"
    )
    assert transcripts.marker("123-99999999999999999999999", "2026-01-01T00:00:00.000Z") == Marker(
        123, "2026-01-01T00:00:00.000Z"
    )
    assert transcripts.marker("abc", "2026-01-01T00:00:00.000Z") == Marker(None, "2026-01-01T00:00:00.000Z")
    assert transcripts.marker("123-456\n", None) == Marker(None, None)
    assert transcripts.marker(None, None) == Marker(None, None)


def test_fingerprint_of_matches_sessions_list(tmp_path):
    path = _write(tmp_path / "proj", SID, [user("一")])
    stat = path.stat()
    assert transcripts.fingerprint_of(path) == f"{stat.st_size}-{stat.st_mtime_ns}"
    assert transcripts.parse_fingerprint(transcripts.fingerprint_of(path)) == (stat.st_size, stat.st_mtime_ns)


@pytest.mark.parametrize(
    ("value", "ok"),
    [
        (SID, True),
        ("abc_DEF-123", True),
        ("x" * 128, True),
        ("x" * 129, False),
        ("../x", False),
        ("a/b", False),
        ("a\\b", False),
        ("a.b", False),
        ("-abc", False),
        ("abc\n", False),
        ("", False),
        (None, False),
        (123, False),
    ],
)
def test_valid_session_id(value, ok):
    assert transcripts.valid_session_id(value) is ok


def test_locate_and_index(tmp_path):
    assert transcripts.session_index() == {}
    assert transcripts.locate("claude-code", SID) is None
    path = _write(tmp_path / "proj-a", SID, [user("一")])
    other = _write(tmp_path / "proj-b", "22222222-aaaa", [user("二")])
    index = transcripts.session_index()
    assert index == {SID: path, "22222222-aaaa": other}
    assert transcripts.locate("claude-code", SID) == path
    assert transcripts.locate("claude-code", "22222222-aaaa", index) == other
    assert transcripts.locate("codex", SID) is None
    assert transcripts.locate("claude-code", "../proj-a") is None
    assert transcripts.locate("claude-code", "33333333") is None


def test_project_dir(tmp_path):
    project = tmp_path / "work"
    path = _write(project, SID, [HOST[1], user("一", cwd=str(project))])
    assert transcripts.project_dir(path) == str(project)
    assert transcripts.project_dir(_write(project, "no-cwd", [user("一")])) is None
    assert transcripts.project_dir(tmp_path / "missing.jsonl") is None
