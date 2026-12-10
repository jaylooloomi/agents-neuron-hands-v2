"""呼叫本機 HTTP API 的最小用戶端（只用標準函式庫）。"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class ServiceUnavailable(Exception):
    """連不上服務（未啟動、連接埠錯誤或程序卡住）。"""


# Windows 的 Git Bash（Claude Code 的 Bash 工具）會把 /v1/find 這類以斜線開頭的參數
# 改寫成 C:/Program Files/Git/v1/find 再交給 Windows 程式。
_MSYS_REWRITTEN = re.compile(r"^[A-Za-z]:/.*?(/v1(?:/.*)?)$")
_API_PATH = re.compile(r"^/v\d+(?:/[A-Za-z0-9._~\-]+)*/?$")


def api_path(raw: str) -> tuple[str, dict[str, str]]:
    """把命令列給的 API 路徑正規化為 /v1/...，並拆出查詢字串。

    接受 v1/find（skills 採用，Git Bash 不會改寫）、/v1/find，以及被 Git Bash 改寫過的形式。
    """
    text = raw.strip().replace("\\", "/")
    path, _, query = text.partition("?")
    rewritten = _MSYS_REWRITTEN.match(path)
    if rewritten:
        path = rewritten.group(1)
    if not path.startswith("/"):
        path = "/" + path
    if not _API_PATH.match(path):
        raise ValueError(f"API 路徑無效：{raw!r}；請寫成 v1/find、v1/memories/<id> 這類形式。")
    return path, dict(urllib.parse.parse_qsl(query, keep_blank_values=True))


def request(
    base_url: str,
    method: str,
    path: str,
    *,
    payload: Any = None,
    body: bytes | None = None,
    params: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict[str, Any]]:
    if not path.startswith("/"):
        path = "/" + path
    url = base_url.rstrip("/") + path
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    if payload is not None and body is None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    all_headers = {"Accept": "application/json"}
    if body is not None:
        all_headers["Content-Type"] = "application/json; charset=utf-8"
    all_headers.update(headers or {})
    req = urllib.request.Request(url, data=body, method=method.upper(), headers=all_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.status, _decode(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, _decode(exc.read())
    except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as exc:
        raise ServiceUnavailable(str(getattr(exc, "reason", exc))) from exc


def _decode(raw: bytes) -> dict[str, Any]:
    text = raw.decode("utf-8", errors="replace")
    try:
        data = json.loads(text) if text.strip() else {}
    except json.JSONDecodeError:
        return {"ok": False, "error": {"code": "bad_response", "message": text[:500], "retryable": True}}
    return data if isinstance(data, dict) else {"ok": True, "data": data}
