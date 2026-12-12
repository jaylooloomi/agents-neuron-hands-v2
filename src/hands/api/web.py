"""唯讀網頁畫面：由本機服務提供三個固定的靜態檔，不屬於 /v1 API 契約（E59）。

畫面只呼叫既有的 v1 讀取 API；業務規則仍只在共用核心。
設計見 docs/dev/specs/2026-12-12-web-viewer-design.md。
"""

from __future__ import annotations

from importlib import resources
from typing import Callable

from fastapi import FastAPI, Response

# 只允許同源的 script、style 與 fetch；頁面不從網路載入任何東西，也不能被嵌入其他網頁。
CONTENT_SECURITY_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)

SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    # 更新版本後不會拿到舊頁面。
    "Cache-Control": "no-store",
}

# 路徑 → (檔名, media type)。只有這三個固定路徑，沒有路徑參數。
ASSETS = {
    "/": ("index.html", "text/html"),
    "/ui/app.js": ("app.js", "text/javascript"),
    "/ui/app.css": ("app.css", "text/css"),
}


def read_asset(name: str) -> bytes:
    return resources.files("hands.web").joinpath(name).read_bytes()


def _serve(name: str, media_type: str) -> Callable[[], Response]:
    def serve() -> Response:
        return Response(content=read_asset(name), media_type=media_type, headers=SECURITY_HEADERS)

    serve.__name__ = "web_" + name.replace(".", "_")
    return serve


def register(app: FastAPI) -> None:
    for path, (name, media_type) in ASSETS.items():
        app.add_api_route(path, _serve(name, media_type), methods=["GET"], include_in_schema=False)
