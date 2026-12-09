"""工具 skills 安裝：skills/mainagent/<名稱>、skills/subagent/<名稱> → <skills_dir>/hands-<名稱>/。

- 宿主（Claude Code）只掃描 skills 目錄的第一層，所以巢狀的 mainagent／subagent 原稿攤平成 hands- 前綴的資料夾。
- 安裝時把 {{HANDS_CLI}} 等佔位字換成本機實際路徑，並在 state/installed-skills.json 記錄每個檔案安裝時的 sha256。
- 重跑：未修改的安裝副本才更新；使用者改過或來源不明的檔案不覆蓋，新版放到 state/skill-updates/ 供比對。
- 只處理 hands- 前綴且由本工具記錄的 skills，不碰其他 skills。
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path
from typing import Any

from .. import __version__
from ..paths import HomeLayout
from ..util import atomic_write_json, read_json, utcnow_iso

GROUPS = ("mainagent", "subagent")
PREFIX = "hands-"
TEXT_SUFFIXES = {".md", ".txt", ".json", ".yaml", ".yml", ".sh", ".ps1", ".py"}


def posix(path: Path | str) -> str:
    return str(path).replace("\\", "/")


def cli_command(layout: HomeLayout, python: str | None = None) -> str:
    """skill 內使用的 CLI 呼叫字首（Bash 語法），固定指向這次安裝的執行環境與 HANDS_HOME。"""
    exe_name = "hands.exe" if os.name == "nt" else "hands"
    interpreter = Path(python or sys.executable)
    exe = interpreter.with_name(exe_name)
    if exe.exists():
        prefix = f'"{posix(exe)}"'
    else:
        prefix = f'"{posix(interpreter)}" -m hands'
    return f'{prefix} --home "{posix(layout.root)}"'


def render_variables(layout: HomeLayout, skills_dir: Path, python: str | None = None, tool_dir: Path | None = None) -> dict[str, str]:
    return {
        "TOOL_DIR": posix(tool_dir) if tool_dir else "",
        "HANDS_CLI": cli_command(layout, python),
        "HANDS_HOME": posix(layout.root),
        "HANDS_TMP": posix(layout.tmp_dir),
        "SKILLS_DIR": posix(skills_dir),
        "HANDS_VERSION": __version__,
    }


def render(text: str, variables: dict[str, str]) -> str:
    for key, value in variables.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def discover(source_root: Path) -> list[dict[str, Any]]:
    found = []
    for group in GROUPS:
        group_dir = source_root / group
        if not group_dir.is_dir():
            continue
        for skill_dir in sorted(p for p in group_dir.iterdir() if p.is_dir()):
            if (skill_dir / "SKILL.md").exists():
                found.append({"name": skill_dir.name, "group": group, "dir": skill_dir, "target": PREFIX + skill_dir.name})
    return found


def _source_files(skill_dir: Path, variables: dict[str, str]) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for path in sorted(skill_dir.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        rel = posix(path.relative_to(skill_dir))
        data = path.read_bytes()
        if path.suffix.lower() in TEXT_SUFFIXES:
            data = render(data.decode("utf-8"), variables).replace("\r\n", "\n").encode("utf-8")
        files[rel] = data
    return files


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.hands.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def install_skills(layout: HomeLayout, source_root: Path, skills_dir: Path, variables: dict[str, str]) -> dict[str, Any]:
    manifest_path = layout.installed_skills_file
    manifest = read_json(manifest_path) if manifest_path.exists() else {}
    recorded_skills: dict[str, Any] = manifest.get("skills", {})
    result: dict[str, Any] = {"installed": [], "updated": [], "unchanged": [], "conflicts": [], "removed": [], "skills": []}
    new_manifest: dict[str, Any] = {}
    updates_dir = layout.state_dir / "skill-updates"

    for skill in discover(source_root):
        target_name = skill["target"]
        target_dir = skills_dir / target_name
        recorded = recorded_skills.get(target_name, {}).get("files", {})
        files = _source_files(skill["dir"], variables)
        kept: dict[str, str] = {}
        statuses = []
        for rel, data in files.items():
            path = target_dir / rel
            new_sha = _sha(data)
            if not path.exists():
                _write(path, data)
                kept[rel] = new_sha
                statuses.append("installed")
                continue
            current_sha = _sha(path.read_bytes())
            if current_sha == new_sha:
                kept[rel] = new_sha
                statuses.append("unchanged")
            elif recorded.get(rel) == current_sha:
                _write(path, data)
                kept[rel] = new_sha
                statuses.append("updated")
            else:
                # 使用者修改過，或不是本工具安裝的同名檔：不覆蓋，新版另存供比對。
                _write(updates_dir / target_name / rel, data)
                if rel in recorded:
                    kept[rel] = recorded[rel]
                statuses.append("conflict")
                result["conflicts"].append(
                    {
                        "skill": target_name,
                        "file": rel,
                        "path": str(path),
                        "new_version": str(updates_dir / target_name / rel),
                        "reason": "使用者已修改" if rel in recorded else "目標已有不是本工具記錄的同名檔案",
                    }
                )
        for rel, old_sha in recorded.items():
            if rel in files:
                continue
            path = target_dir / rel
            if path.exists() and _sha(path.read_bytes()) == old_sha:
                path.unlink()
                result["removed"].append(f"{target_name}/{rel}")
            elif path.exists():
                result["conflicts"].append(
                    {"skill": target_name, "file": rel, "path": str(path), "reason": "新版已移除此檔，但使用者修改過，保留未刪"}
                )
        if "conflict" in statuses:
            overall = "conflict"
        elif "installed" in statuses and all(s == "installed" for s in statuses):
            overall = "installed"
        elif any(s in ("installed", "updated") for s in statuses):
            overall = "updated"
        else:
            overall = "unchanged"
        bucket = {"installed": "installed", "updated": "updated", "unchanged": "unchanged", "conflict": None}[overall]
        if bucket:
            result[bucket].append(target_name)
        result["skills"].append({"name": target_name, "group": skill["group"], "status": overall, "path": str(target_dir)})
        new_manifest[target_name] = {"source": f"{skill['group']}/{skill['name']}", "files": kept}

    atomic_write_json(
        manifest_path,
        {"tool_version": __version__, "updated_at": utcnow_iso(), "skills_dir": str(skills_dir), "skills": new_manifest},
    )
    return result
