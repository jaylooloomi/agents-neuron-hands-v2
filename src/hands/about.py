"""這台電腦的 hands 資訊（GET /v1/about，frontendspec 13.6）：工作目錄、本機儲存與資料專案。

只讀，每次請求即時計算。遠端只拆成主機、帳號與儲存庫名稱，不回傳網址，網址裡的帳號密碼不會出現。
版本與資料版本由 API 從共用核心取得，不在這裡。
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from .paths import HomeLayout
from .sync import git

# 本機儲存不算執行環境（Python 虛擬環境），只算 hands 自己的資料、設定、記錄與暫存。
EXCLUDED_DIRS = ("runtime",)


def directory_bytes(root: Path, exclude: tuple[str, ...] = ()) -> int:
    """root 底下所有檔案的大小總和。不跟隨連結，略過讀不到的檔案；exclude 只看 root 的第一層資料夾。"""
    total = 0
    stack = [(Path(root), True)]
    while stack:
        current, top = stack.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if not (top and entry.name in exclude):
                        stack.append((Path(entry.path), False))
                elif entry.is_file(follow_symlinks=False):
                    total += entry.stat(follow_symlinks=False).st_size
            except OSError:
                continue
    return total


def storage(layout: HomeLayout) -> dict[str, int] | None:
    """工作目錄大小（不含執行環境），以及工作目錄所在磁碟的總容量與可用空間；讀不到磁碟時回傳 None。"""
    try:
        usage = shutil.disk_usage(layout.root)
    except OSError:
        return None
    return {
        "home_bytes": directory_bytes(layout.root, EXCLUDED_DIRS),
        "disk_total_bytes": usage.total,
        "disk_free_bytes": usage.free,
    }


def data_repo(repo_dir: str | None, branch: str) -> dict[str, Any] | None:
    """資料專案：資料夾、分支、遠端（主機／帳號／名稱）與快照提交者；沒有設定時回傳 None。"""
    if not repo_dir:
        return None
    path = Path(repo_dir)
    info: dict[str, Any] = {"path": str(path), "branch": branch, "remote": None, "commit_name": None}
    if git.is_repo(path):
        info["remote"] = git.remote_parts(git.remote_url(path))
        info["commit_name"] = git.commit_name(path)
    return info


def collect(layout: HomeLayout, config: dict[str, Any]) -> dict[str, Any]:
    return {
        "home": str(layout.root),
        "storage": storage(layout),
        "data_repo": data_repo(config.get("memory_repo_dir"), config.get("memory_branch") or "main"),
    }
