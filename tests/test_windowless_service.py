"""Windows 背景服務不跳出主控台視窗（PR #4，E58）。

venv 的 python.exe 只是轉介程式：它以 DETACHED_PROCESS 啟動、自己沒有主控台時，它啟動的直譯器會被配到新的主控台，
跳出一個標題是 venv python.exe 路徑的空白視窗。服務改用同目錄的 pythonw.exe 啟動；沒有主控台的服務呼叫 git 時加
CREATE_NO_WINDOW。
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from pathlib import Path

import pytest

from hands.cli import service
from hands.config import default_config, write_config
from hands.paths import HomeLayout
from hands.storage import schema
from hands.sync import git

windows_only = pytest.mark.skipif(os.name != "nt", reason="主控台視窗只發生在 Windows")


def _scripts(tmp_path: Path, *, pythonw: bool) -> Path:
    scripts = tmp_path / "venv" / "Scripts"
    scripts.mkdir(parents=True)
    (scripts / "python.exe").write_bytes(b"")
    if pythonw:
        (scripts / "pythonw.exe").write_bytes(b"")
    return scripts


@windows_only
def test_windowless_prefers_pythonw_next_to_python(tmp_path):
    scripts = _scripts(tmp_path, pythonw=True)
    assert service._windowless(str(scripts / "python.exe")) == str(scripts / "pythonw.exe")
    # 只換 python.exe；其他直譯器名稱維持原樣。
    other = scripts / "python3.14.exe"
    assert service._windowless(str(other)) == str(other)


@windows_only
def test_windowless_keeps_python_when_pythonw_is_missing(tmp_path):
    scripts = _scripts(tmp_path, pythonw=False)
    assert service._windowless(str(scripts / "python.exe")) == str(scripts / "python.exe")


@windows_only
def test_spawn_starts_the_service_with_pythonw(tmp_path, monkeypatch):
    scripts = _scripts(tmp_path, pythonw=True)
    seen: dict = {}

    class FakePopen:
        def __init__(self, args, **kwargs):
            seen["args"] = args

    monkeypatch.setattr(service.subprocess, "Popen", FakePopen)
    service.spawn(HomeLayout(tmp_path / "home"), python=str(scripts / "python.exe"))
    assert seen["args"][0] == str(scripts / "pythonw.exe")
    assert seen["args"][1:3] == ["-m", "hands.api.server"]


@windows_only
def test_git_runs_without_a_console_window(monkeypatch):
    seen: dict = {}

    def fake_run(command, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(command, 0, "git version x", "")

    monkeypatch.setattr(git.subprocess, "run", fake_run)
    assert git.run_git(None, "--version").ok
    assert seen["creationflags"] & subprocess.CREATE_NO_WINDOW


def _image(pid: int) -> str:
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    assert handle, f"無法開啟 pid {pid}"
    try:
        size = ctypes.c_ulong(1024)
        buffer = ctypes.create_unicode_buffer(size.value)
        assert kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size))
        return buffer.value
    finally:
        kernel32.CloseHandle(handle)


@windows_only
@pytest.mark.skipif(not Path(sys.executable).with_name("pythonw.exe").exists(), reason="這個環境沒有 pythonw.exe")
def test_real_service_runs_under_pythonw(tmp_path):
    """實際啟動服務：服務程序是 pythonw.exe（不需要主控台，所以不會有視窗）。"""
    layout = HomeLayout(tmp_path / "home")
    layout.ensure_dirs()
    schema.initialize(layout.db_path)
    config = default_config()
    config["service"]["port"] = 0
    config["sync"]["enabled"] = False
    write_config(layout, config)
    info = service.ensure(layout, config)
    try:
        assert Path(_image(int(info["pid"]))).name.lower() == "pythonw.exe"
    finally:
        assert service.stop(layout)["stopped"] is True
