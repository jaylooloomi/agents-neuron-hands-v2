"""一句話安裝（S01）：設定 → 執行環境 → 資料專案 → 工作庫 → skills → 服務 → 唯讀查詢 → 同步狀態。

已確認規則：
- 已有本機資料專案就連接保留；沒有才 clone 指定遠端；路徑有其他內容或無法辨識時停止該步並回報。
- 已有工作庫沿用（不以初始化覆蓋）；沒有工作庫時先從資料專案快照還原，沒有可還原資料才建立新庫。
- 重跑：正確項目沿用、不重複新增；保留資料與使用者設定；只更新工具管理的內容；使用者修改或不相容先回報不覆蓋。
- 安裝不寫入測試經驗；健康檢查成功不冒充沉澱流程驗收。
"""

from __future__ import annotations

import importlib.metadata
import shutil
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .. import __version__
from ..config import default_config, merge_missing, read_config_file, write_config
from ..errors import HandsError
from ..paths import MEMORY_REPO_DIRNAME, HomeLayout, default_projects_root
from ..storage import schema
from ..sync import git, repo, snapshot
from ..sync.worker import SyncState
from ..util import atomic_write_json, utcnow_iso
from . import client, service, skills

EXAMPLE_PROMPTS = [
    {
        "title": "沉澱這段對話",
        "where": "在要整理的既有 session 貼上",
        "prompt": "幫我沉澱這段對話中的工作經驗、操作習慣與流程，並告訴我新增或更新了什麼。",
    },
    {
        "title": "查詢已保存成果",
        "where": "在工作對話中貼上，將括號替換成實際任務",
        "prompt": "找出適用於「〔目前任務〕」的經驗、習慣與流程，說明做法及來源。沒有相關成果就直接告訴我。",
    },
]


@dataclass
class Step:
    key: str
    title: str
    status: str = "pending"  # ok／created／changed／warning／error／blocked／skipped
    message: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def set(self, status: str, message: str, **details: Any) -> "Step":
        self.status, self.message = status, message
        self.details.update(details)
        return self


def find_tool_dir(explicit: str | None = None) -> Path | None:
    candidates = [Path(explicit)] if explicit else []
    candidates.append(Path(__file__).resolve().parents[3])  # 原始碼 checkout（可編輯安裝）
    for candidate in candidates:
        if (candidate / "skills").is_dir() and (candidate / "pyproject.toml").exists():
            return candidate.resolve()
    return None


def _absolute(value: str | None) -> str | None:
    return str(Path(value).expanduser().resolve()) if value else None


