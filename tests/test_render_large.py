"""R18（2026-12-12 第一次定時執行發現）：超大對話紀錄逐頁讀取太慢。

render 依 fingerprint 快取轉換結果，翻頁不必重新解析整個紀錄檔；精簡讀法只列對話文字，#N 編號與完整讀法相同。
"""

import json
import os
import time
from pathlib import Path

from hands.cli import sessions

WHOLE = {"max_bytes": None, "max_chars": 10**6}


def _write(config_dir: Path, project: Path, sid: str, entries: list[dict]) -> Path:
    directory = config_dir / "projects" / sessions.encode_project(project)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{sid}.jsonl"
    path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n", encoding="utf-8")
    return path


def _append(path: Path, project: Path, content: str) -> None:
    entry = {"type": "user", "cwd": str(project), "timestamp": "2026-12-12T03:00:00Z", "message": {"role": "user", "content": content}}
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _session(tmp_path: Path) -> tuple[str, Path, Path]:
    config_dir = Path(os.environ["CLAUDE_CONFIG_DIR"])
    project = tmp_path / "proj"
    project.mkdir()
    base = {"cwd": str(project), "timestamp": "2026-12-12T02:00:00Z"}

    def assistant(message_id: str, *blocks: dict) -> dict:
        return {"type": "assistant", **base, "message": {"id": message_id, "role": "assistant", "content": list(blocks)}}

    entries = [
        {"type": "user", **base, "message": {"role": "user", "content": "請整理部署流程"}},  # #1
        assistant(  # #2：文字＋工具呼叫
            "a1",
            {"type": "text", "text": "先檢查環境。"},
            {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "git status"}},
        ),
        {"type": "user", **base, "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "TOOL-OUTPUT-SECRET"}]}},
        assistant("a2", {"type": "tool_use", "id": "t2", "name": "Read", "input": {"file_path": "deploy.md"}}),  # #3：只有工具呼叫
        assistant("a3", {"type": "text", "text": "結論：" + "長" * 2000}),  # #4：超過精簡讀法的上限
        {"type": "user", **base, "isCompactSummary": True, "message": {"role": "user", "content": "SUMMARY-BODY 與原文重疊的摘要"}},  # #5
        {"type": "user", **base, "message": {"role": "user", "content": "之後部署前先跑測試"}},  # #6
    ]
    sid = "12345678-aaaa-bbbb-cccc-000000000001"
    return sid, project, _write(config_dir, project, sid, entries)


def test_brief_render_keeps_turn_numbers_and_omits_tool_details(tmp_path):
    sid, project, _ = _session(tmp_path)
    full = sessions.render(sid, cwd=str(project), **WHOLE)
    brief = sessions.render(sid, cwd=str(project), brief=True, **WHOLE)
    f, b = full["text"], brief["text"]
    assert full["turns"] == brief["turns"] == 6 and brief["brief"] is True and full["brief"] is False
    # 完整讀法照舊：工具呼叫與結果、只有工具呼叫的訊息、重疊的摘要全文都在。
    assert "[工具 Bash] git status" in f and "TOOL-OUTPUT-SECRET" in f and "#3 助手" in f and "SUMMARY-BODY" in f
    assert full["stats"]["tool_results"] == 1 and full["stats"]["compact_omitted"] == 0
    # 精簡讀法：只列對話文字，#N 與完整讀法相同（#3 只有工具呼叫，不列出，所以跳號）。
    assert "#1 使用者" in b and "#2 助手" in b and "先檢查環境。" in b and "#6 使用者" in b and "之後部署前先跑測試" in b
    assert "[工具" not in b and "TOOL-OUTPUT-SECRET" not in b and "#3 助手" not in b
    assert "#4 助手" in b and "…（略" in b and "長" * 1600 not in b
    assert "SUMMARY-BODY" not in b and "#5 [宿主壓縮摘要：與原文重疊，精簡讀法只留編號]" in b
    assert "精簡讀法：只列對話文字。略過工具呼叫 2 次與工具結果 1 則；與原文重疊的壓縮摘要 1 段只留編號" in b
    assert brief["stats"]["compact_omitted"] == 1 and brief["total_chars"] < full["total_chars"]


