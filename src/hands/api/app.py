"""本機 HTTP API（FastAPI）。

- 路徑以 /v1 開頭；所有資料規則都在共用核心，API 只負責傳輸、狀態碼與錯誤格式。
- 只接受 Host 為 127.0.0.1／localhost／[::1] 的請求，降低瀏覽器 DNS rebinding 的風險。
- API 回覆一律是 JSON：成功 {"ok": true, ...}；失敗 {"ok": false, "error": {code, message, retryable, details}}。
- 另外提供唯讀網頁畫面（GET /、/ui/app.js、/ui/app.css），不屬於 v1 契約，見 web.py（E59）。
契約說明見 docs/dev/api-contract.md。
"""

from __future__ import annotations

import logging
import os
import secrets
from typing import Any, Callable

from fastapi import Body, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .. import API_VERSION, __version__
from ..core.service import HandsCore
from ..errors import Busy, HandsError
from ..storage.db import is_busy_error
from ..sync.worker import SyncWorker
from . import web

log = logging.getLogger("hands.api")

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]"})

_VALIDATION_MESSAGES = {
    "missing": "為必填",
    "json_invalid": "不是合法的 JSON（請以 UTF-8 編碼的 JSON 檔案送出）",
    "dict_type": "必須是 JSON 物件（並設定 Content-Type: application/json）",
    "model_attributes_type": "必須是 JSON 物件",
    "int_parsing": "必須是整數",
    "float_parsing": "必須是數字",
    "bool_parsing": "必須是 true 或 false",
    "string_type": "必須是字串",
}


def _error(status: int, code: str, message: str, *, retryable: bool = False, details: Any = None) -> JSONResponse:
    body: dict[str, Any] = {"code": code, "message": message, "retryable": retryable}
    if details is not None:
        body["details"] = details
    return JSONResponse(status_code=status, content={"ok": False, "error": body})


def _host_only(value: str) -> str:
    value = value.strip().lower()
    if value.startswith("["):
        return value.split("]", 1)[0] + "]"
    return value.split(":", 1)[0]


