"""服務程序入口：python -m hands.api.server [--home HANDS_HOME]

由管理 CLI 按需在背景啟動（使用者不必手動開 server），單一程序、單一 worker，
程序內管理快取、SQLite 連線與同步工作者。
"""

from __future__ import annotations

import argparse
import logging
import os
import secrets
import socket
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn

from .. import API_VERSION, __version__
from ..about import collect as collect_about
from ..config import load_config
from ..core.service import HandsCore
from ..errors import HandsError
from ..paths import HomeLayout, hands_home
from ..storage import schema
from ..sync.worker import SyncWorker
from ..util import atomic_write_json, read_json, utcnow_iso
from .app import create_app

log = logging.getLogger("hands.server")


def setup_logging(layout: HomeLayout) -> None:
    layout.logs_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(layout.service_log, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def bind_socket(host: str, port: int) -> socket.socket:
    """先綁定設定的連接埠；被占用時改用系統分配的空閒埠（實際埠寫入 service.json）。"""
    last_error: OSError | None = None
    for candidate in ([port, 0] if port else [0]):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, candidate))
            return sock
        except OSError as exc:
            last_error = exc
            sock.close()
            if candidate:
                log.warning("連接埠 %s 無法使用（%s），改用系統分配的連接埠", candidate, exc)
    raise last_error or OSError("無法綁定連接埠")


def build_sync_worker(layout: HomeLayout, config: dict) -> SyncWorker | None:
    sync_cfg = config["sync"]
    repo_dir = config.get("memory_repo_dir")
    if not sync_cfg.get("enabled", True) or not repo_dir:
        return None
    if not Path(repo_dir).exists():
        log.warning("資料專案 %s 不存在，同步停用", repo_dir)
        return None
    return SyncWorker(
        db_path=layout.db_path,
        repo_dir=Path(repo_dir),
        state_file=layout.sync_state_file,
        lock_file=layout.sync_lock,
        branch=config.get("memory_branch") or "main",
        push_enabled=bool(sync_cfg.get("push", True)),
        debounce=float(sync_cfg.get("debounce_seconds", 1.0)),
        retry_initial=float(sync_cfg.get("retry_initial_seconds", 30)),
        retry_max=float(sync_cfg.get("retry_max_seconds", 900)),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hands-server")
    parser.add_argument("--home", help="HANDS_HOME（預設 ~/.hands）")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    args = parser.parse_args(argv)

    layout = HomeLayout(Path(args.home).resolve() if args.home else hands_home())
    layout.ensure_dirs()
    setup_logging(layout)
    config = load_config(layout)
    if not layout.db_path.exists():
        log.error("找不到工作庫 %s，請先執行安裝", layout.db_path)
        return 2
    try:
        checked = schema.ensure_current(layout.db_path, layout.backup_dir)
        if checked.get("migrated"):
            log.info("工作庫已遷移：%s（遷移前備份：%s）", checked["migrated"], checked.get("backup"))
    except HandsError as exc:
        log.error("工作庫無法使用：%s", exc.message)
        return 3

    sync_worker = build_sync_worker(layout, config)
    core = HandsCore(layout.db_path, on_change=sync_worker.request if sync_worker else None)
    try:
        pruned = core.prune_ops()
        log.info("清理過期的重送／計次紀錄：%s", pruned)
    except HandsError as exc:
        log.warning("清理過期紀錄失敗：%s", exc.message)

    host = args.host or config["service"]["host"]
    port = args.port if args.port is not None else int(config["service"]["port"])
    sock = bind_socket(host, port)
    actual_port = sock.getsockname()[1]
    token = secrets.token_urlsafe(24)
    holder: dict[str, uvicorn.Server] = {}

    def request_shutdown() -> None:
        server = holder.get("server")
        if server is not None:
            server.should_exit = True

    app = create_app(
        core,
        sync=sync_worker,
        admin_token=token,
        on_shutdown_request=request_shutdown,
        about=lambda: collect_about(layout, config),
    )
    info = {
        "pid": os.getpid(),
        "host": host,
        "port": actual_port,
        "base_url": f"http://{host}:{actual_port}",
        "version": __version__,
        "api_version": API_VERSION,
        "started_at": utcnow_iso(),
        "home": str(layout.root),
        "db_path": str(layout.db_path),
        "python": sys.executable,
        "token": token,
    }
    atomic_write_json(layout.service_file, info)
    if sync_worker is not None:
        sync_worker.start()
    log.info("hands 服務啟動：%s（pid %s，版本 %s）", info["base_url"], info["pid"], __version__)
    server = uvicorn.Server(
        uvicorn.Config(app, log_config=None, access_log=False, timeout_graceful_shutdown=5, workers=1)
    )
    holder["server"] = server
    try:
        server.run(sockets=[sock])
    finally:
        if sync_worker is not None:
            sync_worker.stop(flush=True, timeout=30)
        try:
            current = read_json(layout.service_file) if layout.service_file.exists() else None
            if current and current.get("pid") == os.getpid():
                layout.service_file.unlink(missing_ok=True)
        except (OSError, ValueError):
            pass
        log.info("hands 服務已停止（pid %s）", os.getpid())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
