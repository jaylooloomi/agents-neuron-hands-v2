from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from hands.core.service import HandsCore  # noqa: E402
from hands.storage import schema  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate_env(tmp_path, monkeypatch):
    """每個測試都用獨立的 HANDS_HOME 與 Claude 設定目錄，不碰使用者真實環境。"""
    monkeypatch.setenv("HANDS_HOME", str(tmp_path / "hands-home"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-config"))


@pytest.fixture
def db_path(tmp_path) -> Path:
    path = tmp_path / "data" / "hands.sqlite"
    schema.initialize(path)
    return path


@pytest.fixture
def core(db_path) -> HandsCore:
    return HandsCore(db_path)


def rid() -> str:
    return str(uuid.uuid4())
