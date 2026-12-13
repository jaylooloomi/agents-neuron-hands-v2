"""hands 管理 CLI。

  hands install          一句話安裝／重跑更新（保留既有資料與設定）
  hands service ensure   確保服務運行（已運行沿用，未運行在背景啟動）
  hands service status|stop
  hands status           設定、工作庫、服務與同步狀態
  hands sync             立即安排快照同步並等待結果
  hands call METHOD PATH 呼叫本機 HTTP API（自動按需啟動服務），供 skills 使用
  hands ui               打開唯讀網頁畫面（自動按需啟動服務）

所有命令都支援 --json；--home 可指定 HANDS_HOME（預設 ~/.hands）。
"""

from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from pathlib import Path
from typing import Any

from .. import API_VERSION, __version__
from ..config import load_config
from ..errors import HandsError
from ..paths import HomeLayout, hands_home
from ..storage import schema
from . import client, service

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_UNAVAILABLE = 3


def _setup_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _layout(args: argparse.Namespace) -> HomeLayout:
    return HomeLayout(Path(args.home).expanduser().resolve() if args.home else hands_home())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hands", description="Agents Neuron Hands v2 管理 CLI")
    parser.add_argument("--home", help="HANDS_HOME（預設 ~/.hands）")
    parser.add_argument("--json", action="store_true", help="以 JSON 輸出")
    parser.add_argument("--version", action="version", version=f"hands {__version__}（API v{API_VERSION}）")
    # --home／--json 放在子命令前後都可以（Agent 常寫成 hands status --json）。
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", default=argparse.SUPPRESS, help="HANDS_HOME（預設 ~/.hands）")
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="以 JSON 輸出")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("install", parents=[common], help="安裝或重跑更新（保留既有資料與設定）")
    p.add_argument("--tool-dir", help="hands 工具專案 checkout（預設自動偵測）")
    p.add_argument("--projects-root", help="專案根目錄（預設 D:/git，沒有 D: 時 ~/hands/projects）")
    p.add_argument("--memory-dir", help="資料專案本機路徑（預設 <projects-root>/agents-neuron-hands-memory-v2）")
    p.add_argument("--memory-remote", help="資料專案 Git 遠端（預設正式 v2 遠端）")
    p.add_argument("--skills-dir", help="skills 安裝目錄（預設 ~/.claude/skills）")
    p.add_argument("--service-port", type=int, help="新設定使用的服務連接埠（0 表示自動分配）")
    p.add_argument("--no-service", action="store_true", help="不啟動服務")
    p.add_argument("--sync-wait", type=float, default=20.0, help="等待首次同步結果的秒數")

    p = sub.add_parser("service", parents=[common], help="服務管理")
    p.add_argument("action", choices=["ensure", "status", "stop"])
    p.add_argument("--force", action="store_true", help="stop：服務沒有回應時強制結束")

    sub.add_parser("status", parents=[common], help="顯示整體狀態")

    p = sub.add_parser("sync", parents=[common], help="立即安排快照同步並等待結果")
    p.add_argument("--wait", type=float, default=30.0, help="等待秒數")

    p = sub.add_parser("call", parents=[common], help="呼叫本機 HTTP API（自動按需啟動服務）")
    p.add_argument("method", choices=["GET", "POST", "PATCH", "get", "post", "patch"])
    p.add_argument("path", help="例如 v1/find（不加開頭斜線：Git Bash 會改寫 /v1/...）")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--stdin", action="store_true", help="從標準輸入讀取 UTF-8 JSON（Bash heredoc）")
    source.add_argument("--file", help="從 UTF-8 JSON 檔案讀取請求內容")
    source.add_argument("--data", help="直接給 JSON 字串（建議只用於 ASCII 內容）")
    p.add_argument("--param", action="append", default=[], metavar="KEY=VALUE", help="查詢參數，可重複")
    p.add_argument("--timeout", type=float, default=60.0)

    p = sub.add_parser("sessions", parents=[common], help="列出／讀取宿主對話紀錄（批次沉澱與來源識別用）")
    p.add_argument("action", choices=["list", "current", "render"])
    p.add_argument("target", nargs="?", help="render：session_id 或 .jsonl 路徑")
    p.add_argument("--cwd", help="current／list：專案目錄（預設目前目錄）")
    p.add_argument("--all-projects", action="store_true", help="list：列出所有專案")
    p.add_argument("--since", help="list：只列此時間（YYYY-MM-DD）之後修改的對話")
    p.add_argument("--until", help="list：只列此時間（YYYY-MM-DD）之前修改的對話")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--offset", type=int, default=0, help="render：從第幾個字元開始")
    p.add_argument("--max-chars", type=int, default=25000, help="render：每頁最多字元數（預設 25000）")
    p.add_argument(
        "--max-bytes",
        type=int,
        default=24000,
        help="render：每頁最多 UTF-8 位元組數（預設 24000，0 表示不限；Claude Code 的 Bash 工具約 30KB 以上會另存成檔案）",
    )
    p.add_argument(
        "--brief",
        action="store_true",
        help="render：精簡讀法，只列對話文字（略過工具呼叫與結果、與原文重疊的壓縮摘要；助手文字每則最多 1500 字；#N 編號不變）",
    )
    p.add_argument(
        "--after",
        help="render：從這個時間（ISO，例如 v1/sessions 的 since）之後的第一則訊息開始；#N 編號不變，前文用 --offset 0 讀",
    )

    p = sub.add_parser("ui", parents=[common], help="打開唯讀網頁畫面（自動按需啟動服務）")
    p.add_argument("--no-open", action="store_true", help="只印網址，不打開瀏覽器")
    return parser


