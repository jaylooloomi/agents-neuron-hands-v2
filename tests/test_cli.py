"""管理 CLI：call（stdin／file UTF-8）、service ensure／stop、並行啟動只有一個服務、status、sessions。"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from hands.cli import main as cli
from hands.cli import service, sessions
from hands.config import default_config, write_config
from hands.paths import HomeLayout
from hands.storage import schema
from helpers import memory


@pytest.fixture
def home(tmp_path):
    layout = HomeLayout(tmp_path / "cli-home")
    layout.ensure_dirs()
    schema.initialize(layout.db_path)
    config = default_config()
    config["service"]["port"] = 0
    config["sync"]["enabled"] = False
    write_config(layout, config)
    yield layout
    service.stop(layout, force=True)


def run_cli(capsys, *argv, stdin: bytes | None = None, monkeypatch=None):
    if stdin is not None:
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(stdin), encoding="utf-8"))
    code = cli.main(list(argv))
    out = capsys.readouterr().out
    return code, out


def test_call_with_stdin_utf8_and_errors(home, capsys, monkeypatch):
    payload = json.dumps(memory(), ensure_ascii=False).encode("utf-8")
    code, out = run_cli(capsys, "--home", str(home.root), "call", "POST", "/v1/memories", "--stdin", stdin=payload, monkeypatch=monkeypatch)
    body = json.loads(out)
    assert code == 0 and body["result"] == "created"
    query = json.dumps({"query": "碼頁亂碼"}, ensure_ascii=False).encode("utf-8")
    code, out = run_cli(capsys, "--home", str(home.root), "call", "POST", "/v1/find", "--stdin", stdin=query, monkeypatch=monkeypatch)
    assert code == 0 and json.loads(out)["items"][0]["id"] == body["id"]
    code, out = run_cli(capsys, "--home", str(home.root), "call", "POST", "/v1/memories", "--data", '{"title": "x"}')
    assert code == 1 and json.loads(out)["error"]["code"] == "invalid_input"
    code, out = run_cli(capsys, "--home", str(home.root), "call", "GET", "/v1/find", "--param", "q=亂碼", "--param", "limit=1")
    assert code == 0 and json.loads(out)["limit"] == 1


def test_call_rejects_non_utf8_and_bad_json(home, capsys, tmp_path):
    big5 = tmp_path / "big5.json"
    big5.write_bytes('{"query": "亂碼"}'.encode("cp950"))
    code, out = run_cli(capsys, "--home", str(home.root), "call", "POST", "/v1/find", "--file", str(big5))
    assert code == 1 and "UTF-8" in json.loads(out)["error"]["message"]
    bad = tmp_path / "bad.json"
    bad.write_text("{oops", encoding="utf-8")
    code, out = run_cli(capsys, "--home", str(home.root), "call", "POST", "/v1/find", "--file", str(bad))
    assert code == 1 and json.loads(out)["error"]["code"] == "invalid_input"


def test_service_commands_and_status(home, capsys):
    code, out = run_cli(capsys, "--home", str(home.root), "--json", "service", "ensure")
    first = json.loads(out)
    assert code == 0 and first["state"] == "started" and "token" not in first
    code, out = run_cli(capsys, "--home", str(home.root), "--json", "service", "ensure")
    assert json.loads(out)["state"] == "reused" and json.loads(out)["pid"] == first["pid"]
    code, out = run_cli(capsys, "--home", str(home.root), "--json", "status")
    status = json.loads(out)
    assert status["service"]["running"] is True and status["database"]["ok"] is True
    code, out = run_cli(capsys, "--home", str(home.root), "--json", "service", "stop")
    assert json.loads(out)["stopped"] is True and not service.pid_alive(first["pid"])
    code, out = run_cli(capsys, "--home", str(home.root), "--json", "service", "status")
    assert json.loads(out)["running"] is False


def test_concurrent_cli_starts_only_one_service(home):
    env = os.environ.copy()
    procs = [
        subprocess.Popen(
            [sys.executable, "-m", "hands", "--home", str(home.root), "--json", "service", "ensure"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        for _ in range(4)
    ]
    results = []
    for proc in procs:
        out, err = proc.communicate(timeout=90)
        assert proc.returncode == 0, err.decode("utf-8", "replace")
        results.append(json.loads(out.decode("utf-8")))
    pids = {r["pid"] for r in results}
    states = sorted(r["state"] for r in results)
    assert len(pids) == 1 and states.count("started") == 1 and states.count("reused") == 3


def test_version_mismatch_restarts_service(home, monkeypatch):
    info = service.ensure(home, default_config() | {"service": {"port": 0, "start_timeout_seconds": 20}})
    monkeypatch.setattr(service, "__version__", "9.9.9")
    restarted = service.ensure(home, {"service": {"port": 0, "start_timeout_seconds": 20}})
    assert restarted["state"] == "restarted" and restarted["pid"] != info["pid"]
    assert not service.pid_alive(info["pid"])


def write_transcript(config_dir: Path, project: Path, session_id: str, entries: list[dict]) -> Path:
    directory = config_dir / "projects" / sessions.encode_project(project)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{session_id}.jsonl"
    path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n", encoding="utf-8")
    return path


def test_sessions_current_list_and_render(tmp_path, monkeypatch):
    config_dir = Path(os.environ["CLAUDE_CONFIG_DIR"])
    project = tmp_path / "work-project"
    project.mkdir()
    sid = "11111111-2222-3333-4444-555555555555"
    write_transcript(
        config_dir,
        project,
        sid,
        [
            {"type": "custom-title", "customTitle": "部署流程整理", "sessionId": sid},
            {"type": "user", "cwd": str(project), "timestamp": "2026-12-10T01:00:00Z", "message": {"role": "user", "content": "以後部署前都先跑完整測試"}},
            {
                "type": "assistant",
                "cwd": str(project),
                "timestamp": "2026-12-10T01:00:05Z",
                "message": {
                    "role": "assistant",
                    "content": [
                        {"type": "thinking", "thinking": "THINKING-SECRET-42"},
                        {"type": "text", "text": "好的，我先執行測試。"},
                        {"type": "tool_use", "name": "Bash", "input": {"command": "pytest -q", "description": "執行測試"}},
                    ],
                },
            },
            {"type": "user", "cwd": str(project), "message": {"role": "user", "content": [{"type": "tool_result", "content": "58 passed"}]}},
            {"type": "user", "isSidechain": True, "message": {"role": "user", "content": "SIDECHAIN-PRIVATE-77"}},
            {"type": "user", "isCompactSummary": True, "message": {"role": "user", "content": "先前對話摘要：討論了部署。"}},
        ],
    )
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", sid)
    current = sessions.current(str(project))
    assert current["session_id"] == sid and current["title"] == "部署流程整理" and "環境變數" in current["identified_by"]
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    guessed = sessions.current(str(project))
    assert guessed["session_id"] == sid and "推定" in guessed["identified_by"]
    listed = sessions.list_sessions(cwd=str(project))
    assert listed["total"] == 1 and listed["items"][0]["first_prompt"] == "以後部署前都先跑完整測試"
    rendered = sessions.render(sid, cwd=str(project))
    text = rendered["text"]
    assert "#1 使用者" in text and "以後部署前都先跑完整測試" in text and "[工具 Bash] 執行測試" in text
    assert "58 passed" in text and "THINKING-SECRET-42" not in text and "SIDECHAIN-PRIVATE-77" not in text
    assert "壓縮摘要" in text and "前面仍有原文" in text and "不在這份紀錄中" not in text
    page = sessions.render(sid, cwd=str(project), max_chars=50)
    assert page["next_offset"] == 50 and len(page["text"]) == 50


def test_api_path_accepts_git_bash_rewritten_and_slashless_forms():
    from hands.cli.client import api_path

    assert api_path("v1/find") == ("/v1/find", {})
    assert api_path("/v1/memories/M123/revisions/2") == ("/v1/memories/M123/revisions/2", {})
    # Windows Git Bash 會把以斜線開頭的參數改寫成 Git 安裝目錄下的 Windows 路徑。
    assert api_path("C:/Program Files/Git/v1/memories") == ("/v1/memories", {})
    assert api_path(r"C:\Program Files\Git\v1\sync") == ("/v1/sync", {})
    assert api_path("v1/sync?wait=20&data_version=3") == ("/v1/sync", {"wait": "20", "data_version": "3"})
    for bad in ("", "find", "v1/find me", "http://example.com/v1/find"):
        with pytest.raises(ValueError):
            api_path(bad)


def test_global_flags_work_before_or_after_subcommand(tmp_path):
    from hands.cli.main import build_parser

    parser = build_parser()
    after = parser.parse_args(["status", "--json", "--home", str(tmp_path)])
    before = parser.parse_args(["--json", "--home", str(tmp_path), "status"])
    neither = parser.parse_args(["status"])
    assert after.json is True and after.home == str(tmp_path)
    assert before.json is True and before.home == str(tmp_path)
    assert neither.json is False and neither.home is None
