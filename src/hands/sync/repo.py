"""資料專案（hands-memory v2）的辨識、連接、clone 與初始化。

規則（S01 已確認）：
- 本機已有資料專案：連接使用，保留既有資料，不覆蓋、不清空。
- 本機沒有：從指定遠端 clone。
- 指定路徑已有其他內容、無法辨識或無法取得遠端：停止這一步並回報，不自行替換或另造資料。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..errors import SetupError
from ..util import atomic_write_text
from . import git

README = """# agents-neuron-hands-memory-v2

這是 Agents Neuron Hands v2（hands）的資料專案，保存使用者沉澱的經驗、習慣與流程／SOP 的一致資料庫快照。

- `snapshots/hands.sqlite`：本機正式工作庫 `~/.hands/data/hands.sqlite` 的一致快照（SQLite 線上備份），由 hands 在每次保存成功後自動產生、commit、push。
- `snapshots/manifest.json`：快照格式版本、資料版本、sha256 與各表筆數，與快照檔對應同一個資料版本。
- `exports/`：保留給未來的可讀 Markdown 匯出，目前未使用。

注意：

- 快照是本機正式資料的衍生版本，不是可以直接編輯的資料庫；請勿手動修改或把它當作服務的工作庫。
- 第一階段以單機寫入設計；Git 不負責合併多台電腦各自修改的 SQLite。
- 新電腦沒有本機工作庫時，hands 安裝程序會從這裡的快照還原。
"""

GITIGNORE = """# SQLite 伴隨檔與暫存檔不進 Git
*.sqlite-wal
*.sqlite-shm
*.sqlite-journal
*.tmp
"""

GITATTRIBUTES = """*.sqlite binary
"""


def _is_empty_dir(path: Path) -> bool:
    return path.is_dir() and not any(path.iterdir())


def recognize(repo_dir: Path, expected_remote: str | None) -> dict[str, Any]:
    """判斷路徑上的內容是否為可連接的資料專案。不修改任何檔案。"""
    if not repo_dir.exists():
        return {"state": "missing"}
    if _is_empty_dir(repo_dir):
        return {"state": "empty_dir"}
    if not git.is_repo(repo_dir):
        return {"state": "unrecognized", "reason": "路徑已有內容，但不是 Git 倉庫"}
    origin = git.remote_url(repo_dir)
    has_marker = (repo_dir / "snapshots").exists() or "memory" in repo_dir.name.lower()
    matches = expected_remote is not None and git.normalize_remote(origin) == git.normalize_remote(expected_remote)
    if matches or (origin is None and has_marker):
        return {"state": "repo", "origin": origin, "remote_matches": matches}
    if has_marker:
        return {
            "state": "repo",
            "origin": origin,
            "remote_matches": False,
            "warning": f"資料專案的 origin（{origin}）與設定的遠端（{expected_remote}）不同；沿用既有設定，未修改。",
        }
    return {"state": "unrecognized", "reason": f"是 Git 倉庫但無法辨識為資料專案（origin：{origin}）"}


def clone(remote: str, repo_dir: Path) -> None:
    repo_dir.parent.mkdir(parents=True, exist_ok=True)
    result = git.run_git(None, "clone", remote, str(repo_dir), timeout=600)
    if not result.ok:
        raise SetupError(f"無法 clone 資料專案 {remote}：{result.output}")


def ensure_structure(repo_dir: Path, branch: str) -> dict[str, Any]:
    """空的資料專案補上 README／.gitignore／.gitattributes 並提交；已有內容只補缺少的檔案說明，不改既有檔案。"""
    actions: list[str] = []
    head = git.head_commit(repo_dir)
    current = git.current_branch(repo_dir)
    if head is None and current != branch:
        # 尚無任何提交時，把未誕生的分支改成設定的分支名稱。
        result = git.run_git(repo_dir, "symbolic-ref", "HEAD", f"refs/heads/{branch}")
        if not result.ok:
            raise SetupError(f"無法設定資料專案分支 {branch}：{result.output}")
        actions.append(f"set_branch:{branch}")
        current = branch
    if head is not None and current != branch:
        raise SetupError(
            f"資料專案目前在分支 {current}，設定要求 {branch}；為避免寫錯分支，請先切換或修改設定。"
        )
    created: list[str] = []
    for name, content in (("README.md", README), (".gitignore", GITIGNORE), (".gitattributes", GITATTRIBUTES)):
        path = repo_dir / name
        if not path.exists():
            atomic_write_text(path, content)
            created.append(name)
    (repo_dir / "snapshots").mkdir(exist_ok=True)
    if created:
        commit, error = git.commit_paths(repo_dir, created, "初始化 hands-memory v2 資料專案結構")
        if error:
            raise SetupError(error)
        actions.append("init_files:" + ",".join(created))
    return {"actions": actions, "branch": current}
