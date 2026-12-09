"""真實服務程序：綁定連接埠、寫入 service.json、健康檢查、權杖關閉、清理狀態檔。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from hands.paths import HomeLayout
from hands.storage import schema

SRC = str(Path(__file__).resolve().parents[1] / "src")


def wait_for(predicate, timeout=20.0, interval=0.1):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(interval)
    return None


def http_json(method, url, headers=None, body=None):
    request = urllib.request.Request(url, method=method, headers=headers or {}, data=body)
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


@pytest.fixture
def home(tmp_path) -> HomeLayout:
    layout = HomeLayout(tmp_path / "hands-home")
    layout.ensure_dirs()
    schema.initialize(layout.db_path)
    return layout


def start_server(layout: HomeLayout) -> subprocess.Popen:
    env = os.environ.copy()
    env["PYTHONPATH"] = SRC + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.Popen(
        [sys.executable, "-m", "hands.api.server", "--home", str(layout.root), "--port", "0"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )


def test_server_lifecycle(home):
    proc = start_server(home)
    try:
        info = wait_for(lambda: json.loads(home.service_file.read_text(encoding="utf-8")) if home.service_file.exists() else None)
        assert info, proc.stderr.read().decode("utf-8", "replace") if proc.poll() is not None else "service.json 未出現"
        # Windows 的 venv python.exe 是啟動器，實際服務是它的子程序；以 service.json 的 pid 為準。
        assert info["port"] > 0 and info["token"]
        status, health = http_json("GET", info["base_url"] + "/v1/health")
        assert status == 200 and health["db_ok"] is True and health["pid"] == info["pid"]
        status, _ = http_json("POST", info["base_url"] + "/v1/admin/shutdown", headers={"X-Hands-Token": info["token"]})
        assert status == 200
        assert proc.wait(timeout=20) == 0
        assert not home.service_file.exists()
        log = home.service_log.read_text(encoding="utf-8")
        assert "hands 服務啟動" in log and "hands 服務已停止" in log
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def test_server_refuses_missing_database(tmp_path):
    layout = HomeLayout(tmp_path / "empty-home")
    proc = start_server(layout)
    assert proc.wait(timeout=30) == 2
    assert not layout.service_file.exists()