# ---------------------------------------------------------------------- 命令


def cmd_install(args: argparse.Namespace, layout: HomeLayout) -> int:
    from .install import Installer, format_report

    installer = Installer(
        layout,
        tool_dir=args.tool_dir,
        projects_root=args.projects_root,
        memory_dir=args.memory_dir,
        memory_remote=args.memory_remote,
        skills_dir=args.skills_dir,
        service_port=args.service_port,
        start_service=not args.no_service,
        sync_wait=args.sync_wait,
    )
    report = installer.run()
    if args.json:
        _print_json(report)
    else:
        print(format_report(report))
    return EXIT_OK if report["result"] == "complete" else EXIT_FAILED


def cmd_service(args: argparse.Namespace, layout: HomeLayout) -> int:
    if args.action == "ensure":
        info = service.ensure(layout, load_config(layout))
        result = {"ok": True, **service.public_info(info)}
        if args.json:
            _print_json(result)
        else:
            label = {"reused": "沿用已在運行的服務", "started": "已在背景啟動服務", "restarted": "已重新啟動服務（版本更新）"}[info["state"]]
            print(f"{label}：{info['base_url']}（pid {info['pid']}）")
        return EXIT_OK
    if args.action == "stop":
        result = service.stop(layout, force=args.force)
        _print_json(result) if args.json else print(result["message"])
        return EXIT_OK if result.get("stopped") or "沒有在運行" in result["message"] else EXIT_FAILED
    result = service.status(layout)
    if args.json:
        _print_json(result)
    elif result["running"]:
        print(f"服務運行中：{result['base_url']}（pid {result['pid']}，版本 {result['version']}，資料版本 {result['data_version']}）")
    else:
        print("服務沒有在運行（下次使用時會自動啟動）。")
    return EXIT_OK


