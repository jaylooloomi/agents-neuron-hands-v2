"""服務按需啟動（S01／D24）：CLI 檢查本機服務，已運行就沿用，未運行才在背景啟動。

- 以 state/service.lock 檔案鎖避免多個 CLI 同時啟動多個服務。
- 判定「是本工具、本 HANDS_HOME 的服務」：service.json 的 pid 與健康檢查回報的 pid、工作庫路徑一致。
- 工具更新後版本不同時，先請舊服務關閉再啟動新版。
- 服務未就緒不宣稱成功；啟動失敗時附上錯誤記錄的尾端。
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import __version__
from ..errors import SetupError
from ..paths import HomeLayout
from ..sync.filelock import FileLock
from ..util import read_json
from . import client

STDERR_LOG = "service-stderr.log"


def read_info(layout: HomeLayout) -> dict[str, Any] | None:
    if not layout.service_file.exists():
        return None
    try:
        data = read_json(layout.service_file)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("base_url") else None


def public_info(info: dict[str, Any] | None) -> dict[str, Any] | None:
    if info is None:
        return None
    return {k: v for k, v in info.items() if k != "token"}


def probe(info: dict[str, Any], timeout: float = 2.0) -> dict[str, Any] | None:
    try:
        status, body = client.request(info["base_url"], "GET", "/v1/health", timeout=timeout)
    except client.ServiceUnavailable:
        return None
    return body if status == 200 and body.get("service") == "hands" else None


def _same_path(a: str | None, b: Path) -> bool:
    if not a:
        return False
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(str(b)))


def is_ours(info: dict[str, Any], health: dict[str, Any] | None, layout: HomeLayout) -> bool:
    return bool(health) and health.get("pid") == info.get("pid") and _same_path(health.get("db_path"), layout.db_path)


def pid_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5  # 拒絕存取代表程序存在
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def process_started_at(pid: int) -> float | None:
    """程序建立時間（Unix 秒）；無法取得時回傳 None。"""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = kernel32.OpenProcess(0x1000, False, int(pid))
            if not handle:
                return None
            try:
                times = [wintypes.FILETIME() for _ in range(4)]
                if not kernel32.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
                    return None
                created = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
                return (created - 116444736000000000) / 1e7
            finally:
                kernel32.CloseHandle(handle)
        stat = Path(f"/proc/{int(pid)}/stat").read_text()
        ticks = int(stat.rsplit(")", 1)[1].split()[19])
        boot = next(int(line.split()[1]) for line in Path("/proc/stat").read_text().splitlines() if line.startswith("btime "))
        return boot + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration, AttributeError):
        return None


def _iso_seconds(value: Any) -> float | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def service_pid_alive(info: dict[str, Any]) -> bool:
    """service.json 記錄的程序是否還在，且仍是當初寫入 service.json 的那個程序。

    電腦重開或服務當掉後 service.json 會留下，pid 可能已被其他程序重用。服務程序一定在寫入
    service.json（started_at）之前建立；建立時間晚於 started_at 就是別的程序，不能等待或結束它。
    """
    pid = info.get("pid")
    if not pid_alive(pid):
        return False
    created = process_started_at(int(pid))
    recorded = _iso_seconds(info.get("started_at"))
    if created is None or recorded is None:
        return True  # 無法判斷時保守視為仍在運行
    return created <= recorded + 2.0


def _tail(path: Path, limit: int = 1500) -> str:
    try:
        data = path.read_bytes()[-limit:]
    except OSError:
        return ""
    return data.decode("utf-8", errors="replace").strip()


def _windowless(python: str) -> str:
    """Windows 上改用同目錄的 pythonw.exe。

    虛擬環境的 python.exe 只是轉接器，會再啟動真正的直譯器；即使轉接器以 DETACHED_PROCESS 啟動，
    直譯器仍會被配到一個新的主控台而跳出黑色視窗。pythonw.exe 不需要主控台，就不會有視窗。
    """
    if os.name != "nt":
        return python
    path = Path(python)
    if path.name.lower() == "python.exe":
        windowless = path.with_name("pythonw.exe")
        if windowless.exists():
            return str(windowless)
    return python


def spawn(layout: HomeLayout, python: str | None = None) -> subprocess.Popen:
    """在背景啟動服務程序，與目前終端機／宿主命令脫離。"""
    layout.ensure_dirs()
    args = [_windowless(python or sys.executable), "-m", "hands.api.server", "--home", str(layout.root)]
    stderr = open(layout.logs_dir / STDERR_LOG, "ab")
    kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": stderr,
        "close_fds": True,
        "cwd": str(layout.root),
    }
    try:
        if os.name == "nt":
            flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            try:
                # 宿主若以 Job Object 管理命令，盡量脫離，避免命令結束時服務被一併結束。
                return subprocess.Popen(args, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **kwargs)
            except OSError:
                return subprocess.Popen(args, creationflags=flags, **kwargs)
        return subprocess.Popen(args, start_new_session=True, **kwargs)
    finally:
        stderr.close()


def _request_shutdown(info: dict[str, Any]) -> bool:
    token = info.get("token")
    if not token:
        return False
    try:
        status, _ = client.request(info["base_url"], "POST", "/v1/admin/shutdown", headers={"X-Hands-Token": token}, timeout=5)
    except client.ServiceUnavailable:
        return False
    return status == 200


def _wait_exit(pid: int | None, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not pid_alive(pid):
            return True
        time.sleep(0.1)
    return not pid_alive(pid)


def ensure(layout: HomeLayout, config: dict[str, Any]) -> dict[str, Any]:
    """確保服務在運行並回傳連線資訊（含 state：reused／started／restarted）。"""
    timeout = float(config.get("service", {}).get("start_timeout_seconds", 20))
    info = read_info(layout)
    if info:
        health = probe(info)
        if is_ours(info, health, layout) and health.get("version") == __version__:
            return {**info, "state": "reused"}

    with FileLock(layout.service_lock, timeout=timeout + 30):
        state = "started"
        info = read_info(layout)
        if info:
            health = probe(info)
            if not health and service_pid_alive(info):
                # 程序還在但沒有回應：可能剛啟動，等到逾時為止。
                deadline = time.monotonic() + timeout
                while not health and time.monotonic() < deadline and service_pid_alive(info):
                    time.sleep(0.2)
                    health = probe(info)
                if not health and service_pid_alive(info):
                    raise SetupError(
                        f"服務程序（pid {info.get('pid')}）存在但沒有回應；請查看 {layout.service_log}，"
                        "必要時執行 hands service stop --force 後重試。"
                    )
            if is_ours(info, health, layout):
                if health.get("version") == __version__:
                    return {**info, "state": "reused"}
                # 工具已更新：關閉舊版服務再啟動新版。
                _request_shutdown(info)
                if not _wait_exit(info.get("pid"), timeout):
                    raise SetupError(f"舊版服務（pid {info.get('pid')}，版本 {health.get('version')}）沒有在 {timeout:.0f} 秒內關閉。")
                state = "restarted"
            layout.service_file.unlink(missing_ok=True)

        if not layout.db_path.exists():
            raise SetupError(f"找不到工作庫 {layout.db_path}；請先執行 hands install。")
        proc = spawn(layout)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            info = read_info(layout)
            if info:
                health = probe(info)
                if is_ours(info, health, layout):
                    return {**info, "state": state}
            if proc.poll() is not None:
                detail = _tail(layout.logs_dir / STDERR_LOG) or _tail(layout.service_log)
                raise SetupError(f"服務啟動失敗（結束碼 {proc.returncode}）。{detail}")
            time.sleep(0.1)
        raise SetupError(f"服務在 {timeout:.0f} 秒內沒有就緒；請查看 {layout.service_log}。")


def stop(layout: HomeLayout, *, force: bool = False, timeout: float = 20.0) -> dict[str, Any]:
    info = read_info(layout)
    if not info:
        return {"stopped": False, "message": "服務沒有在運行。"}
    pid = info.get("pid")
    if not service_pid_alive(info):
        # 程序已結束，或 pid 已被其他程序重用：都不是本服務，只清除過期的 service.json。
        layout.service_file.unlink(missing_ok=True)
        return {"stopped": False, "message": "服務沒有在運行（已清除過期的 service.json）。"}
    requested = _request_shutdown(info)
    if requested and _wait_exit(pid, timeout):
        layout.service_file.unlink(missing_ok=True)
        return {"stopped": True, "pid": pid, "message": "服務已關閉（已完成待處理的同步）。"}
    if not force:
        return {"stopped": False, "pid": pid, "message": "服務沒有回應關閉要求；可用 --force 強制結束。"}
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError as exc:
        return {"stopped": False, "pid": pid, "message": f"無法結束程序：{exc}"}
    _wait_exit(pid, 10)
    layout.service_file.unlink(missing_ok=True)
    return {"stopped": True, "pid": pid, "forced": True, "message": "服務已強制結束（未完成的同步會在下次啟動時補做）。"}


def status(layout: HomeLayout) -> dict[str, Any]:
    info = read_info(layout)
    if not info:
        return {"running": False}
    health = probe(info)
    if not is_ours(info, health, layout):
        return {"running": False, "stale_service_file": True, "pid_alive": service_pid_alive(info)}
    return {
        "running": True,
        "base_url": info["base_url"],
        "pid": info["pid"],
        "version": health.get("version"),
        "version_matches": health.get("version") == __version__,
        "started_at": info.get("started_at"),
        "data_version": health.get("data_version"),
        "sync": health.get("sync"),
    }
