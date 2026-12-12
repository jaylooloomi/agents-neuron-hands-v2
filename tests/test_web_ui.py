"""唯讀網頁畫面（E59）：靜態檔、安全標頭、Host 限制、只用維護讀取，以及 hands ui 指令。"""

from __future__ import annotations

import json
import urllib.request

import pytest
from fastapi.testclient import TestClient

from hands.api.app import create_app
from hands.cli import main as cli
from hands.cli import service
from hands.config import default_config, write_config
from hands.paths import HomeLayout
from hands.storage import schema

ASSETS = [("/", "text/html"), ("/ui/app.js", "text/javascript"), ("/ui/app.css", "text/css")]


@pytest.fixture
def client(core):
    with TestClient(create_app(core), base_url="http://127.0.0.1") as test_client:
        yield test_client


@pytest.fixture
def home(tmp_path):
    layout = HomeLayout(tmp_path / "ui-home")
    layout.ensure_dirs()
    schema.initialize(layout.db_path)
    config = default_config()
    config["service"]["port"] = 0
    config["sync"]["enabled"] = False
    write_config(layout, config)
    yield layout
    service.stop(layout, force=True)


@pytest.mark.parametrize("path, media_type", ASSETS)
def test_assets_are_served_with_security_headers(client, path, media_type):
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"] == f"{media_type}; charset=utf-8"
    csp = response.headers["content-security-policy"]
    for directive in ("default-src 'none'", "script-src 'self'", "connect-src 'self'", "frame-ancestors 'none'"):
        assert directive in csp
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"


def test_page_is_traditional_chinese_and_loads_only_local_assets(client):
    html = client.get("/").text
    assert '<html lang="zh-Hant">' in html and "hands 成果瀏覽" in html
    assert 'src="/ui/app.js"' in html and 'href="/ui/app.css"' in html
    for path, _ in ASSETS:
        text = client.get(path).text
        assert "http://" not in text and "https://" not in text


def test_script_reads_with_maintenance_and_never_parses_data_as_html(client):
    script = client.get("/ui/app.js").text
    assert 'purpose: "maintenance"' in script
    assert '"task"' not in script
    for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
        assert unsafe not in script


def test_header_uses_only_sqlite_data(client):
    script = client.get("/ui/app.js").text
    assert "/v1/health" not in script and "同步：" not in script and "資料版本" not in script


def test_detail_shows_the_suggested_prompt_with_a_copy_button(client):
    script = client.get("/ui/app.js").text
    for text in ("suggested_prompt", "建議 prompt", "navigator.clipboard.writeText", "已複製", "請按 Ctrl+C 複製", "還沒有建議 prompt"):
        assert text in script
    css = client.get("/ui/app.css").text
    assert ".prompt-text" in css and ".copy" in css


def test_web_routes_follow_host_guard(core):
    with TestClient(create_app(core), base_url="http://evil.example") as evil:
        response = evil.get("/")
    assert response.status_code == 403 and response.json()["error"]["code"] == "forbidden_host"


@pytest.mark.parametrize("path", ["/ui/", "/ui/x.js", "/ui/__init__.py", "/index.html"])
def test_only_the_three_fixed_paths_are_served(client, path):
    assert client.get(path).status_code == 404


def test_web_routes_stay_out_of_the_api_schema(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert paths and all(path.startswith("/v1/") for path in paths)


def _fake_service(monkeypatch, opened, result=True):
    monkeypatch.setattr(service, "ensure", lambda layout, config: {"base_url": "http://127.0.0.1:48999", "state": "reused"})
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: opened.append(url) or result)


def test_ui_no_open_only_prints_url(home, capsys, monkeypatch):
    opened = []
    _fake_service(monkeypatch, opened)
    assert cli.main(["--home", str(home.root), "ui", "--no-open"]) == 0
    out = capsys.readouterr().out
    assert "http://127.0.0.1:48999/" in out and opened == []


def test_ui_opens_the_browser(home, capsys, monkeypatch):
    opened = []
    _fake_service(monkeypatch, opened)
    assert cli.main(["--home", str(home.root), "ui"]) == 0
    out = capsys.readouterr().out
    assert opened == ["http://127.0.0.1:48999/"] and "已用預設瀏覽器打開" in out


def test_ui_reports_when_the_browser_cannot_open(home, capsys, monkeypatch):
    opened = []
    _fake_service(monkeypatch, opened, result=False)
    assert cli.main(["--home", str(home.root), "ui"]) == 0
    assert "請手動開啟" in capsys.readouterr().out
    assert cli.main(["--home", str(home.root), "--json", "ui"]) == 0
    body = json.loads(capsys.readouterr().out)
    assert body == {"ok": True, "url": "http://127.0.0.1:48999/", "opened": False, "service": "reused"}


def test_ui_page_is_served_by_the_real_service(home, capsys):
    assert cli.main(["--home", str(home.root), "--json", "ui", "--no-open"]) == 0
    url = json.loads(capsys.readouterr().out)["url"]
    with urllib.request.urlopen(url, timeout=10) as response:
        html = response.read().decode("utf-8")
        csp = response.headers["Content-Security-Policy"]
    assert "hands 成果瀏覽" in html and "default-src 'none'" in csp