def test_render_cache_reuses_the_conversion_until_the_session_file_changes(tmp_path, monkeypatch):
    sid, project, path = _session(tmp_path)
    cache_dir = tmp_path / "cache"
    calls: list[bool] = []
    real = sessions._convert
    monkeypatch.setattr(sessions, "_convert", lambda p, brief: calls.append(brief) or real(p, brief))

    whole = sessions.render(sid, cwd=str(project), **WHOLE)["text"]
    pages, offset = [], 0
    while offset is not None:
        page = sessions.render(sid, cwd=str(project), offset=offset, max_chars=40, cache_dir=cache_dir)
        pages.append(page["text"])
        offset = page["next_offset"]
    # 快取的結果與直接轉換相同；翻了很多頁，但只轉換一次（加上一開始不用快取的那次）。
    assert "".join(pages) == whole and len(pages) > 5 and calls == [False, False]
    assert (cache_dir / f"{sid}.full.json").exists()

    # 精簡讀法有自己的快取。
    sessions.render(sid, cwd=str(project), brief=True, cache_dir=cache_dir)
    sessions.render(sid, cwd=str(project), brief=True, offset=10, cache_dir=cache_dir)
    assert calls.count(True) == 1

    # 紀錄檔有變動時，從 offset 0 讀就重新轉換，讀得到新內容。
    _append(path, project, "NEW-MESSAGE")
    again = sessions.render(sid, cwd=str(project), cache_dir=cache_dir, **WHOLE)
    assert "NEW-MESSAGE" in again["text"] and calls.count(False) == 3 and again["grown"] is False


def test_render_cache_falls_back_when_the_cache_is_damaged_or_unwritable(tmp_path):
    sid, project, _ = _session(tmp_path)
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    damaged = cache_dir / f"{sid}.full.json"
    damaged.write_text("{not json", encoding="utf-8")
    result = sessions.render(sid, cwd=str(project), cache_dir=cache_dir, **WHOLE)
    assert "#6 使用者" in result["text"] and json.loads(damaged.read_text(encoding="utf-8"))["turns"] == 6

    # JSON 讀得到、但欄位型別不對（同一版）：當成沒有快取，重新轉換，翻頁也一樣。
    good = json.loads(damaged.read_text(encoding="utf-8"))
    for field, bad in (("size", "abc"), ("converted", None), ("stats", []), ("turns", "6")):
        damaged.write_text(json.dumps(good | {field: bad}, ensure_ascii=False), encoding="utf-8")
        for offset in (0, 5):
            again = sessions.render(sid, cwd=str(project), offset=offset, cache_dir=cache_dir, **WHOLE)
            assert again["turns"] == 6 and again["grown"] is False, (field, offset)
        assert type(json.loads(damaged.read_text(encoding="utf-8"))[field]) is type(good[field])  # 已重寫成有效的快取

    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")  # 快取目錄的上層是檔案：建不了目錄
    result = sessions.render(sid, cwd=str(project), cache_dir=blocker / "cache", **WHOLE)
    assert result["turns"] == 6 and "#6 使用者" in result["text"]


def test_render_cache_prunes_files_unused_for_three_days(tmp_path):
    sid, project, _ = _session(tmp_path)
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    stale = time.time() - sessions.CACHE_MAX_AGE - 60
    old = cache_dir / "old-session.full.json"
    leftover = cache_dir / "other.full.json.999.tmp"
    for item in (old, leftover):
        item.write_text("{}", encoding="utf-8")
        os.utime(item, (stale, stale))
    sessions.render(sid, cwd=str(project), cache_dir=cache_dir)
    assert not old.exists() and not leftover.exists() and (cache_dir / f"{sid}.full.json").exists()