def create_app(
    core: HandsCore,
    *,
    sync: SyncWorker | None = None,
    admin_token: str | None = None,
    on_shutdown_request: Callable[[], None] | None = None,
    allowed_hosts: frozenset[str] | set[str] = LOCAL_HOSTS,
    about: Callable[[], dict[str, Any]] | None = None,
) -> FastAPI:
    app = FastAPI(
        title="hands 本機 API",
        version=__version__,
        description="Agents Neuron Hands v2：經驗、習慣與流程沉澱的資料操作契約。",
        redoc_url=None,
    )

    @app.middleware("http")
    async def host_guard(request: Request, call_next):
        host = _host_only(request.headers.get("host", ""))
        if host not in allowed_hosts:
            return _error(403, "forbidden_host", "只接受本機（127.0.0.1／localhost）的請求。")
        return await call_next(request)

    @app.exception_handler(HandsError)
    async def hands_error(request: Request, exc: HandsError) -> JSONResponse:
        return JSONResponse(status_code=exc.http_status, content={"ok": False, "error": exc.to_dict()})

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = []
        for item in exc.errors():
            location = ".".join(str(part) for part in item.get("loc", ()) if part not in ("body", "query", "path"))
            details.append({"field": location or "body", "message": _VALIDATION_MESSAGES.get(item.get("type"), item.get("msg", "無效"))})
        message = "請求格式無效：" + "；".join(f"{d['field']} {d['message']}" for d in details[:5])
        return _error(400, "invalid_input", message, details=details)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        if is_busy_error(exc):
            busy = Busy("資料庫忙碌中，操作未完成，請稍後重試。")
            return JSONResponse(status_code=busy.http_status, content={"ok": False, "error": busy.to_dict()})
        log.exception("未預期錯誤：%s %s", request.method, request.url.path)
        return _error(
            500,
            "internal_error",
            f"服務內部錯誤（{exc.__class__.__name__}），操作未完成；詳情見 ~/.hands/logs/service.log。",
        )

    def sync_brief() -> dict[str, Any]:
        if sync is None:
            return {"enabled": False}
        status = sync.status()
        return {
            "enabled": True,
            "state": status["state"],
            "scheduled": status["scheduled"],
            "pending_push": status["pending_push"],
            "last_error": status["last_error"],
            "last_snapshot_data_version": status["last_snapshot_data_version"],
        }

    @app.get("/v1/health")
    def health() -> dict[str, Any]:
        return {
            "ok": True,
            "service": "hands",
            "version": __version__,
            "api_version": API_VERSION,
            "pid": os.getpid(),
            **core.health(),
            "cache": core.cache.stats(),
            "sync": sync.status() if sync is not None else {"enabled": False},
        }

    @app.get("/v1/about")
    def about_info() -> dict[str, Any]:
        # 這台電腦的 hands 資訊（frontendspec 13.6）：工作目錄、本機儲存與資料專案由服務啟動時給的 about 提供。
        health = core.health()
        info: dict[str, Any] = {"home": None, "storage": None, "data_repo": None}
        if about is not None:
            info.update(about())
        return {
            "ok": True,
            "about": {
                "version": __version__,
                "api_version": API_VERSION,
                "schema_version": health["schema_version"],
                "data_version": health["data_version"],
                **info,
            },
        }

    @app.get("/v1/domains")
    def domains() -> dict[str, Any]:
        return {"ok": True, "items": core.list_domains()}

    @app.get("/v1/overview")
    def overview_get(include_disabled: bool = False) -> dict[str, Any]:
        return {"ok": True, **core.overview({"include_disabled": include_disabled})}

    @app.post("/v1/overview")
    def overview_post(payload: dict = Body(default={})) -> dict[str, Any]:
        return {"ok": True, **core.overview(payload)}

    @app.get("/v1/find")
    def find_get(
        q: str | None = None,
        kind: str | None = None,
        domain: str | None = None,
        limit: int = 10,
        offset: int = 0,
        include_disabled: bool = False,
        domain_unassigned: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "limit": limit,
            "offset": offset,
            "include_disabled": include_disabled,
            "domain_unassigned": domain_unassigned,
        }
        if q is not None:
            payload["query"] = q
        if kind is not None:
            payload["kind"] = kind
        if domain is not None:
            payload["domain"] = domain
        return {"ok": True, **core.find(payload)}

    @app.post("/v1/find")
    def find_post(payload: dict = Body(default={})) -> dict[str, Any]:
        return {"ok": True, **core.find(payload)}

    @app.post("/v1/get")
    def get(payload: dict = Body(...)) -> dict[str, Any]:
        return {"ok": True, **core.get(payload)}

    @app.post("/v1/memories", status_code=201)
    def create(response: Response, payload: dict = Body(...)) -> dict[str, Any]:
        result = core.create(payload)
        if result["result"] != "created" or result.get("replayed"):
            response.status_code = 200
        return {"ok": True, **result, "sync": sync_brief()}

    @app.patch("/v1/memories/{memory_id}")
    def update(memory_id: str, payload: dict = Body(...)) -> dict[str, Any]:
        return {"ok": True, **core.update(memory_id, payload), "sync": sync_brief()}

    @app.get("/v1/memories/{memory_id}/revisions")
    def revisions(memory_id: str) -> dict[str, Any]:
        return {"ok": True, **core.revisions(memory_id)}

    @app.get("/v1/memories/{memory_id}/revisions/{revision}")
    def revision(memory_id: str, revision: int) -> dict[str, Any]:
        return {"ok": True, **core.revision(memory_id, revision)}

    @app.post("/v1/memories/{memory_id}/restore")
    def restore(memory_id: str, payload: dict = Body(...)) -> dict[str, Any]:
        return {"ok": True, **core.restore(memory_id, payload), "sync": sync_brief()}

    @app.post("/v1/merge", status_code=201)
    def merge(response: Response, payload: dict = Body(...)) -> dict[str, Any]:
        result = core.merge(payload)
        if result.get("replayed"):
            response.status_code = 200
        return {"ok": True, **result, "sync": sync_brief()}

    @app.post("/v1/batches", status_code=201)
    def batch_create(response: Response, payload: dict = Body(...)) -> dict[str, Any]:
        result = core.batches.create(payload)
        if result.get("replayed"):
            response.status_code = 200
        return {"ok": True, **result}

    @app.get("/v1/batches")
    def batch_list(limit: int = 20) -> dict[str, Any]:
        return {"ok": True, **core.batches.list(limit)}

    @app.get("/v1/batches/{job_id}")
    def batch_get(job_id: str) -> dict[str, Any]:
        return {"ok": True, **core.batches.get(job_id)}

    @app.patch("/v1/batches/{job_id}/items")
    def batch_item(job_id: str, payload: dict = Body(...)) -> dict[str, Any]:
        return {"ok": True, **core.batches.update_item(job_id, payload)}

    @app.get("/v1/sessions")
    def session_list(status: str | None = None, limit: int = 50, offset: int = 0) -> dict[str, Any]:
        return {"ok": True, **core.sessions.list(status=status, limit=limit, offset=offset)}

    @app.get("/v1/sessions/{agent_tool}/{session_id}")
    def session_get(agent_tool: str, session_id: str) -> dict[str, Any]:
        return {"ok": True, **core.sessions.get(agent_tool, session_id)}

    @app.post("/v1/sessions/{agent_tool}/{session_id}/progress", status_code=201)
    def session_record(response: Response, agent_tool: str, session_id: str, payload: dict = Body(...)) -> dict[str, Any]:
        result = core.sessions.record(agent_tool, session_id, payload)
        if result.get("replayed"):
            response.status_code = 200
        return {"ok": True, **result}

    @app.get("/v1/sync")
    def sync_status(wait: float = 0.0, data_version: int | None = None) -> dict[str, Any]:
        if sync is None:
            return {"ok": True, "sync": {"enabled": False}}
        if wait > 0:
            target = data_version if data_version is not None else core.data_version()
            return {"ok": True, "sync": sync.wait(target, min(wait, 60.0))}
        return {"ok": True, "sync": sync.status()}

    @app.post("/v1/sync")
    def sync_now() -> dict[str, Any]:
        if sync is None:
            return {"ok": True, "sync": {"enabled": False}}
        sync.request()
        sync.retry_now()
        return {"ok": True, "sync": sync.status()}

    @app.post("/v1/admin/shutdown")
    def shutdown(request: Request) -> Any:
        token = request.headers.get("x-hands-token", "")
        if not admin_token or not secrets.compare_digest(token, admin_token):
            return _error(403, "forbidden", "需要 state/service.json 內的管理權杖。")
        if on_shutdown_request is not None:
            on_shutdown_request()
        return {"ok": True, "message": "服務即將關閉。"}

    web.register(app)
    return app