class Installer:
    def __init__(
        self,
        layout: HomeLayout,
        *,
        tool_dir: str | None = None,
        projects_root: str | None = None,
        memory_dir: str | None = None,
        memory_remote: str | None = None,
        skills_dir: str | None = None,
        service_port: int | None = None,
        start_service: bool = True,
        sync_wait: float = 20.0,
    ) -> None:
        self.layout = layout
        # 路徑參數一律存成絕對路徑：skills 內互相引用的路徑與之後重跑安裝都不能依賴當下的工作目錄。
        # memory_remote 可能是 URL，照原樣保存。
        self.flags = {
            "tool_dir": _absolute(tool_dir),
            "projects_root": _absolute(projects_root),
            "memory_repo_dir": _absolute(memory_dir),
            "memory_remote": memory_remote,
            "skills_dir": _absolute(skills_dir),
            "service_port": service_port,
        }
        self.start_service = start_service
        self.sync_wait = sync_wait
        self.steps: list[Step] = []
        self.config: dict[str, Any] = {}
        self.service_info: dict[str, Any] | None = None

    # ------------------------------------------------------------------ 共用

    def step(self, key: str, title: str) -> Step:
        item = Step(key, title)
        self.steps.append(item)
        return item

    def failed(self, *keys: str) -> bool:
        return any(s.key in keys and s.status in ("error", "blocked") for s in self.steps)

    # ------------------------------------------------------------------ 主流程

    def run(self) -> dict[str, Any]:
        self._layout()
        if not self._config():
            return self._finish()
        self._runtime()
        self._memory_repo()
        self._database()
        self._skills()
        self._service()
        self._read_query()
        self._sync_status()
        return self._finish()

    def _layout(self) -> None:
        step = self.step("layout", "本機運作目錄")
        created = self.layout.ensure_dirs()
        if created:
            step.set("created", f"已建立 {self.layout.root}", created=created)
        else:
            step.set("ok", f"沿用 {self.layout.root}")

    def _config(self) -> bool:
        step = self.step("config", "本機設定")
        try:
            existing = read_config_file(self.layout)
        except HandsError as exc:
            step.set("error", f"{exc.message}；為保留使用者設定，未覆寫。請修正或移走該檔後重跑。")
            return False
        tool_dir = find_tool_dir(self.flags["tool_dir"])
        projects_root = Path(self.flags["projects_root"]) if self.flags["projects_root"] else default_projects_root()
        resolved = {
            "memory_repo_dir": str(Path(self.flags["memory_repo_dir"]) if self.flags["memory_repo_dir"] else projects_root / MEMORY_REPO_DIRNAME),
            "memory_remote": self.flags["memory_remote"],
            "skills_dir": self.flags["skills_dir"],
        }
        notes: list[str] = []
        if existing is None:
            config = default_config()
            config["memory_repo_dir"] = resolved["memory_repo_dir"]
            for key in ("memory_remote", "skills_dir"):
                if resolved[key]:
                    config[key] = resolved[key]
            if self.flags["service_port"] is not None:
                config["service"]["port"] = int(self.flags["service_port"])
            config["tool_dir"] = str(tool_dir) if tool_dir else None
            write_config(self.layout, config)
            self.config = config
            step.set("created", f"已建立 {self.layout.config_file}")
            return True

        config, added = merge_missing(existing, default_config())
        changed = list(added)
        if not config.get("memory_repo_dir"):
            config["memory_repo_dir"] = resolved["memory_repo_dir"]
            changed.append("memory_repo_dir")
        for key, flag_key in (("memory_repo_dir", "memory_repo_dir"), ("memory_remote", "memory_remote"), ("skills_dir", "skills_dir")):
            requested = self.flags[flag_key]
            if requested and str(config.get(key)) != str(requested) and key not in changed:
                notes.append(f"保留既有設定 {key}={config.get(key)}（未改為 {requested}）")
        if self.flags["service_port"] is not None and config["service"].get("port") != self.flags["service_port"]:
            notes.append(f"保留既有設定 service.port={config['service'].get('port')}")
        if tool_dir and config.get("tool_dir") != str(tool_dir):
            config["tool_dir"] = str(tool_dir)  # 工具管理的資訊：記錄目前安裝來源
            changed.append("tool_dir")
        if changed:
            write_config(self.layout, config)
        self.config = config
        if notes:
            step.set("warning", "沿用既有設定；" + "；".join(notes), added=changed)
        elif changed:
            step.set("changed", "沿用既有設定，只補上缺少的欄位：" + "、".join(changed), added=changed)
        else:
            step.set("ok", f"沿用既有設定 {self.layout.config_file}")
        return True

    def _runtime(self) -> None:
        step = self.step("runtime", "Python 執行環境與相依套件")
        versions = {}
        missing = []
        for package in ("fastapi", "uvicorn"):
            try:
                versions[package] = importlib.metadata.version(package)
            except importlib.metadata.PackageNotFoundError:
                missing.append(package)
        git_path = shutil.which("git")
        git_version = git.run_git(None, "--version", timeout=20).stdout if git_path else None
        details = {"python": sys.version.split()[0], "executable": sys.executable, "packages": versions, "git": git_version}
        if missing or not git_path:
            problems = [f"缺少套件 {', '.join(missing)}"] if missing else []
            if not git_path:
                problems.append("找不到 git")
            step.set("error", "；".join(problems), **details)
            return
        managed = Path(sys.prefix).resolve() == self.layout.runtime_dir.resolve()
        message = f"Python {details['python']}、fastapi {versions['fastapi']}、uvicorn {versions['uvicorn']}、{git_version}"
        if managed:
            step.set("ok", message, **details)
        else:
            step.set("warning", message + f"（目前不是在 {self.layout.runtime_dir} 執行；正式安裝請用 scripts/bootstrap.py）", **details)

    def _memory_repo(self) -> None:
        step = self.step("memory_repo", "資料專案 hands-memory v2")
        repo_dir = Path(self.config["memory_repo_dir"])
        remote = self.config.get("memory_remote")
        branch = self.config.get("memory_branch") or "main"
        try:
            recognized = repo.recognize(repo_dir, remote)
            state = recognized["state"]
            if state in ("missing", "empty_dir"):
                if not remote:
                    step.set("error", f"{repo_dir} 沒有資料專案，且設定沒有指定遠端，無法 clone。")
                    return
                repo.clone(remote, repo_dir)
                message = f"已從 {remote} clone 到 {repo_dir}"
                status = "created"
            elif state == "repo":
                message = f"沿用既有資料專案 {repo_dir}（origin：{recognized.get('origin') or '未設定'}）"
                status = "warning" if recognized.get("warning") else "ok"
                if recognized.get("warning"):
                    message += "；" + recognized["warning"]
            else:
                step.set("error", f"停止此步：{repo_dir} {recognized.get('reason')}；未修改該路徑。請指定其他位置（--memory-dir）或處理後重跑。")
                return
            structure = repo.ensure_structure(repo_dir, branch)
            if structure["actions"]:
                message += "；已補上資料專案說明檔並建立本機提交（首次同步時推送）"
                status = "changed" if status == "ok" else status
            step.set(status, message, path=str(repo_dir), remote=remote, branch=branch, actions=structure["actions"])
        except HandsError as exc:
            step.set("error", exc.message, path=str(repo_dir), remote=remote)

    def _database(self) -> None:
        step = self.step("database", "SQLite 工作庫")
        db_path = self.layout.db_path
        if db_path.exists():
            try:
                info = schema.ensure_current(db_path, self.layout.backup_dir)
            except HandsError as exc:
                step.set("error", f"{exc.message}；未修改既有工作庫。", path=str(db_path))
                return
            counts = info["counts"]
            message = f"沿用既有工作庫（成果 {counts['memories']} 筆、版本 {counts['memory_revisions']} 筆、資料版本 {info['data_version']}），未覆蓋"
            if info.get("migrated"):
                message += f"；已升級資料結構（{'、'.join(info['migrated'])}），升級前備份於 {info.get('backup')}"
            step.set("changed" if info.get("migrated") else "ok", message, path=str(db_path), **info)
            return
        if self.failed("memory_repo"):
            step.set("blocked", "資料專案不可用；為避免與遠端既有資料分歧，不建立新的工作庫。")
            return
        repo_dir = Path(self.config["memory_repo_dir"])
        snapshots_dir = repo_dir / "snapshots"
        has_snapshot = (snapshots_dir / snapshot.MANIFEST_NAME).exists() or (snapshots_dir / snapshot.SNAPSHOT_NAME).exists()
        try:
            if has_snapshot:
                pull_note = self._fast_forward(repo_dir)
                manifest = snapshot.restore_snapshot(snapshots_dir, db_path)
                schema.ensure_current(db_path, self.layout.backup_dir)  # 舊版快照還原後升級結構
                state = SyncState.load(self.layout.sync_state_file)
                state.last_snapshot_data_version = manifest["data_version"]
                state.last_snapshot_sha256 = manifest["sha256"]
                state.last_snapshot_at = manifest["created_at"]
                branch = self.config.get("memory_branch") or "main"
                tracking = git.run_git(repo_dir, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}", timeout=20)
                state.pushed_commit = tracking.stdout if tracking.ok and tracking.stdout else None
                state.pending_push = git.head_commit(repo_dir) != state.pushed_commit
                state.save(self.layout.sync_state_file)
                counts = manifest["counts"]
                step.set(
                    "created",
                    f"本機沒有工作庫，已從資料專案快照還原（資料版本 {manifest['data_version']}、成果 {counts['memories']} 筆）{pull_note}",
                    path=str(db_path),
                    manifest=manifest,
                )
            else:
                schema.initialize(db_path)
                step.set("created", "本機與資料專案都沒有既有資料，已建立新的工作庫", path=str(db_path))
        except HandsError as exc:
            step.set("error", f"{exc.message}；未建立新的工作庫，以免與快照資料分歧。", path=str(db_path))

    def _fast_forward(self, repo_dir: Path) -> str:
        """還原前把資料專案快轉到遠端最新（工作樹乾淨時）；失敗只提醒，不阻擋。"""
        dirty = git.run_git(repo_dir, "status", "--porcelain", timeout=30)
        if not dirty.ok or dirty.stdout:
            return "（資料專案有未提交變更，未更新遠端最新內容）"
        if git.head_commit(repo_dir) is None:
            return ""
        pulled = git.run_git(repo_dir, "pull", "--ff-only", "-q", timeout=300)
        return "" if pulled.ok else "（無法取得遠端最新快照，使用本機已有的快照）"

    def _skills(self) -> None:
        step = self.step("skills", "工具 skills")
        tool_dir = Path(self.config["tool_dir"]) if self.config.get("tool_dir") else None
        if not tool_dir or not (tool_dir / "skills").is_dir():
            step.set("error", "找不到工具專案的 skills 原稿；請在 hands 工具 checkout 內執行或指定 --tool-dir。")
            return
        skills_dir = Path(self.config["skills_dir"])
        variables = skills.render_variables(self.layout, skills_dir, tool_dir=tool_dir)
        try:
            result = skills.install_skills(self.layout, tool_dir / "skills", skills_dir, variables)
        except (OSError, ValueError) as exc:
            step.set("error", f"安裝 skills 失敗：{exc}")
            return
        names = [s["name"] for s in result["skills"]]
        if not names:
            step.set("error", f"{tool_dir / 'skills'} 內沒有可安裝的 skill。")
            return
        parts = []
        for label, key in (("新安裝", "installed"), ("已更新", "updated"), ("沿用", "unchanged")):
            if result[key]:
                parts.append(f"{label} {', '.join(result[key])}")
        if result["removed"]:
            parts.append(f"移除舊檔 {', '.join(result['removed'])}")
        message = f"{skills_dir}：" + "；".join(parts)
        if result["conflicts"]:
            conflict_text = "；".join(f"{c['skill']}/{c['file']}（{c['reason']}）" for c in result["conflicts"])
            step.set("warning", message + f"；未覆蓋：{conflict_text}，新版另存於 {self.layout.state_dir / 'skill-updates'}", **result)
        elif result["installed"] or result["updated"] or result["removed"]:
            step.set("changed", message, **result)
        else:
            step.set("ok", message, **result)

    def _service(self) -> None:
        step = self.step("service", "本機服務（按需啟動）")
        if not self.start_service:
            step.set("skipped", "依參數略過服務啟動")
            return
        if self.failed("database", "runtime") or not self.layout.db_path.exists():
            step.set("blocked", "工作庫或執行環境不可用，未啟動服務")
            return
        try:
            info = service.ensure(self.layout, self.config)
        except HandsError as exc:
            step.set("error", exc.message)
            return
        self.service_info = info
        label = {"reused": "沿用已在運行的服務", "started": "已在背景啟動服務", "restarted": "工具版本已更新，已重新啟動服務"}[info["state"]]
        step.set("ok" if info["state"] == "reused" else "created", f"{label}：{info['base_url']}（pid {info['pid']}）", base_url=info["base_url"], pid=info["pid"], state=info["state"])

    def _read_query(self) -> None:
        step = self.step("read_query", "健康檢查與唯讀查詢")
        if not self.service_info:
            step.set("blocked" if self.start_service else "skipped", "服務未啟動，未執行")
            return
        base = self.service_info["base_url"]
        try:
            status, health = client.request(base, "GET", "/v1/health", timeout=10)
            status2, overview = client.request(base, "GET", "/v1/overview", timeout=10)
            status3, found = client.request(base, "GET", "/v1/find", params={"limit": "3"}, timeout=10)
        except client.ServiceUnavailable as exc:
            step.set("error", f"服務沒有回應：{exc}")
            return
        if status == 200 and health.get("db_ok") and status2 == 200 and status3 == 200:
            step.set("ok", f"健康檢查成功；唯讀查詢成功（啟用中的成果 {overview.get('total', 0)} 筆）", health={k: health.get(k) for k in ("version", "api_version", "schema_version", "data_version")})
        else:
            step.set("error", f"健康檢查或查詢失敗：{health.get('error') or overview.get('error') or found.get('error')}")

    def _sync_status(self) -> None:
        step = self.step("sync", "快照同步（資料專案）")
        if not self.config.get("sync", {}).get("enabled", True):
            step.set("skipped", "設定已停用同步")
            return
        if not self.service_info:
            step.set("blocked" if self.start_service else "skipped", "服務未啟動，未檢查")
            return
        try:
            _, body = client.request(
                self.service_info["base_url"], "GET", "/v1/sync", params={"wait": str(self.sync_wait)}, timeout=self.sync_wait + 15
            )
        except client.ServiceUnavailable as exc:
            step.set("warning", f"無法取得同步狀態：{exc}")
            return
        sync = body.get("sync", {})
        state = sync.get("state")
        if not sync.get("enabled"):
            step.set("warning", "服務沒有啟用同步（資料專案路徑不存在？）", sync=sync)
        elif state == "synced":
            step.set("ok", f"快照已同步（資料版本 {sync.get('last_snapshot_data_version')}，遠端提交 {str(sync.get('pushed_commit'))[:10]}）", sync=sync)
        elif state in ("pending_push", "snapshot_failed"):
            step.set("warning", f"本機保存不受影響，但同步待補：{sync.get('last_error')}", sync=sync)
        else:
            step.set("warning", f"同步仍在進行（狀態 {state}），可稍後以 hands status 查看", sync=sync)

    # ------------------------------------------------------------------ 結果

    def _finish(self) -> dict[str, Any]:
        complete = not any(s.status in ("error", "blocked") for s in self.steps)
        skills_ok = any(s.key == "skills" and s.status in ("ok", "created", "changed", "warning") for s in self.steps)
        report = {
            "result": "complete" if complete else "incomplete",
            "tool_version": __version__,
            "home": str(self.layout.root),
            "config_file": str(self.layout.config_file),
            "tool_dir": self.config.get("tool_dir"),
            "memory_repo_dir": self.config.get("memory_repo_dir"),
            "memory_remote": self.config.get("memory_remote"),
            "db_path": str(self.layout.db_path),
            "skills_dir": self.config.get("skills_dir"),
            "service": service.public_info(self.service_info),
            "steps": [asdict(s) for s in self.steps],
            "examples": EXAMPLE_PROMPTS if complete and skills_ok else [],
            "finished_at": utcnow_iso(),
        }
        try:
            atomic_write_json(
                self.layout.install_receipt_file,
                {k: report[k] for k in ("result", "tool_version", "home", "tool_dir", "memory_repo_dir", "db_path", "skills_dir", "finished_at")}
                | {"steps": [{"key": s.key, "status": s.status, "message": s.message} for s in self.steps]},
            )
        except OSError:
            pass
        return report