def cmd_status(args: argparse.Namespace, layout: HomeLayout) -> int:
    config = load_config(layout)
    result: dict[str, Any] = {"home": str(layout.root), "tool_version": __version__, "config_exists": layout.config_file.exists()}
    result["memory_repo_dir"] = config.get("memory_repo_dir")
    result["skills_dir"] = config.get("skills_dir")
    if layout.db_path.exists():
        try:
            result["database"] = {"ok": True, "path": str(layout.db_path), **schema.open_checked(layout.db_path)}
        except HandsError as exc:
            result["database"] = {"ok": False, "path": str(layout.db_path), "error": exc.message}
    else:
        result["database"] = {"ok": False, "path": str(layout.db_path), "error": "工作庫不存在，請執行 hands install"}
    result["service"] = service.status(layout)
    sync = (result["service"].get("sync") if result["service"].get("running") else None) or _offline_sync_state(layout)
    result["sync"] = sync
    if args.json:
        _print_json(result)
        return EXIT_OK
    db = result["database"]
    print(f"hands {__version__}｜HANDS_HOME {layout.root}")
    if db["ok"]:
        print(f"工作庫：{db['path']}（成果 {db['counts']['memories']} 筆，資料版本 {db['data_version']}）")
    else:
        print(f"工作庫：{db['error']}")
    svc = result["service"]
    print(f"服務：{'運行中 ' + svc['base_url'] if svc.get('running') else '未運行（使用時自動啟動）'}")
    if sync:
        line = f"同步：{sync.get('state', '未知')}，快照資料版本 {sync.get('last_snapshot_data_version')}"
        if sync.get("pending_push"):
            line += f"，待補推（{sync.get('last_error')}）"
        print(line)
    print(f"資料專案：{result['memory_repo_dir']}")
    return EXIT_OK


def _offline_sync_state(layout: HomeLayout) -> dict[str, Any] | None:
    from ..sync.worker import SyncState
    from dataclasses import asdict

    if not layout.sync_state_file.exists():
        return None
    state = asdict(SyncState.load(layout.sync_state_file))
    state["state"] = "pending_push" if state["pending_push"] else ("snapshot_failed" if state["pending_snapshot"] else "idle")
    return state


def cmd_sync(args: argparse.Namespace, layout: HomeLayout) -> int:
    config = load_config(layout)
    info = service.ensure(layout, config)
    client.request(info["base_url"], "POST", "/v1/sync", timeout=10)
    _, body = client.request(info["base_url"], "GET", "/v1/sync", params={"wait": str(args.wait)}, timeout=args.wait + 15)
    sync = body.get("sync", {})
    if args.json:
        _print_json(sync)
    elif not sync.get("enabled"):
        print("同步沒有啟用（檢查設定的資料專案路徑）。")
    else:
        print(f"同步狀態：{sync.get('state')}；快照資料版本 {sync.get('last_snapshot_data_version')}；本機資料版本 {sync.get('local_data_version')}")
        if sync.get("pending_push"):
            print(f"待補推：{sync.get('last_error')}（本機成果已保存，不受影響）")
    return EXIT_OK if sync.get("state") == "synced" or not sync.get("enabled") else EXIT_FAILED


def _read_body(args: argparse.Namespace) -> bytes | None:
    if args.stdin:
        raw = sys.stdin.buffer.read()
    elif args.file:
        raw = Path(args.file).read_bytes()
    elif args.data is not None:
        raw = args.data.encode("utf-8")
    else:
        return None
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    text = raw.decode("utf-8")  # 不是 UTF-8 時直接報錯，避免把亂碼存進成果
    json.loads(text)  # 先在本機確認是合法 JSON
    return text.encode("utf-8")


def cmd_call(args: argparse.Namespace, layout: HomeLayout) -> int:
    try:
        body = _read_body(args)
    except UnicodeDecodeError:
        _print_json({"ok": False, "error": {"code": "invalid_input", "message": "請求內容不是 UTF-8 編碼。", "retryable": False}})
        return EXIT_FAILED
    except json.JSONDecodeError as exc:
        _print_json({"ok": False, "error": {"code": "invalid_input", "message": f"請求內容不是合法 JSON：{exc}", "retryable": False}})
        return EXIT_FAILED
    try:
        path, params = client.api_path(args.path)
    except ValueError as exc:
        _print_json({"ok": False, "error": {"code": "invalid_input", "message": str(exc), "retryable": False}})
        return EXIT_USAGE
    for item in args.param:
        key, sep, value = item.partition("=")
        if not sep:
            _print_json({"ok": False, "error": {"code": "invalid_input", "message": f"--param 需要 KEY=VALUE：{item}", "retryable": False}})
            return EXIT_USAGE
        params[key] = value
    info = service.ensure(layout, load_config(layout))
    status, response = client.request(info["base_url"], args.method, path, body=body, params=params or None, timeout=args.timeout)
    _print_json(response)
    return EXIT_OK if 200 <= status < 300 else EXIT_FAILED


