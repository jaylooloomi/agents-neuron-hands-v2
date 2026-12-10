"""~/.hands/config.json 的讀寫。

使用者設定優先：重跑安裝只補缺少的欄位，不覆寫已存在的值。
"""

from __future__ import annotations

import copy
import json
from typing import Any

from .errors import SetupError
from .paths import DEFAULT_MEMORY_REMOTE, HomeLayout, default_skills_dir
from .util import atomic_write_json

CONFIG_VERSION = 1
DEFAULT_PORT = 48731


def default_config() -> dict[str, Any]:
    return {
        "config_version": CONFIG_VERSION,
        "tool_dir": None,
        "memory_repo_dir": None,
        "memory_remote": DEFAULT_MEMORY_REMOTE,
        "memory_branch": "main",
        "skills_dir": str(default_skills_dir()),
        "service": {
            "host": "127.0.0.1",
            "port": DEFAULT_PORT,
            "start_timeout_seconds": 20,
        },
        "sync": {
            "enabled": True,
            "push": True,
            "debounce_seconds": 1.0,
            "retry_initial_seconds": 30,
            "retry_max_seconds": 900,
        },
    }


def merge_missing(current: dict, defaults: dict, prefix: str = "") -> tuple[dict, list[str]]:
    """把 defaults 中缺少的鍵補進 current；回傳 (合併結果, 補上的鍵路徑)。不覆寫既有值。"""
    merged = copy.deepcopy(current)
    added: list[str] = []
    for key, value in defaults.items():
        path = f"{prefix}{key}"
        if key not in merged:
            merged[key] = copy.deepcopy(value)
            added.append(path)
        elif isinstance(value, dict) and isinstance(merged[key], dict):
            merged[key], sub_added = merge_missing(merged[key], value, prefix=f"{path}.")
            added.extend(sub_added)
    return merged, added


def read_config_file(layout: HomeLayout) -> dict | None:
    if not layout.config_file.exists():
        return None
    try:
        with open(layout.config_file, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise SetupError(f"無法讀取設定檔 {layout.config_file}：{exc}") from exc
    if not isinstance(data, dict):
        raise SetupError(f"設定檔 {layout.config_file} 不是 JSON 物件。")
    return data


def load_config(layout: HomeLayout) -> dict[str, Any]:
    """讀取設定並以預設值補齊缺少欄位（只在記憶體中補，不寫回檔案）。"""
    current = read_config_file(layout) or {}
    merged, _ = merge_missing(current, default_config())
    return merged


def write_config(layout: HomeLayout, config: dict[str, Any]) -> None:
    atomic_write_json(layout.config_file, config)
