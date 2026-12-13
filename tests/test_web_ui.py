"""唯讀網頁畫面（E59、E61）：靜態檔清單、安全標頭、Host 限制、只用維護讀取，以及 hands ui 指令。"""

from __future__ import annotations

import json
import re
import urllib.request
from html.parser import HTMLParser
from importlib import resources

import pytest
from fastapi.testclient import TestClient

from hands.api.app import create_app
from hands.api.web import ASSETS, JS_MODULES
from hands.cli import main as cli
from hands.cli import service
from hands.config import default_config, write_config
from hands.paths import HomeLayout
from hands.storage import schema

# SVG 的命名空間是識別字，不是網址；檢查外部網址時先拿掉。
SVG_NAMESPACE = "http://www.w3.org/2000/svg"
UNSAFE = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", 'setAttribute("style"')

# 介面文字（0.3.4，E65）：中、日、韓文字與全形標點只能出現在字典（messages.js）裡。
CJK = re.compile(r"[\u1100-\u11ff\u3000-\u30ff\u3130-\u318f\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef]")
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# 介面文字都在 messages.js（0.3.4，E65），其他模組的中文只能寫在註解裡。例外是開發時才會出現的錯誤，
# 以及 text.js 切句、辨識清單用的中文標點：這些處理的是資料，不是畫面上的文字。
CJK_IN_CODE = {
    "dom": {'if (key === "style") throw new Error("不能用 style 屬性，請改用 class");'},
    "icons": {"if (!shapes) throw new Error(`沒有這個圖示：${name}`);"},
    "text": {
        'const PAIRS = { "（": "）", "(": ")", "「": "」", "『": "』", "[": "]", "【": "】", "\u201c": "\u201d", "\u2018": "\u2019" };',
        'const BREAKS = new Set(["。", "；", ";"]);',
        "const LIST_MARK = /^(?:[-*+•]\\s+|\\d+[.)]\\s+|\\d+、\\s*)/;",
    },
}


