"""真實宿主驗收（2026-12-10）發現的問題之回歸測試：render 漏掉助手進度說明、反斜線被合併成控制字元。"""

import base64
import json
import os
from pathlib import Path

import pytest

from hands.cli import sessions
from hands.core import validate
from hands.errors import InvalidInput


def _write(config_dir: Path, project: Path, sid: str, entries: list[dict]) -> Path:
    directory = config_dir / "projects" / sessions.encode_project(project)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{sid}.jsonl"
    path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n", encoding="utf-8")
    return path


def _sig(marker: bytes) -> str:
    return base64.b64encode(b"\x12\x08" + marker + b"\x1a\x10opaque-signature").decode()


def _assistant(base: dict, message_id: str, block: dict, **extra) -> dict:
    return {"type": "assistant", **base, **extra, "message": {"id": message_id, "role": "assistant", "content": [block]}}


def test_render_shows_narration_without_shifting_turn_numbers(tmp_path):
    config_dir = Path(os.environ["CLAUDE_CONFIG_DIR"])
    project = tmp_path / "proj"
    project.mkdir()
    sid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    base = {"cwd": str(project), "timestamp": "2026-12-10T02:00:00Z"}
    narration_one = {"type": "thinking", "thinking": "NARRATION-ONE：Python 在 C:\\Python314", "signature": _sig(b"narration")}
    entries = [
        {"type": "user", **base, "message": {"role": "user", "content": "回報版本時附上完整路徑"}},
        # 宿主把進度說明改寫成摘要、存成思考區塊（條目帶 staysIfReplyIsCut）。
        _assistant(base, "m1", narration_one, staysIfReplyIsCut=True, thinkingDisplay="updates"),
        # 同一則訊息重複記錄的同一段說明只輸出一次。
        _assistant(base, "m1", narration_one),
        _assistant(base, "m1", {"type": "tool_use", "name": "Bash", "input": {"command": "python --version"}}),
        # 沒有條目標記，但簽章帶 narration 標記。
        _assistant(base, "m2", {"type": "thinking", "thinking": "NARRATION-TWO", "signature": _sig(b"narration")}),
        # 真正的思考：有文字、沒有進度說明標記 → 不輸出。
        _assistant(base, "m2", {"type": "thinking", "thinking": "REAL-THINKING-SECRET", "signature": _sig(b"reasoning")}),
        # 宿主省略內容的思考（空字串）→ 不輸出。
        _assistant(base, "m2", {"type": "thinking", "thinking": "", "signature": _sig(b"x")}, thinkingDisplay="updates"),
        _assistant(base, "m2", {"type": "text", "text": "完成。"}),
    ]
    _write(config_dir, project, sid, entries)

    result = sessions.render(sid, cwd=str(project))
    text = result["text"]
    assert result["stats"]["narration"] == 2 and result["turns"] == 3
    assert text.count("NARRATION-ONE") == 1 and "NARRATION-TWO" in text
    assert "REAL-THINKING-SECRET" not in text
    # 既有編號不變：#1 使用者 → #1.1 進度說明 → #2 助手（工具）→ #2.1 進度說明 → #3 助手（文字）。
    marks = ("#1 使用者", "#1.1 助手進度說明", "#2 助手", "#2.1 助手進度說明", "#3 助手")
    positions = [text.index(mark) for mark in marks]
    assert positions == sorted(positions)
    assert "改寫摘要" in text and "以 #N.k 標出" in text