def test_cli_render_caches_under_hands_home_and_supports_brief(tmp_path, capsys):
    from hands.cli import main as cli

    sid, project, _ = _session(tmp_path)
    home = tmp_path / "home"
    code = cli.main(["--home", str(home), "sessions", "render", sid, "--cwd", str(project), "--brief"])
    out = capsys.readouterr().out
    assert code == 0 and "精簡讀法：只列對話文字" in out and "TOOL-OUTPUT-SECRET" not in out and "#6 使用者" in out
    assert (home / "tmp" / "render-cache" / f"{sid}.brief.json").exists()


def test_paging_a_growing_session_reuses_one_conversion(tmp_path, monkeypatch):
    """進行中的 session 一直在寫入：繼續翻頁沿用同一份轉換，不必每頁重新解析，頁碼也不位移。"""
    sid, project, path = _session(tmp_path)
    cache_dir = tmp_path / "cache"
    calls: list[bool] = []
    real = sessions._convert
    monkeypatch.setattr(sessions, "_convert", lambda p, brief: calls.append(brief) or real(p, brief))

    first = sessions.render(sid, cwd=str(project), max_chars=40, cache_dir=cache_dir)
    _append(path, project, "NEW-MESSAGE")
    second = sessions.render(sid, cwd=str(project), offset=first["next_offset"], max_chars=40, cache_dir=cache_dir)
    assert calls == [False] and first["grown"] is False and second["grown"] is True
    assert second["total_chars"] == first["total_chars"] and second["converted_at"] == first["converted_at"]

    # 從 offset 0 重新讀：重新轉換，讀得到新內容。
    fresh = sessions.render(sid, cwd=str(project), cache_dir=cache_dir, **WHOLE)
    assert calls == [False, False] and fresh["grown"] is False and "NEW-MESSAGE" in fresh["text"]

    # 轉換已超過 SNAPSHOT_MAX_AGE：繼續翻頁也重新轉換。
    cache_file = cache_dir / f"{sid}.full.json"
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    data["converted"] -= sessions.SNAPSHOT_MAX_AGE + 60
    cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    _append(path, project, "LATER-MESSAGE")
    late = sessions.render(sid, cwd=str(project), offset=10, cache_dir=cache_dir, **WHOLE)
    assert calls == [False, False, False] and late["grown"] is False and "LATER-MESSAGE" in late["text"]

    # 紀錄檔變小（被換掉）：繼續翻頁也重新轉換。
    short_entry = {"type": "user", "cwd": str(project), "message": {"role": "user", "content": "SHORT"}}
    _write(Path(os.environ["CLAUDE_CONFIG_DIR"]), project, sid, [short_entry])
    short = sessions.render(sid, cwd=str(project), offset=5, cache_dir=cache_dir, **WHOLE)
    assert calls == [False, False, False, False] and short["turns"] == 1


def test_cli_footer_says_when_the_session_grew_after_conversion(tmp_path, capsys):
    from hands.cli import main as cli

    sid, project, path = _session(tmp_path)
    home = tmp_path / "home"
    args = ["--home", str(home), "sessions", "render", sid, "--cwd", str(project), "--max-chars", "40"]
    assert cli.main(args) == 0
    footer = capsys.readouterr().out.rstrip().splitlines()[-1]
    assert "之後紀錄檔仍有新增" not in footer and footer.endswith("使用 --offset 40 繼續）")

    _append(path, project, "NEW-MESSAGE")
    assert cli.main(args + ["--offset", "40"]) == 0
    footer = capsys.readouterr().out.rstrip().splitlines()[-1]
    assert "之後紀錄檔仍有新增，要讀新內容請從 --offset 0 重新開始" in footer and footer.endswith("使用 --offset 80 繼續）")

    # 讀到這份轉換的結尾時也提醒。
    total = sessions.render(sid, cwd=str(project), offset=1, cache_dir=home / "tmp" / "render-cache")["total_chars"]
    assert cli.main(args + ["--offset", str(total - 5)]) == 0
    last = capsys.readouterr().out.rstrip().splitlines()[-1]
    assert last.startswith("…（已讀到這份轉換的結尾") and "之後紀錄檔仍有新增" in last