class UntranslatedText(HTMLParser):
    """找出頁面上沒有交給字典的中日韓文字：文字要在有 data-i18n 的元素裡，屬性要列在 data-i18n-attr。

    有 lang 屬性的元素（語言選單裡各語言自己的名稱）照原樣顯示，不檢查；<html lang> 不算。
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[dict] = []
        self.found: list[str] = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        fixed = any(item["fixed"] for item in self.stack) or ("lang" in attrs and tag != "html")
        listed = {pair.split(":")[0] for pair in (attrs.get("data-i18n-attr") or "").split()}
        for name, value in attrs.items():
            if value and CJK.search(value) and not fixed and name not in listed:
                self.found.append(f"<{tag} {name}={value!r}>")
        if tag not in VOID_TAGS:
            self.stack.append({"tag": tag, "i18n": "data-i18n" in attrs, "fixed": fixed})

    def handle_endtag(self, tag):
        while self.stack and self.stack.pop()["tag"] != tag:
            pass

    def handle_data(self, data):
        if not CJK.search(data):
            return
        top = self.stack[-1] if self.stack else {"i18n": False, "fixed": False}
        if not (top["i18n"] or top["fixed"]):
            self.found.append(data.strip())


@pytest.fixture
def client(core):
    with TestClient(create_app(core), base_url="http://127.0.0.1") as test_client:
        yield test_client


@pytest.fixture
def scripts(client):
    return {name: client.get(f"/ui/js/{name}.js").text for name in JS_MODULES}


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


@pytest.mark.parametrize("path", sorted(ASSETS))
def test_assets_are_served_with_security_headers(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"] == f"{ASSETS[path][1]}; charset=utf-8"
    csp = response.headers["content-security-policy"]
    for directive in ("default-src 'none'", "script-src 'self'", "style-src 'self'", "connect-src 'self'", "frame-ancestors 'none'"):
        assert directive in csp
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"


def test_asset_list_matches_the_packaged_files():
    found = set()

    def walk(node, prefix=""):
        for child in node.iterdir():
            if child.name in ("__init__.py", "__pycache__"):
                continue
            if child.is_dir():
                walk(child, f"{prefix}{child.name}/")
            else:
                found.add(f"{prefix}{child.name}")

    walk(resources.files("hands.web"))
    assert found == {name for name, _ in ASSETS.values()}


def test_page_is_traditional_chinese_and_loads_only_listed_assets(client, scripts):
    html = client.get("/").text
    # 頁面的原文是繁體中文；lang.js 依選擇或瀏覽器改 <html lang>，main.js 依字典換文字（第 15 節）。
    assert '<html lang="zh-Hant">' in html and '<title data-i18n="app.title">hands 成果瀏覽</title>' in html
    assert '<span class="brand-name">Neuron Hands</span>' in html
    # 深淺色與介面語言的一般 script 要在樣式表之前執行，畫面畫出來之前就套用（frontendspec 13.3、第 15 節）。
    assert re.findall(r'(?:src|href)="(/[^"]*)"', html) == ["/ui/js/theme.js", "/ui/js/lang.js", "/ui/js/layout.js", "/ui/app.css", "/ui/js/main.js"]
    for head in ("theme", "lang", "layout"):
        assert f'<script src="/ui/js/{head}.js"></script>' in html, head
    assert '<script type="module" src="/ui/js/main.js">' in html
    for plain in ("theme", "lang"):
        assert "export " not in scripts[plain] and "import " not in scripts[plain], plain
    assert "style=" not in html
    for name, script in scripts.items():
        for imported in re.findall(r'from\s+"([^"]+)"', script):
            assert re.fullmatch(r"\./([a-z][a-z0-9]*)\.js", imported), f"{name}: {imported}"
            assert imported[2:-3] in JS_MODULES, f"{name}: {imported}"
    for path in ASSETS:
        text = client.get(path).text.replace(SVG_NAMESPACE, "")
        assert "http://" not in text and "https://" not in text, path


def test_page_text_goes_through_the_dictionary(client):
    # 頁面保留繁體中文當原文；每段文字都要有 data-i18n（或列在 data-i18n-attr），main.js 才換得成其他語言。
    parser = UntranslatedText()
    parser.feed(client.get("/").text)
    assert parser.found == []
    # 檢查本身有作用：沒有標記的中文會被找出來。
    probe = UntranslatedText()
    probe.feed('<p>成果</p><p data-i18n="x">成果</p><b title="成果"></b><option lang="ja">日本語</option>')
    assert probe.found == ["成果", "<b title='成果'>"]


def code_lines(source):
    # 去掉從行首開始的 /* */ 區塊（授權聲明）與整行的 // 註解，留下程式的每一行。
    source = re.sub(r"^\s*/\*.*?\*/", "", source, flags=re.S | re.M)
    return [line.strip() for line in source.splitlines() if line.strip() and not line.strip().startswith("//")]


def test_interface_text_lives_in_the_dictionary(client, scripts):
    for name, script in scripts.items():
        if name != "messages":
            assert {line for line in code_lines(script) if CJK.search(line)} == CJK_IN_CODE.get(name, set()), name
    css = re.sub(r"/\*.*?\*/", "", client.get("/ui/app.css").text, flags=re.S)
    assert not CJK.search(css)
    # 檢查本身有作用：程式裡的中文會被找出來，註解裡的不會。
    assert [line for line in code_lines('// 註解\n/* 授權 */\nconst a = "中文";') if CJK.search(line)] == ['const a = "中文";']


def test_builtin_domain_names_match_the_schema(scripts):
    # 內建領域只在名稱還是預設的中文時翻譯（labels.js 的 domainLabel），字典的原文要和 schema 一致。
    names = dict(re.findall(r'"domain\.([a-z]+)": \{ "zh-Hant": "([^"]+)"', scripts["messages"]))
    assert {code: names.get(code) for code, _ in schema.INITIAL_DOMAINS} == dict(schema.INITIAL_DOMAINS)
    builtin = re.search(r"const BUILTIN_DOMAINS = \[([^\]]*)\]", scripts["labels"]).group(1)
    assert re.findall(r'"([a-z]+)"', builtin) == [code for code, _ in schema.INITIAL_DOMAINS]


def test_scripts_read_with_maintenance_and_never_parse_data_as_html(scripts):
    script = "\n".join(scripts.values())
    assert 'purpose: "maintenance"' in script
    assert '"task"' not in script
    for unsafe in UNSAFE:
        assert unsafe not in script, unsafe


def test_header_reads_sync_status_without_writing(scripts):
    script = "\n".join(scripts.values())
    assert "/v1/sync" in script and "/v1/health" not in script
    # 頁面只呼叫這幾個 API：讀取、同步狀態、這台電腦的 hands 資訊（frontendspec 13.6）與已沉澱的對話（第 14 節）。
    assert set(re.findall(r"/v1/([a-z]+)", script)) == {"overview", "find", "get", "memories", "sync", "about", "sessions"}
    # 畫面只讀：唯一的 POST 是讀全文（維護讀取），不會觸發同步或任何寫入。
    assert script.count('method: "POST"') == 1
    assert re.search(r'"/v1/get",\s*\{\s*method: "POST"', script)


def test_topbar_keeps_only_the_sync_icon_when_crowded(client, scripts):
    # 語言或同步狀態的文字比較長時，頂部放不下就只留同步的圖示，狀態文字移到提示框（0.3.4）；
    # 寬度改變與同步狀態更新時都重新檢查。實際的寬度在瀏覽器量（證據 2026-12-13-ui-language）。
    assert "new ResizeObserver(fitTopbar)" in scripts["header"] and "fitTopbar();" in scripts["header"]
    css = client.get("/ui/app.css").text
    for rule in (
        ".topbar[data-compact] .sync-label",
        ".topbar[data-compact] .tip-label",
        '.topbar:not([data-compact]) .sync[data-detail="no"] .tip',
        ":root:not(:lang(zh)) .foot-buttons",
    ):
        assert rule in css, rule


def test_sidebar_lists_keep_the_sidebar_width(client, scripts):
    # 側欄清單的欄寬固定（0.3.4）：預設的 auto 欄會被最長的標籤撐寬，英文、日文的數字被擠出側欄。
    css = client.get("/ui/app.css").text
    rule = css[css.index("\n.nav-list {") :]
    assert "grid-template-columns: minmax(0, 1fr);" in rule[: rule.index("}")]
    # 英、日、韓文的長標籤最多兩行，再放不下才省略；滑鼠移上去看全文。
    rule = css[css.index(":root:not(:lang(zh)) .nav-list .nav-label {") :]
    assert "-webkit-line-clamp: 2;" in rule[: rule.index("}")]
    assert 'className: "nav-label", title: label' in scripts["sidebar"]


def test_sidebar_width_can_be_dragged(client, scripts):
    # 側欄右邊的線可以拖拉（0.3.4）：layout.js 在畫面畫出來之前套用記住的寬度，sidebar.js 處理拖拉、按兩下與鍵盤。
    # 只有寬版的三欄有這條線；寬度用 CSSOM 設定，不用 style 屬性（CSP）。
    html = client.get("/").text
    assert 'id="sidebar-resizer" role="separator" aria-orientation="vertical" aria-controls="sidebar" tabindex="0"' in html
    css = client.get("/ui/app.css").text
    assert "grid-template-columns: var(--sidebar-w, 248px) 424px minmax(0, 1fr);" in css
    drawer = css[css.index("@media (max-width: 1199px)") :]
    assert ".sidebar-resizer {\n    display: none;" in drawer[: drawer.index("\n}\n")]
    assert 'style.setProperty("--sidebar-w"' in scripts["layout"]
    for event in ("pointerdown", "pointermove", "pointerup", "dblclick", "keydown", "setPointerCapture"):
        assert event in scripts["sidebar"], event


def test_info_labels_share_one_column_that_fits_the_longest_label(client):
    # 資訊卡的標籤欄（0.3.4）：各列共用卡片的欄（subgrid），欄寬是最長的標籤，至少 112px；窄的時候標籤在上、值在下。
    css = client.get("/ui/app.css").text
    card = css[css.index("\n.info-card {") :]
    assert "grid-template-columns: minmax(112px, max-content) minmax(0, 1fr);" in card[: card.index("}")]
    row = css[css.index("\n.info-row {") :]
    row = row[: row.index("}")]
    assert "grid-column: 1 / -1;" in row and row.index("112px minmax(0, 1fr)") < row.index("grid-template-columns: subgrid;")
    narrow = css[css.index("@container (max-width: 559px)") :]
    assert ".info-card,\n  .info-row {\n    grid-template-columns: minmax(0, 1fr);" in narrow


def test_header_shows_the_tool_version(client, scripts):
    # 名稱旁顯示工具版本（0.3.4）：來自 GET /v1/about，讀不到時不顯示；未滿 900px 時和快捷鍵提示一起收起。
    html = client.get("/").text
    assert '<span class="brand-version" id="brand-version" hidden></span>' in html
    assert "renderVersion(about);" in scripts["main"] and 'box.hidden = !version;' in scripts["header"]
    css = client.get("/ui/app.css").text
    narrow = css[css.index("@media (max-width: 899px)") :]
    assert ".shortcut,\n  .brand-version {\n    display: none;" in narrow
    # 搜尋框太窄時，提示文字結尾換成「…」。
    search = css[css.index(".global-search input,\n.list-search input {") :]
    assert "text-overflow: ellipsis;" in search[: search.index("}")]


def test_stored_text_keeps_its_font_in_every_language(client, scripts):
    # 資料照原文顯示（0.3.4）：日文、韓文的介面字型只給介面用，成果與對話的內容一律用 --font-data，
    # 中文的資料不會被畫成日文、韓文的字形。
    css = client.get("/ui/app.css").text
    assert css.count("--font-data:") == 1
    block = css[css.index(".data-text,\n") :]
    block = block[: block.index("}")]
    for selector in (".card-title", ".card-summary", ".detail-title", ".info-bullets", ".keyword", ".md", ".source-title", ".session-memory-title"):
        assert f"\n{selector}," in block or f"\n{selector} {{" in block, selector
    assert "font-family: var(--font-data);" in block
    # 換行也不跟著介面語言換：日文介面照詞組換行、韓文介面不在字中間換行，資料改回一般的換行。
    assert "word-break: normal;" in block
    for lang, rule in (("ja", "word-break: auto-phrase;"), ("ko", "word-break: keep-all;")):
        root = css[css.index(f":root:lang({lang}) {{") :]
        root = root[: root.index("}")]
        assert rule in root and "overflow-wrap: break-word;" in root, lang
    # 等寬字型後面要接字型時用 --mono-latin：--mono 結尾的泛用 monospace 會先對到有漢字的字型。
    assert "var(--mono), var(" not in css
    assert '"info-text data-text"' in scripts["detail"] and '"prompt-text data-text"' in scripts["detail"]
    assert '"info-text data-text"' in scripts["sessions"]


def test_detail_shows_the_suggested_prompt_with_a_copy_button(client, scripts):
    script = "\n".join(scripts.values())
    for text in ("suggested_prompt", "建議 prompt", "navigator.clipboard.writeText", "已複製", "請按 Ctrl+C 複製", "還沒有建議 prompt"):
        assert text in script
    css = client.get("/ui/app.css").text
    assert ".prompt-text" in css and ".copy-button" in css


def test_page_lists_distilled_sessions(client, scripts):
    html = client.get("/").text
    for marker in ('id="nav-sessions" aria-label="沉澱紀錄"', 'id="session-view"', 'id="session-status"', 'id="session-list"', 'id="session-more"'):
        assert marker in html, marker
    # 對話的清單與詳情只用 GET；有新訊息時提供可以複製的 prompt，畫面本身不觸發沉澱。
    assert "/v1/sessions" in scripts["api"] and "method:" not in scripts["sessions"]
    for text in ("已沉澱的對話", "有新訊息", "紀錄檔已不在", "批次沉澱這個 session 上次沉澱之後的新內容", "重新批次沉澱這個 session 的整段對話", "複製 session ID"):
        assert text in "\n".join(scripts.values()), text


def test_icons_carry_their_licenses(scripts):
    assert "ISC License" in scripts["icons"] and "The MIT License (MIT)" in scripts["icons"]


def test_web_routes_follow_host_guard(core):
    with TestClient(create_app(core), base_url="http://evil.example") as evil:
        response = evil.get("/")
    assert response.status_code == 403 and response.json()["error"]["code"] == "forbidden_host"


@pytest.mark.parametrize("path", ["/ui/", "/ui/app.js", "/ui/js/", "/ui/js/x.js", "/ui/js/main", "/ui/__init__.py", "/index.html"])
def test_only_listed_paths_are_served(client, path):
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
    with urllib.request.urlopen(url + "ui/js/main.js", timeout=10) as response:
        main_type = response.headers["Content-Type"]
    assert "hands 成果瀏覽" in html and "default-src 'none'" in csp
    assert main_type.startswith("text/javascript")
