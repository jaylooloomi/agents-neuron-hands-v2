"""Git 操作小工具。背景執行時禁止互動式認證提示，失敗如實回報。"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GitResult:
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    @property
    def output(self) -> str:
        return (self.stdout + "\n" + self.stderr).strip()


def git_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"  # 不在背景程序中等待帳密輸入
    env["GCM_INTERACTIVE"] = "never"  # Git Credential Manager 不彈出視窗
    env["LC_ALL"] = "C"  # 錯誤訊息固定英文，方便分類
    env["LANG"] = "C"
    return env


def run_git(repo: Path | str | None, *args: str, timeout: float = 120.0) -> GitResult:
    command = ["git"]
    if repo is not None:
        command += ["-C", str(repo)]
    command += list(args)
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=git_env(),
            stdin=subprocess.DEVNULL,
            # 服務在背景（沒有主控台）時，git 也不要跳出視窗
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except FileNotFoundError:
        return GitResult(127, "", "找不到 git 執行檔")
    except subprocess.TimeoutExpired:
        return GitResult(124, "", f"git {' '.join(args[:2])} 執行逾時（{timeout:.0f} 秒）")
    return GitResult(completed.returncode, completed.stdout.strip(), completed.stderr.strip())


def is_repo(path: Path) -> bool:
    if not path.exists():
        return False
    result = run_git(path, "rev-parse", "--show-toplevel", timeout=20)
    if not result.ok:
        return False
    return Path(result.stdout).resolve() == path.resolve()


def current_branch(repo: Path) -> str | None:
    result = run_git(repo, "symbolic-ref", "--short", "HEAD", timeout=20)
    return result.stdout if result.ok else None


def head_commit(repo: Path) -> str | None:
    result = run_git(repo, "rev-parse", "--verify", "--quiet", "HEAD", timeout=20)
    return result.stdout if result.ok and result.stdout else None


def remote_url(repo: Path, name: str = "origin") -> str | None:
    result = run_git(repo, "remote", "get-url", name, timeout=20)
    return result.stdout if result.ok else None


def normalize_remote(url: str | None) -> str | None:
    """把 https／ssh／本機路徑形式的遠端統一成可比較的字串。"""
    if not url:
        return None
    text = url.strip()
    ssh = re.match(r"^[\w.-]+@([\w.-]+):(.+)$", text)
    if ssh:
        text = f"https://{ssh.group(1)}/{ssh.group(2)}"
    text = re.sub(r"^ssh://[\w.-]+@", "https://", text)
    if re.match(r"^[a-z]+://", text, re.IGNORECASE):
        scheme, rest = text.split("://", 1)
        host, _, path = rest.partition("/")
        host = host.split("@")[-1].lower()
        path = path.rstrip("/")
        if path.endswith(".git"):
            path = path[:-4]
        return f"{scheme.lower()}://{host}/{path}"
    path = Path(text).expanduser()
    try:
        path = path.resolve()
    except OSError:
        pass
    normalized = str(path).replace("\\", "/").rstrip("/")
    if normalized.endswith(".git"):
        normalized = normalized[:-4]
    return normalized.lower() if os.name == "nt" else normalized


FALLBACK_NAME = "hands-sync"
FALLBACK_EMAIL = "hands-sync@localhost"


def _identity(repo: Path) -> tuple[str, str] | None:
    name = run_git(repo, "config", "user.name", timeout=20)
    email = run_git(repo, "config", "user.email", timeout=20)
    if name.ok and name.stdout and email.ok and email.stdout:
        return name.stdout, email.stdout
    return None


def has_identity(repo: Path) -> bool:
    return _identity(repo) is not None


def identity_args(repo: Path) -> list[str]:
    if has_identity(repo):
        return []
    return ["-c", f"user.name={FALLBACK_NAME}", "-c", f"user.email={FALLBACK_EMAIL}"]


def commit_name(repo: Path) -> str:
    """提交快照時用的作者名稱：資料專案有 Git 身分就用它，否則是 hands-sync（和 identity_args 同一個判斷）。"""
    identity = _identity(repo)
    return identity[0] if identity else FALLBACK_NAME


_SCP_REMOTE = re.compile(r"^(?:[\w.-]+@)?([\w-]+(?:\.[\w-]+)+):(?!//)(.+)$")
_URL_REMOTE = re.compile(r"^([a-z][a-z0-9+.-]*)://(.*)$", re.IGNORECASE)


def remote_parts(url: str | None) -> dict[str, str | None] | None:
    """把遠端網址拆成主機、帳號與儲存庫名稱，給畫面顯示（frontendspec 13.6）。

    不保留帳號密碼、連接埠與完整網址。本機路徑（含 file://）沒有主機與帳號；沒有網址時回傳 None。
    """
    text = (url or "").strip()
    if not text:
        return None
    host: str | None = None
    full = _URL_REMOTE.match(text)
    scp = None if full else _SCP_REMOTE.match(text)
    if full and full.group(1).lower() != "file":
        authority, _, path = full.group(2).partition("/")
        host = authority.rsplit("@", 1)[-1]  # 去掉帳號密碼
        host = host.split("]", 1)[0] + "]" if host.startswith("[") else host.split(":", 1)[0]  # 去掉連接埠
    elif full:
        path = full.group(2)
    elif scp:
        host, path = scp.group(1), scp.group(2)
    else:
        path = text  # 本機路徑；主機名稱要有點，所以 Windows 的磁碟代號不會被當成主機
    parts = [part for part in re.split(r"[\\/]+", path) if part]
    name = parts[-1] if parts else None
    if name and name.lower().endswith(".git"):
        name = name[:-4]
    return {
        "host": host.lower() if host else None,
        "owner": parts[-2] if host and len(parts) >= 2 else None,
        "name": name or None,
    }


def commit_paths(repo: Path, paths: list[str], message: str) -> tuple[str | None, str | None]:
    """只提交指定路徑（不碰使用者在資料專案的其他變更）。回傳 (commit, 錯誤)；沒有變更時 commit 為 None。"""
    add = run_git(repo, "add", "--", *paths, timeout=60)
    if not add.ok:
        return None, f"git add 失敗：{add.output}"
    diff = run_git(repo, "diff", "--cached", "--quiet", "--", *paths, timeout=60)
    if diff.returncode == 0:
        return None, None
    commit = run_git(repo, *identity_args(repo), "commit", "--no-verify", "-q", "-m", message, "--", *paths, timeout=60)
    if not commit.ok:
        return None, f"git commit 失敗：{commit.output}"
    return head_commit(repo), None


def classify_push_error(output: str) -> tuple[str, str]:
    text = output.lower()
    if "non-fast-forward" in text or "fetch first" in text or ("[rejected]" in text and "remote rejected" not in text):
        return (
            "remote_diverged",
            "遠端有本機沒有的提交（可能是另一台電腦寫入），不強制推送；請先決定跨機資料如何處理。",
        )
    if "authentication" in text or "permission denied" in text or " 403" in text or "could not read username" in text:
        return "auth", "遠端拒絕認證或沒有權限；請確認 Git 認證後再補推。"
    if "could not resolve host" in text or "failed to connect" in text or "unable to access" in text:
        return "offline", "無法連線到遠端，已保留本機成果，稍後自動補推。"
    if (
        "repository not found" in text
        or "does not appear to be a git repository" in text
        or "no such file" in text
        or "not found" in text
    ):
        return "remote_missing", "找不到遠端倉庫；請確認資料專案遠端設定。"
    return "push_failed", "推送失敗，已保留本機成果，稍後自動補推。"


def push(repo: Path, remote: str, branch: str, timeout: float = 120.0) -> GitResult:
    return run_git(repo, "push", "--porcelain", "-u", remote, f"HEAD:refs/heads/{branch}", timeout=timeout)


def ahead_count(repo: Path, remote: str, branch: str) -> int | None:
    """本機領先遠端追蹤分支的提交數；從未推送過時回傳 None。"""
    tracking = run_git(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/{remote}/{branch}", timeout=20)
    if not tracking.ok or not tracking.stdout:
        return None
    count = run_git(repo, "rev-list", "--count", f"refs/remotes/{remote}/{branch}..HEAD", timeout=20)
    return int(count.stdout) if count.ok and count.stdout.isdigit() else None
