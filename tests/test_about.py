"""這台電腦的 hands 資訊（frontendspec 13.6）：遠端拆解、快照提交者、工作目錄大小與 GET /v1/about。"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hands import about
from hands.api.app import create_app
from hands.config import default_config
from hands.paths import HomeLayout
from hands.sync import git


def run(cwd, *args):
    result = git.run_git(cwd, *args)
    assert result.ok, result.output
    return result.stdout


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/acme/hands-memory.git", ("github.com", "acme", "hands-memory")),
        ("https://user:s3cret-token@git.example.com/acme/hands-memory.git", ("git.example.com", "acme", "hands-memory")),
        ("git" "@git.example.com:acme/hands-memory.git", ("git.example.com", "acme", "hands-memory")),
        ("ssh://git" "@git.example.com:22/acme/hands-memory.git", ("git.example.com", "acme", "hands-memory")),
        ("github.com:acme/hands-memory", ("github.com", "acme", "hands-memory")),
        ("https://GitHub.com/Acme/Hands-Memory/", ("github.com", "Acme", "Hands-Memory")),
        ("https://gitlab.example.com:8443/group/sub/repo.git", ("gitlab.example.com", "sub", "repo")),
        ("C:\\work\\mockup-remote.git", (None, None, "mockup-remote")),
        ("C:/work/mockup-remote.git", (None, None, "mockup-remote")),
        ("/srv/git/hands.git", (None, None, "hands")),
        ("file:///srv/git/hands.git", (None, None, "hands")),
    ],
)
def test_remote_parts_keeps_only_host_owner_and_name(url, expected):
    parts = git.remote_parts(url)
    assert (parts["host"], parts["owner"], parts["name"]) == expected
    assert "s3cret" not in repr(parts) and "user" not in repr(parts)


@pytest.mark.parametrize("url", [None, "", "   "])
def test_remote_parts_without_url(url):
    assert git.remote_parts(url) is None


@pytest.fixture
def repo_with_identity(tmp_path) -> Path:
    path = tmp_path / "memory-repo"
    run(None, "init", "-b", "main", str(path))
    run(path, "config", "user.name", "Test Writer")
    run(path, "config", "user.email", "writer@example.invalid")
    run(path, "remote", "add", "origin", "https://user:s3cret-token@git.example.com/acme/hands-memory.git")
    return path


def test_commit_name_uses_the_repo_identity(repo_with_identity):
    assert git.commit_name(repo_with_identity) == "Test Writer"
    assert git.identity_args(repo_with_identity) == []


def test_commit_name_falls_back_to_hands_sync(tmp_path, monkeypatch):
    empty = tmp_path / "empty-gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    path = tmp_path / "no-identity"
    run(None, "init", "-b", "main", str(path))
    assert git.commit_name(path) == "hands-sync"
    assert git.identity_args(path) == ["-c", "user.name=hands-sync", "-c", "user.email=hands-sync@localhost"]


def test_directory_bytes_skips_only_top_level_runtime(tmp_path):
    root = tmp_path / "home"
    (root / "data").mkdir(parents=True)
    (root / "runtime" / "Lib").mkdir(parents=True)
    (root / "tmp" / "runtime").mkdir(parents=True)
    (root / "config.json").write_bytes(b"x" * 10)
    (root / "data" / "hands.sqlite").write_bytes(b"x" * 100)
    (root / "runtime" / "Lib" / "big.py").write_bytes(b"x" * 1000)
    (root / "tmp" / "runtime" / "note.txt").write_bytes(b"x" * 5)
    assert about.directory_bytes(root, ("runtime",)) == 115
    assert about.directory_bytes(root) == 1115
    assert about.directory_bytes(tmp_path / "missing") == 0


def test_collect_reports_home_storage_and_data_repo(tmp_path, repo_with_identity):
    layout = HomeLayout(tmp_path / "hands-home")
    layout.ensure_dirs()
    (layout.root / "runtime").mkdir(exist_ok=True)
    (layout.root / "runtime" / "python.exe").write_bytes(b"x" * 4096)
    (layout.data_dir / "hands.sqlite").write_bytes(b"x" * 300)
    config = default_config()
    config["memory_repo_dir"] = str(repo_with_identity)
    info = about.collect(layout, config)
    assert info["home"] == str(layout.root)
    assert info["storage"]["home_bytes"] == 300
    assert info["storage"]["disk_total_bytes"] >= info["storage"]["disk_free_bytes"] > 0
    assert info["data_repo"] == {
        "path": str(repo_with_identity),
        "branch": "main",
        "remote": {"host": "git.example.com", "owner": "acme", "name": "hands-memory"},
        "commit_name": "Test Writer",
    }


def test_collect_without_data_repo(tmp_path):
    layout = HomeLayout(tmp_path / "hands-home")
    layout.ensure_dirs()
    config = default_config()
    assert about.collect(layout, config)["data_repo"] is None
    config["memory_repo_dir"] = str(tmp_path / "not-a-repo")
    assert about.data_repo(config["memory_repo_dir"], "main") == {
        "path": str(tmp_path / "not-a-repo"),
        "branch": "main",
        "remote": None,
        "commit_name": None,
    }


def test_about_endpoint_without_provider(core):
    with TestClient(create_app(core), base_url="http://127.0.0.1") as client:
        body = client.get("/v1/about").json()
    assert body["ok"] is True
    info = body["about"]
    assert info["schema_version"] >= 3 and info["data_version"] >= 0 and info["api_version"] == 1
    assert info["version"]
    assert info["home"] is None and info["storage"] is None and info["data_repo"] is None


def test_about_endpoint_uses_the_provider_and_hides_credentials(core, tmp_path, repo_with_identity):
    layout = HomeLayout(tmp_path / "hands-home")
    layout.ensure_dirs()
    config = default_config()
    config["memory_repo_dir"] = str(repo_with_identity)
    app = create_app(core, about=lambda: about.collect(layout, config))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.get("/v1/about")
    assert response.status_code == 200
    assert "s3cret" not in response.text and "https://" not in response.text
    info = response.json()["about"]
    assert info["home"] == str(layout.root)
    assert info["data_repo"]["remote"] == {"host": "git.example.com", "owner": "acme", "name": "hands-memory"}
    assert info["data_repo"]["commit_name"] == "Test Writer"
