"""bootstrap 的安裝步驟：安裝前清掉 setuptools 留在 checkout 的 build/lib（E62）。

bootstrap 只用標準函式庫、放在 scripts/，所以用 importlib 從檔案載入；不實際建立虛擬環境或安裝套件。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_bootstrap():
    spec = importlib.util.spec_from_file_location("hands_bootstrap", ROOT / "scripts" / "bootstrap.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stale_checkout(tool_dir: Path) -> Path:
    """模擬上一版安裝留下的建置產物：原始碼已經刪掉的 web/app.js 還在 build/lib。"""
    stale = tool_dir / "build" / "lib" / "hands" / "web"
    stale.mkdir(parents=True)
    (stale / "app.js").write_text("// 上一版的檔案", encoding="utf-8")
    (tool_dir / "build" / "bdist.win-amd64").mkdir()
    source = tool_dir / "src" / "hands" / "web"
    source.mkdir(parents=True)
    (source / "index.html").write_text("<!doctype html>", encoding="utf-8")
    return source


def test_clear_stale_build_removes_only_build_lib(tmp_path):
    bootstrap = load_bootstrap()
    source = stale_checkout(tmp_path)

    bootstrap.clear_stale_build(tmp_path)

    assert not (tmp_path / "build" / "lib").exists()
    assert (tmp_path / "build" / "bdist.win-amd64").is_dir()
    assert (source / "index.html").read_text(encoding="utf-8") == "<!doctype html>"


def test_clear_stale_build_without_build_dir_does_nothing(tmp_path):
    bootstrap = load_bootstrap()

    bootstrap.clear_stale_build(tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_install_package_runs_after_the_stale_build_is_gone(tmp_path, monkeypatch):
    bootstrap = load_bootstrap()
    stale_checkout(tmp_path)
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, (tmp_path / "build" / "lib").exists()))
        return 0

    monkeypatch.setattr(bootstrap, "run", fake_run)

    assert bootstrap.install_package("uv", Path("python"), tmp_path) == 0
    assert [command[:3] for command, _ in calls] == [["uv", "pip", "install"]]
    assert calls[0][0][-1] == str(tmp_path)
    assert all(not stale_left for _, stale_left in calls)


def test_install_package_with_pip_reinstalls_the_tool_after_clearing(tmp_path, monkeypatch):
    bootstrap = load_bootstrap()
    stale_checkout(tmp_path)
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, (tmp_path / "build" / "lib").exists()))
        return 0

    monkeypatch.setattr(bootstrap, "run", fake_run)

    assert bootstrap.install_package(None, Path("python"), tmp_path) == 0
    assert len(calls) == 2
    assert "--force-reinstall" in calls[1][0]
    assert all(not stale_left for _, stale_left in calls)