def cmd_sessions(args: argparse.Namespace, layout: HomeLayout) -> int:
    from . import sessions

    if args.action == "current":
        result = sessions.current(args.cwd)
    elif args.action == "list":
        result = sessions.list_sessions(cwd=args.cwd, all_projects=args.all_projects, since=args.since, until=args.until, limit=args.limit)
    else:
        if not args.target:
            raise HandsError("render 需要 session_id 或 .jsonl 路徑")
        result = sessions.render(
            args.target,
            cwd=args.cwd,
            offset=args.offset,
            max_chars=args.max_chars,
            max_bytes=args.max_bytes or None,
            brief=args.brief,
            cache_dir=layout.tmp_dir / "render-cache",
            after=args.after,
        )
    if args.json or args.action != "render":
        _print_json(result)
    else:
        if result.get("after_found") is True:
            print(f"（從 {result['after']} 之後的第一則訊息開始；之前的內容可以用 --offset 0 讀）")
        if result.get("after_found") is False:
            print(f"（{result['after']} 之後沒有新的訊息）")
        else:
            print(result["text"])
        grown = f"（{result['converted_at']} 轉換；之後紀錄檔仍有新增，要讀新內容請從 --offset 0 重新開始）" if result.get("grown") else ""
        if result.get("next_offset") is not None:
            # 頁尾寫明本頁起點：紀錄內文可能引用舊的頁尾提示，讀者可用起點核對哪一行才是這一頁的提示。
            print(
                f"\n…（本頁從 offset {result['offset']} 開始；全文共 {result['total_chars']} 字{grown}；"
                f"尚有內容，使用 --offset {result['next_offset']} 繼續）"
            )
        elif grown:
            print(f"\n…（已讀到這份轉換的結尾{grown}）")
    return EXIT_OK


def cmd_ui(args: argparse.Namespace, layout: HomeLayout) -> int:
    info = service.ensure(layout, load_config(layout))
    url = info["base_url"].rstrip("/") + "/"
    opened = False if args.no_open else _open_browser(url)
    if args.json:
        _print_json({"ok": True, "url": url, "opened": opened, "service": info.get("state")})
        return EXIT_OK
    print(f"hands 畫面：{url}")
    if opened:
        print("已用預設瀏覽器打開。")
    elif not args.no_open:
        print("沒有辦法自動打開瀏覽器，請手動開啟上面的網址。")
    return EXIT_OK


def _open_browser(url: str) -> bool:
    try:
        return bool(webbrowser.open(url))
    except Exception:  # 沒有桌面環境時 webbrowser 可能丟出各種錯誤；改成提示手動開啟。
        return False


COMMANDS = {
    "install": cmd_install,
    "service": cmd_service,
    "status": cmd_status,
    "sync": cmd_sync,
    "call": cmd_call,
    "sessions": cmd_sessions,
    "ui": cmd_ui,
}


def main(argv: list[str] | None = None) -> int:
    _setup_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    layout = _layout(args)
    try:
        return COMMANDS[args.command](args, layout)
    except client.ServiceUnavailable as exc:
        error = {"ok": False, "error": {"code": "service_unavailable", "message": f"無法連線到本機服務：{exc}", "retryable": True}}
        _print_json(error) if args.json or args.command == "call" else print(error["error"]["message"], file=sys.stderr)
        return EXIT_UNAVAILABLE
    except HandsError as exc:
        error = {"ok": False, "error": exc.to_dict()}
        _print_json(error) if args.json or args.command == "call" else print(f"錯誤：{exc.message}", file=sys.stderr)
        return EXIT_UNAVAILABLE if exc.code in ("setup_error", "busy") else EXIT_FAILED


if __name__ == "__main__":
    raise SystemExit(main())
