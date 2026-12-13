"""唯讀網頁畫面：由本機服務提供一份寫死的靜態檔清單，不屬於 /v1 API 契約（E59、E61）。

畫面只呼叫既有的 v1 讀取 API 與 GET /v1/sync；業務規則仍只在共用核心。
設計見 docs/dev/specs/frontendspec.md。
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

# 頁面用到的 JS 檔案（src/hands/web/js/）；新增檔案時要加在這裡，測試會檢查清單與檔案一致。
# theme.js 與 lang.js 是 <head> 裡的一般 script（在畫面畫出來之前套用深淺色、決定介面語言），其他都是 ES 模組。
JS_MODULES = (
    "theme",
    "lang",
    "layout",
    "main",
    "api",
    "dom",
    "icons",
    "labels",
    "text",
    "header",
    "sidebar",
    "list",
    "detail",
    "markdown",
    "highlight",
    "panels",
    "pager",
    "sessions",
    "i18n",
    "messages",
)

# 路徑 → (套件內的檔名, media type)。清單寫死，沒有路徑參數；清單外的路徑一律 404。
ASSETS = {
    "/": ("index.html", "text/html"),
    "/ui/app.css": ("app.css", "text/css"),
    **{f"/ui/js/{name}.js": (f"js/{name}.js", "text/javascript") for name in JS_MODULES},
}


def read_asset(name: str) -> bytes:
    return resources.files("hands.web").joinpath(*name.split("/")).read_bytes()


def _serve(name: str, media_type: str) -> Callable[[], Response]:
    def serve() -> Response:
        return Response(content=read_asset(name), media_type=media_type, headers=SECURITY_HEADERS)

    serve.__name__ = "web_" + name.replace("/", "_").replace(".", "_")
    return serve


def register(app: FastAPI) -> None:
    for path, (name, media_type) in ASSETS.items():
        app.add_api_route(path, _serve(name, media_type), methods=["GET"], include_in_schema=False)
