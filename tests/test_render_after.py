"""0.3.3（E64）：sessions render --after：只讀上次沉澱之後的訊息。

#N 編號不變；前文可以用 --offset 0 讀。內容是虛構的示意對話。
"""

import json

import pytest

from hands.cli import main as cli
from hands.cli import sessions
from hands.errors import InvalidInput
from helpers import assistant_entry, user_entry, write_transcript

SID = "cccccccc-0000-0000-0000-000000000001"
WHOLE = {"max_bytes": None, "max_chars": 10**6}
TIMES = [f"2026-12-10T01:{minute:02d}:00.500Z" for minute in range(6)]


def _session(tmp_path) -> None:
    write_transcript(
        tmp_path / "proj",
        SID,
        [
            user_entry("第一則", TIMES[0]),  # #1
            assistant_entry("回覆一", TIMES[1]),  # #2
            user_entry("第二則", TIMES[2]),  # #3
            assistant_entry("回覆二", TIMES[3]),  # #4
            user_entry("第三則", TIMES[4]),  # #5
            assistant_entry("回覆三", TIMES[5]),  # #6
        ],
    )


def test_render_after_starts_at_the_first_newer_message(tmp_path):
    _session(tmp_path)
    cache = tmp_path / "cache"
    page = sessions.render(SID, after=TIMES[2], cache_dir=cache, **WHOLE)
    assert page["after_found"] is True and page["offset"] == page["after_offset"] > 0
    assert page["text"].startswith("\n#4 助手") and "#3 使用者" not in page["text"] and "#6 助手" in page["text"]
    whole = sessions.render(SID, cache_dir=cache, **WHOLE)
    assert whole["after_found"] is None and whole["text"][page["offset"] :] == page["text"]


def test_render_after_compares_milliseconds(tmp_path):
    _session(tmp_path)
    page = sessions.render(SID, after="2026-12-10T01:02:00.400Z", **WHOLE)
    assert page["text"].startswith("\n#3 使用者")


def test_render_after_with_nothing_newer(tmp_path):
    _session(tmp_path)
    page = sessions.render(SID, after="2026-12-11T00:00:00Z", **WHOLE)
    assert page["after_found"] is False and page["after_offset"] is None
    assert page["text"] == "" and page["next_offset"] is None


def test_render_after_pages_normally(tmp_path):
    _session(tmp_path)
    cache = tmp_path / "cache"
    first = sessions.render(SID, after=TIMES[0], max_chars=12, max_bytes=None, cache_dir=cache)
    assert first["text"].startswith("\n#2 助手") and first["next_offset"] == first["offset"] + 12
    second = sessions.render(SID, after=TIMES[0], offset=first["next_offset"], max_chars=12, max_bytes=None, cache_dir=cache)
    assert second["offset"] == first["next_offset"] and second["after_found"] is None


def test_render_after_brief_keeps_numbering(tmp_path):
    _session(tmp_path)
    page = sessions.render(SID, after=TIMES[2], brief=True, **WHOLE)
    assert page["text"].startswith("\n#4 助手")


def test_render_after_rejects_bad_time(tmp_path):
    _session(tmp_path)
    with pytest.raises(InvalidInput):
        sessions.render(SID, after="昨天", **WHOLE)


def test_old_cache_without_marks_is_converted_again(tmp_path):
    _session(tmp_path)
    cache = tmp_path / "cache"
    sessions.render(SID, cache_dir=cache, **WHOLE)
    cache_file = next(cache.glob("*.full.json"))
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    assert sessions.RENDER_FORMAT == 2 and isinstance(data["marks"], list) and len(data["marks"]) == 6
    del data["marks"]
    cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    page = sessions.render(SID, after=TIMES[2], cache_dir=cache, **WHOLE)
    assert page["text"].startswith("\n#4 助手")
    assert "marks" in json.loads(cache_file.read_text(encoding="utf-8"))


def test_cli_render_after_notes(tmp_path, capsys):
    _session(tmp_path)
    home = str(tmp_path / "home")
    assert cli.main(["--home", home, "sessions", "render", SID, "--after", TIMES[2]]) == 0
    out = capsys.readouterr().out
    assert f"（從 {TIMES[2]} 之後的第一則訊息開始" in out and "--offset 0" in out
    assert "#4 助手" in out and "#3 使用者" not in out
    assert cli.main(["--home", home, "sessions", "render", SID, "--after", "2026-12-11T00:00:00Z"]) == 0
    assert "（2026-12-11T00:00:00Z 之後沒有新的訊息）" in capsys.readouterr().out