def test_render_and_list_include_cross_session_messages(tmp_path):
    config_dir = Path(os.environ["CLAUDE_CONFIG_DIR"])
    project = tmp_path / "proj"
    project.mkdir()
    sid = "bbbbbbbb-cccc-dddd-eeee-ffffffffffff"
    base = {"cwd": str(project), "timestamp": "2026-12-10T03:00:00Z"}
    cross = (
        "Another Claude session sent a message:\n"
        '<cross-session-message from="local_dev" from-name="dev-session">\n'
        "第二輪：只沉澱 CROSS-BODY-7 這個習慣\n"
        "</cross-session-message>\n"
        "HOST-TRAILER-NOT-PART-OF-MESSAGE"
    )
    entries = [
        {"type": "user", **base, "message": {"role": "user", "content": "開始驗收"}},
        _assistant(base, "m1", {"type": "text", "text": "好的。"}),
        {"type": "queue-operation", "operation": "enqueue", **base, "content": cross},
        {"type": "user", **base, "isMeta": True, "userType": "external", "message": {"role": "user", "content": cross}},
        # 一般的 isMeta 訊息（例如宿主附加的指令輸出）仍略過。
        {"type": "user", **base, "isMeta": True, "message": {"role": "user", "content": "META-NOISE"}},
        _assistant(base, "m2", {"type": "text", "text": "收到。"}),
    ]
    _write(config_dir, project, sid, entries)

    result = sessions.render(sid, cwd=str(project))
    text = result["text"]
    assert result["stats"]["cross_session"] == 1 and result["turns"] == 3
    assert "#2.1 其他 session 傳來的訊息（來自 dev-session（local_dev））" in text
    assert "CROSS-BODY-7" in text and "HOST-TRAILER" not in text and "META-NOISE" not in text
    positions = [text.index(mark) for mark in ("#1 使用者", "#2 助手", "#2.1 其他 session", "#3 助手")]
    assert positions == sorted(positions)
    assert "不是使用者本人輸入" in text

    listed = {s["session_id"]: s for s in sessions.list_sessions(cwd=str(project))["items"]}
    assert listed[sid]["user_turns"] == 1 and listed[sid]["cross_session_messages"] == 1


def test_render_default_page_fits_the_bash_tool_output_limit(tmp_path):
    config_dir = Path(os.environ["CLAUDE_CONFIG_DIR"])
    project = tmp_path / "proj"
    project.mkdir()
    sid = "cccccccc-dddd-eeee-ffff-000000000000"
    base = {"cwd": str(project), "timestamp": "2026-12-10T04:00:00Z"}
    entries = [{"type": "user", **base, "message": {"role": "user", "content": f"第 {i} 則：" + "內容" * 400}} for i in range(60)]
    _write(config_dir, project, sid, entries)

    first = sessions.render(sid, cwd=str(project))
    assert len(first["text"]) <= 25000 and first["next_offset"] == 25000
    second = sessions.render(sid, cwd=str(project), offset=first["next_offset"])
    assert second["text"] and second["text"] != first["text"]


def _memory(**overrides) -> dict:
    data = {
        "title": "回報路徑",
        "summary": "回報版本時附上完整路徑",
        "keywords": ["路徑"],
        "kind": "preference",
        "content_md": "## 具體做法\n附上完整路徑",
        "applies_when": "回報版本資訊時",
        "basis": "user_directive",
    }
    data.update(overrides)
    return data


def test_control_characters_rejected_with_file_hint():
    # 宿主把 C:\\bin 的 \\b 合併成 \b，JSON 解析後變成退格字元。
    with pytest.raises(InvalidInput) as info:
        validate.memory_fields(_memory(content_md="執行檔在 C:\x08in\\app.exe"), partial=False)
    detail = info.value.details[0]
    assert detail["field"] == "content_md" and "U+0008" in detail["message"] and "--file" in detail["message"]


def test_tabs_and_newlines_are_still_allowed():
    out = validate.memory_fields(_memory(summary="第一行\n第二行", content_md="## 做法\n\tmake test\r\n"), partial=False)
    assert "\tmake test" in out["content_md"] and out["summary"] == "第一行\n第二行"


def test_control_characters_in_keywords_change_reason_and_sources():
    with pytest.raises(InvalidInput) as info:
        validate.memory_fields({"keywords": ["ok", "bad\x08word"]}, partial=True)
    assert info.value.details[0]["field"] == "keywords[1]"
    with pytest.raises(InvalidInput):
        validate.change_reason({"change_reason": "原因\x1b[31m"}, required=True)
    with pytest.raises(InvalidInput) as info:
        validate.sources([{"agent_tool": "claude-code", "session_id": "s1", "locator": "#1\x07"}], required=True)
    assert info.value.details[0]["field"] == "sources[0].locator"
