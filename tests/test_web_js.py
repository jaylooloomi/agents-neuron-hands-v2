"""網頁的純函式（文字處理、程式碼標亮、Markdown 解析、圖示資料）用 Node 內建測試執行；沒有 Node 時略過（E61）。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="沒有安裝 Node，略過網頁純函式測試")
def test_web_pure_functions_pass_node_tests():
    tests = sorted(str(path) for path in (ROOT / "tests" / "web").glob("*.test.mjs"))
    assert tests, "找不到 tests/web/*.test.mjs"
    result = subprocess.run(
        [NODE, "--test", *tests],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=ROOT,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
