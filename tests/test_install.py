"""安裝（S01）：乾淨環境安裝、重跑保留、快照還原、無法辨識或不相容時停止、skills 映射與保留使用者修改。

全部使用隔離的 HANDS_HOME、skills 目錄、專案目錄與本機 bare Git 遠端；會啟動真實背景服務並在結束時關閉。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from hands.cli import client, service
from hands.cli.install import Installer
from hands.config import read_config_file, write_config
from hands.paths import HomeLayout
from hands.storage import schema
from hands.sync import git
from helpers import memory, rid

TOOL_DIR = Path(__file__).resolve().parents[1]


def run(cwd, *args):
    result = git.run_git(cwd, *args)
    assert result.ok, result.output
    return result.stdout


@pytest.fixture
def remote(tmp_path) -> Path:
    bare = tmp_path / "remote" / "agents-neuron-hands-memory-v2.git"
    run(None, "init", "--bare", "-b", "main", str(bare))
    return bare


@pytest.fixture
def started():
    layouts: list[HomeLayout] = []
    yield layouts
    for layout in layouts:
        service.stop(layout, force=True)


def make_installer(tmp_path, remote, name="home", **kwargs) -> Installer:
    layout = HomeLayout(tmp_path / name)
    options = {
        "tool_dir": str(TOOL_DIR),
        "projects_root": str(tmp_path / f"{name}-projects"),
        "memory_remote": str(remote),
        "skills_dir": str(tmp_path / f"{name}-skills"),
        "service_port": 0,
        "sync_wait": 30.0,
    }
    options.update(kwargs)
    return Installer(layout, **options)


def statuses(report):
    return {s["key"]: s["status"] for s in report["steps"]}


def remote_files(remote: Path) -> list[str]:
    result = git.run_git(remote, "ls-tree", "-r", "--name-only", "main")
    return result.stdout.splitlines() if result.ok else []


def test_fresh_install_then_rerun_preserves_everything(tmp_path, remote, started):
    installer = make_installer(tmp_path, remote)
    layout = installer.layout
    started.append(layout)
    report = installer.run()
    st = statuses(report)
    assert report["result"] == "complete", json.dumps(report["steps"], ensure_ascii=False, indent=1)
    assert st["config"] == "created" and st["memory_repo"] == "created" and st["database"] == "created"
    assert st["skills"] == "changed" and st["service"] == "created" and st["read_query"] == "ok" and st["sync"] == "ok"
    assert [e["prompt"] for e in report["examples"]][0].startswith("幫我沉澱這段對話")

    # 驗收 1：兩個專案位置、倉庫對應及本機設定正確
    config = read_config_file(layout)
    memory_dir = Path(config["memory_repo_dir"])
    assert memory_dir == tmp_path / "home-projects" / "agents-neuron-hands-memory-v2"
    assert git.normalize_remote(git.remote_url(memory_dir)) == git.normalize_remote(str(remote))
    assert Path(config["tool_dir"]) == TOOL_DIR
    # 驗收 2：skills 可用（攤平成 hands- 前綴、佔位字已換成本機路徑）
    skills_dir = Path(config["skills_dir"])
    installed = sorted(p.name for p in skills_dir.iterdir())
    assert installed == [
        "hands-adjust",
        "hands-batch-distill",
        "hands-classify",
        "hands-compare",
        "hands-distill",
        "hands-extract",
        "hands-install",
        "hands-load",
        "hands-organize",
    ]
    install_skill = (skills_dir / "hands-install" / "SKILL.md").read_text(encoding="utf-8")
    assert str(TOOL_DIR).replace("\\", "/") in install_skill
    distill = (skills_dir / "hands-distill" / "SKILL.md").read_text(encoding="utf-8")
    assert "{{" not in distill and str(layout.root).replace("\\", "/") in distill
    assert distill.startswith("---\nname: hands-distill\n")
    # 0.3.3：單次沉澱先查沉澱紀錄、最後記處理紀錄；批次沉澱只讀上次沉澱之後的新訊息
    assert "v1/sessions/claude-code/" in distill and "/progress" in distill and "--after" in distill
    batch = (skills_dir / "hands-batch-distill" / "SKILL.md").read_text(encoding="utf-8")
    assert "{{" not in batch and "--after <previous.since>" in batch and "skip_processed" in batch
    # PR #17 審查：依成果來源推定的對話從頭讀；有保存失敗時不記處理紀錄（單次）、不標 done（批次）
    assert "`via` 是 `source`" in distill and "有任何一筆保存失敗（重試後仍失敗）時不記" in distill
    assert "不附 `previous`，從頭讀" in batch and "有任何一筆保存失敗（重試後仍失敗）時，PATCH `failed`" in batch
    # 驗收 3：SQLite 已建立並可開啟
    assert schema.open_checked(layout.db_path)["schema_version"] == schema.SCHEMA_VERSION
    # 驗收 4：服務按需啟動、健康檢查與唯讀查詢成功
    info = service.read_info(layout)
    assert info and service.status(layout)["running"] is True
    # 首次同步：空庫快照已推送到（隔離的）資料遠端
    assert "snapshots/manifest.json" in remote_files(remote) and "README.md" in remote_files(remote)

    # 寫入一筆成果，並模擬使用者修改設定與 skill
    status, body = client.request(info["base_url"], "POST", "/v1/memories", payload=memory())
    assert status == 201
    saved_id = body["id"]
    config["sync"]["debounce_seconds"] = 0.5
    write_config(layout, config)
    user_edit = skills_dir / "hands-load" / "SKILL.md"
    user_edit.write_text(user_edit.read_text(encoding="utf-8") + "\n<!-- 使用者自己的補充 -->\n", encoding="utf-8")
    edited_bytes = user_edit.read_bytes()

    rerun = make_installer(tmp_path, remote, memory_dir=str(tmp_path / "somewhere-else")).run()
    st2 = statuses(rerun)
    assert rerun["result"] == "complete"
    assert st2["config"] == "warning" and "保留既有設定 memory_repo_dir" in next(s["message"] for s in rerun["steps"] if s["key"] == "config")
    assert st2["memory_repo"] == "ok" and st2["database"] == "ok" and st2["service"] == "ok"
    assert st2["skills"] == "warning"
    assert read_config_file(layout)["sync"]["debounce_seconds"] == 0.5  # 使用者設定保留
    assert user_edit.read_bytes() == edited_bytes  # 使用者修改的 skill 不覆蓋
    assert (layout.state_dir / "skill-updates" / "hands-load" / "SKILL.md").exists()
    assert service.read_info(layout)["pid"] == info["pid"]  # 沿用已在運行的服務
    status, got = client.request(info["base_url"], "POST", "/v1/get", payload={"ids": [saved_id], "purpose": "maintenance"})
    assert got["items"][0]["id"] == saved_id  # 既有資料保留


def test_new_machine_restores_from_snapshot(tmp_path, remote, started):
    first = make_installer(tmp_path, remote, name="machine-a")
    started.append(first.layout)
    assert first.run()["result"] == "complete"
    info = service.read_info(first.layout)
    status, body = client.request(info["base_url"], "POST", "/v1/memories", payload=memory())
    mid = body["id"]
    status, upd = client.request(
        info["base_url"],
        "PATCH",
        f"/v1/memories/{mid}",
        payload={"request_id": rid(), "expected_revision": 1, "changes": {"title": "第二版"}, "change_reason": "修正"},
    )
    assert upd["revision"] == 2
    status, sync = client.request(info["base_url"], "GET", "/v1/sync", params={"wait": "30", "data_version": "2"}, timeout=45)
    assert sync["sync"]["state"] == "synced" and sync["sync"]["last_snapshot_data_version"] == 2

    second = make_installer(tmp_path, remote, name="machine-b")
    started.append(second.layout)
    head_before = git.run_git(remote, "rev-parse", "main").stdout
    report = second.run()
    st = statuses(report)
    assert report["result"] == "complete"
    assert st["memory_repo"] == "created" and st["database"] == "created"
    assert "從資料專案快照還原" in next(s["message"] for s in report["steps"] if s["key"] == "database")
    info_b = service.read_info(second.layout)
    status, got = client.request(info_b["base_url"], "POST", "/v1/get", payload={"ids": [mid], "purpose": "maintenance"})
    item = got["items"][0]
    assert item["title"] == "第二版" and item["current_revision"] == 2 and item["sources"][0]["session_id"] == "sess-0001"
    assert git.run_git(remote, "rev-parse", "main").stdout == head_before  # 還原不產生多餘提交


def test_unrecognized_memory_dir_stops_without_touching(tmp_path, remote, started):
    junk = tmp_path / "junk-dir"
    junk.mkdir()
    (junk / "notes.txt").write_text("使用者的其他資料", encoding="utf-8")
    installer = make_installer(tmp_path, remote, memory_dir=str(junk))
    started.append(installer.layout)
    report = installer.run()
    st = statuses(report)
    assert report["result"] == "incomplete"
    assert st["memory_repo"] == "error" and st["database"] == "blocked" and st["service"] == "blocked"
    assert sorted(p.name for p in junk.iterdir()) == ["notes.txt"]
    assert not installer.layout.db_path.exists() and report["examples"] == []


def test_incompatible_database_is_reported_not_modified(tmp_path, remote, started):
    installer = make_installer(tmp_path, remote)
    started.append(installer.layout)
    installer.layout.ensure_dirs()
    schema.initialize(installer.layout.db_path)
    conn = sqlite3.connect(installer.layout.db_path)
    conn.execute("UPDATE ops_meta SET value = '99' WHERE key = 'schema_version'")
    conn.commit()
    conn.close()
    before = hashlib.sha256(installer.layout.db_path.read_bytes()).hexdigest()
    report = installer.run()
    st = statuses(report)
    assert report["result"] == "incomplete" and st["database"] == "error" and st["service"] == "blocked"
    assert hashlib.sha256(installer.layout.db_path.read_bytes()).hexdigest() == before


def test_unreachable_remote_does_not_create_divergent_database(tmp_path, started):
    installer = make_installer(tmp_path, tmp_path / "no-such-remote.git")
    started.append(installer.layout)
    report = installer.run()
    st = statuses(report)
    assert st["memory_repo"] == "error" and st["database"] == "blocked"
    assert not installer.layout.db_path.exists()