MARKS = {"ok": "✓", "created": "✓", "changed": "✓", "warning": "!", "error": "✗", "blocked": "✗", "skipped": "-", "pending": "?"}


def format_report(report: dict[str, Any]) -> str:
    lines = []
    title = "hands 安裝完成" if report["result"] == "complete" else "hands 安裝未完成（見下方 ✗ 項目）"
    lines.append(f"{title}（工具版本 {report['tool_version']}）")
    lines.append("")
    for s in report["steps"]:
        lines.append(f"{MARKS.get(s['status'], '?')} {s['title']}：{s['message']}")
    lines.append("")
    lines.append("位置：")
    lines.append(f"  工具專案：{report.get('tool_dir')}")
    lines.append(f"  資料專案：{report.get('memory_repo_dir')}（遠端 {report.get('memory_remote')}）")
    lines.append(f"  工作庫：{report.get('db_path')}")
    lines.append(f"  設定：{report.get('config_file')}")
    lines.append(f"  skills：{report.get('skills_dir')}")
    if report.get("examples"):
        lines.append("")
        lines.append("可以直接複製使用的範例：")
        for i, example in enumerate(report["examples"], 1):
            lines.append(f"  {i}. {example['title']}（{example['where']}）：")
            lines.append(f"     {example['prompt']}")
        lines.append("")
        lines.append("提示：新安裝的 skills 需要開新的 Claude Code 對話（或重新整理）才會被載入。")
        lines.append("若同時裝有其他記憶工具，可以明確說「用 hands 沉澱…」或輸入 /hands-distill、/hands-load。")
    return "\n".join(lines)
