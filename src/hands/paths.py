"""本機路徑配置。

~/.hands/
├─ config.json
├─ runtime/      # Python 虛擬環境（安裝時建立）
├─ data/
│  ├─ hands.sqlite   # 正式工作庫
│  └─ backup/        # 遷移或還原前的備份，不自動刪除
├─ state/        # 服務、同步、安裝收據等運作狀態（不進 Git）
├─ logs/
└─ tmp/

HANDS_HOME 環境變數可改變根目錄，測試與驗收用它隔離資料。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_TOOL_REMOTE = "https://github.com/jaylooloomi/agents-neuron-hands-v2.git"
DEFAULT_MEMORY_REMOTE = "https://github.com/jaylooloomi/agents-neuron-hands-memory-v2.git"
MEMORY_REPO_DIRNAME = "agents-neuron-hands-memory-v2"
TOOL_REPO_DIRNAME = "agents-neuron-hands-v2"


def hands_home() -> Path:
    env = os.environ.get("HANDS_HOME")
    if env:
        return Path(env).expanduser().resolve()
    return Path.home() / ".hands"


def claude_config_dir() -> Path:
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    if env:
        return Path(env).expanduser().resolve()
    return Path.home() / ".claude"


def default_skills_dir() -> Path:
    return claude_config_dir() / "skills"


def default_projects_root() -> Path:
    """專案預設放 D:/git/；沒有 D: 的電腦改用 ~/hands/projects/。"""
    if os.name == "nt" and Path("D:/").exists():
        return Path("D:/git")
    return Path.home() / "hands" / "projects"


def venv_python(runtime_dir: Path) -> Path:
    if os.name == "nt":
        return runtime_dir / "Scripts" / "python.exe"
    return runtime_dir / "bin" / "python"


def venv_hands_cli(runtime_dir: Path) -> Path:
    if os.name == "nt":
        return runtime_dir / "Scripts" / "hands.exe"
    return runtime_dir / "bin" / "hands"


@dataclass(frozen=True)
class HomeLayout:
    root: Path

    @classmethod
    def current(cls) -> "HomeLayout":
        return cls(hands_home())

    @property
    def config_file(self) -> Path:
        return self.root / "config.json"

    @property
    def runtime_dir(self) -> Path:
        return self.root / "runtime"

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "hands.sqlite"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backup"

    @property
    def state_dir(self) -> Path:
        return self.root / "state"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    @property
    def tmp_dir(self) -> Path:
        return self.root / "tmp"

    @property
    def service_file(self) -> Path:
        return self.state_dir / "service.json"

    @property
    def service_lock(self) -> Path:
        return self.state_dir / "service.lock"

    @property
    def sync_state_file(self) -> Path:
        return self.state_dir / "sync-state.json"

    @property
    def sync_lock(self) -> Path:
        return self.state_dir / "sync.lock"

    @property
    def installed_skills_file(self) -> Path:
        return self.state_dir / "installed-skills.json"

    @property
    def install_receipt_file(self) -> Path:
        return self.state_dir / "install-receipt.json"

    @property
    def service_log(self) -> Path:
        return self.logs_dir / "service.log"

    def ensure_dirs(self) -> list[str]:
        created = []
        for directory in (self.root, self.data_dir, self.state_dir, self.logs_dir, self.tmp_dir):
            if not directory.exists():
                directory.mkdir(parents=True, exist_ok=True)
                created.append(str(directory))
        return created
