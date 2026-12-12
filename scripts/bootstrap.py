#!/usr/bin/env python3
"""hands 一句話安裝的進入點（只用 Python 標準函式庫）。

在 hands 工具專案 checkout 中執行：

    python scripts/bootstrap.py [--home DIR] [--reinstall-runtime] [其他 hands install 參數…]

步驟：
1. 檢查 Python ≥ 3.11 與 git。
2. 若這個 HANDS_HOME 的服務正在運行，先請它關閉（Windows 會鎖住執行中的套件檔案；未完成的同步會先完成）。
3. 建立或沿用 <HANDS_HOME>/runtime 虛擬環境，安裝這個 checkout 的 hands 與相依套件（有 uv 就用 uv，否則用 pip）。
   安裝前先清掉 checkout 裡 setuptools 的 build/lib，原始碼已經刪除的檔案才不會被打包進去。
4. 執行 runtime 內的 `hands install --tool-dir <checkout> …`，輸出安裝回報；結束碼與 hands install 相同。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

MIN_PYTHON = (3, 11)
PACKAGE = "agents-neuron-hands-v2"


def say(message: str) -> None:
    print(f"[bootstrap] {message}", flush=True)


def fail(message: str, code: int = 1) -> int:
    print(f"[bootstrap] 錯誤：{message}", file=sys.stderr, flush=True)
    return code


def venv_python(runtime: Path) -> Path:
    return runtime / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def venv_hands(runtime: Path) -> Path:
    return runtime / ("Scripts/hands.exe" if os.name == "nt" else "bin/hands")


def stop_running_service(home: Path) -> None:
    info_file = home / "state" / "service.json"
    if not info_file.exists():
        return
    try:
        info = json.loads(info_file.read_text(encoding="utf-8"))
        request = urllib.request.Request(
            info["base_url"].rstrip("/") + "/v1/admin/shutdown",
            method="POST",
            headers={"X-Hands-Token": info.get("token", "")},
            data=b"",
        )
        urllib.request.urlopen(request, timeout=5).read()
    except Exception:
        return  # 服務沒有在運行或 service.json 已過期
    say("已請目前運行中的 hands 服務關閉，等待結束…")
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            urllib.request.urlopen(info["base_url"].rstrip("/") + "/v1/health", timeout=1).read()
        except Exception:
            time.sleep(0.5)  # 給程序釋放檔案的時間
            return
        time.sleep(0.3)
    say("服務沒有在 30 秒內結束；繼續安裝，若檔案被鎖住請稍後重跑。")


def run(command: list[str], **kwargs) -> int:
    say("執行：" + " ".join(f'"{c}"' if " " in c else c for c in command))
    return subprocess.call(command, **kwargs)


def clear_stale_build(tool_dir: Path) -> None:
    """清掉 setuptools 留在 checkout 裡的 build/lib。

    從 checkout 安裝時，setuptools 先把套件複製到 build/lib 再打包，但不會刪掉上次留下、原始碼已經移除的檔案，
    這些舊檔會跟著裝進去（實例：0.3.1 移除的 web/app.js）。build/ 列在 .gitignore，裡面只有建置產物。
    """
    stale = tool_dir / "build" / "lib"
    if stale.is_dir():
        say(f"清掉上次建置留下的 {stale}")
        shutil.rmtree(stale)


def install_package(uv: str | None, python: Path, tool_dir: Path) -> int:
    """把 checkout 的 hands 與相依套件裝進 runtime；回傳結束碼。"""
    clear_stale_build(tool_dir)
    if uv:
        return run([uv, "pip", "install", "--quiet", "--python", str(python), "--reinstall-package", PACKAGE, str(tool_dir)])
    code = run([str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", str(tool_dir)])
    if code == 0:
        # 同版本號時 pip 可能沿用舊檔：強制重裝工具本身（不動相依套件）。
        code = run([str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-deps", "--force-reinstall", str(tool_dir)])
    return code


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="hands 安裝進入點", add_help=True)
    parser.add_argument("--home", help="HANDS_HOME（預設 ~/.hands 或環境變數 HANDS_HOME）")
    parser.add_argument("--reinstall-runtime", action="store_true", help="刪除並重建 runtime 虛擬環境（不影響資料與設定）")
    parser.add_argument("--no-uv", action="store_true", help="即使有 uv 也改用 pip")
    args, passthrough = parser.parse_known_args(argv)

    if sys.version_info < MIN_PYTHON:
        return fail(f"需要 Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} 以上，目前是 {sys.version.split()[0]}（{sys.executable}）。")
    if not shutil.which("git"):
        return fail("找不到 git；請先安裝 Git。")
    tool_dir = Path(__file__).resolve().parents[1]
    if not (tool_dir / "pyproject.toml").exists() or not (tool_dir / "skills").is_dir():
        return fail(f"{tool_dir} 不是 hands 工具專案 checkout。")
    home = Path(args.home or os.environ.get("HANDS_HOME") or Path.home() / ".hands").expanduser().resolve()
    runtime = home / "runtime"
    say(f"工具專案：{tool_dir}")
    say(f"HANDS_HOME：{home}")

    stop_running_service(home)

    if args.reinstall_runtime and runtime.exists():
        say(f"重建執行環境：刪除 {runtime}（資料、設定與記錄不受影響）")
        shutil.rmtree(runtime)

    uv = None if args.no_uv else shutil.which("uv")
    python = venv_python(runtime)
    if not python.exists():
        home.mkdir(parents=True, exist_ok=True)
        if uv:
            code = run([uv, "venv", "--quiet", "--python", sys.executable, str(runtime)])
        else:
            code = run([sys.executable, "-m", "venv", str(runtime)])
        if code != 0 or not python.exists():
            return fail(f"無法建立虛擬環境 {runtime}。")
    else:
        say(f"沿用既有執行環境 {runtime}")

    code = install_package(uv, python, tool_dir)
    if code != 0:
        return fail("安裝 hands 套件失敗（請檢查網路與上方訊息）；既有資料與設定未被修改。")

    hands = venv_hands(runtime)
    command = [str(hands)] if hands.exists() else [str(python), "-m", "hands"]
    command += ["--home", str(home), "install", "--tool-dir", str(tool_dir), *passthrough]
    return run(command)


if __name__ == "__main__":
    raise SystemExit(main())
