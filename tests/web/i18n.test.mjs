import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { applyStatic, baseText, language, LANGUAGES, t } from "../../src/hands/web/js/i18n.js";
import { MESSAGES } from "../../src/hands/web/js/messages.js";

// 介面語言來自 window.handsLang（lang.js）；Node 裡沒有，測試時暫時放一個假的。
function withLanguage(code, run) {
  const saved = globalThis.handsLang;
  globalThis.handsLang = { resolved: () => code };
  try {
    return run();
  } finally {
    if (saved === undefined) delete globalThis.handsLang;
    else globalThis.handsLang = saved;
  }
}

const forms = (value) => (typeof value === "string" ? [value] : Object.values(value));
const params = (value) => new Set(forms(value).flatMap((text) => [...text.matchAll(/\{(\w+)\}/g)].map((match) => match[1])));

// 英文與韓文不該有中、日文的字與全形標點；日文不該有韓文。抓複製貼上時漏翻的地方。
const HAN_OR_KANA = /[぀-ヿ㐀-鿿豈-﫿]/;
const FULLWIDTH = /[　-〿＀-￯]/;
const HANGUL = /[ᄀ-ᇿ㄰-㆏가-힯]/;

test("每個鍵都有四種語言，文字不是空的；只有英文可以分單複數", () => {
  assert.deepEqual(LANGUAGES, ["zh-Hant", "en", "ja", "ko"]);
  for (const [key, entry] of Object.entries(MESSAGES)) {
    assert.deepEqual(Object.keys(entry).sort(), [...LANGUAGES].sort(), key);
    for (const lang of LANGUAGES) {
      const value = entry[lang];
      if (typeof value === "string") {
        assert.ok(value.trim(), `${key} ${lang} 是空的`);
        continue;
      }
      assert.equal(lang, "en", `${key}：只有英文可以分單複數`);
      assert.deepEqual(Object.keys(value).filter((form) => !["one", "other"].includes(form)), [], key);
      assert.ok(typeof value.other === "string" && value.other.trim(), `${key} 沒有 other`);
    }
  }
});

test("同一個鍵在四種語言用到的參數相同", () => {
  for (const [key, entry] of Object.entries(MESSAGES)) {
    const expected = [...params(entry["zh-Hant"])].sort();
    for (const lang of LANGUAGES) assert.deepEqual([...params(entry[lang])].sort(), expected, `${key} ${lang}`);
  }
});

test("英文與韓文沒有漏翻的中日文字與全形標點，日文沒有韓文", () => {
  for (const [key, entry] of Object.entries(MESSAGES)) {
    for (const text of forms(entry.en)) {
      assert.doesNotMatch(text, HAN_OR_KANA, `${key} en`);
      assert.doesNotMatch(text, FULLWIDTH, `${key} en`);
      assert.doesNotMatch(text, HANGUL, `${key} en`);
    }
    assert.doesNotMatch(entry.ko, HAN_OR_KANA, `${key} ko`);
    assert.doesNotMatch(entry.ko, FULLWIDTH, `${key} ko`);
    assert.doesNotMatch(entry.ja, HANGUL, `${key} ja`);
  }
});

test("沒有 window.handsLang 時用繁體中文；有的話照它", () => {
  assert.equal(language(), "zh-Hant");
  assert.equal(t("nav.home"), "成果庫");
  assert.equal(withLanguage("en", () => t("nav.home")), "Library");
  assert.equal(withLanguage("ja", () => t("nav.home")), "ライブラリ");
  assert.equal(withLanguage("ko", () => t("nav.home")), "라이브러리");
  assert.equal(withLanguage("fr", () => language()), "zh-Hant");
  assert.equal(withLanguage("fr", () => t("nav.home")), "成果庫");
});

test("參數代入；沒給的參數照原樣留著，值裡的 $ 不會被當成特殊字元", () => {
  assert.equal(t("detail.notFound", { id: "m-1" }), "找不到成果 m-1。");
  assert.equal(t("detail.notFound"), "找不到成果 {id}。");
  assert.equal(t("detail.notFound", { id: "$& $1" }), "找不到成果 $& $1。");
  assert.equal(t("detail.notFound", { toString: "x" }), "找不到成果 {id}。");
});

test("英文依 count 選單複數，其他語言只有一種寫法", () => {
  withLanguage("en", () => {
    assert.equal(t("list.count", { count: 1 }), "1 result");
    assert.equal(t("list.count", { count: 0 }), "0 results");
    assert.equal(t("list.count", { count: 2 }), "2 results");
    assert.equal(t("list.count"), "{count} results");
  });
  withLanguage("ja", () => assert.equal(t("list.count", { count: 1 }), "全 1 件"));
  assert.equal(t("list.count", { count: 1 }), "共 1 筆結果");
});

test("不認得的鍵回傳鍵名；baseText 是繁體中文的原文", () => {
  assert.equal(t("no.such.key"), "no.such.key");
  assert.equal(withLanguage("en", () => baseText("domain.engineering")), "工程");
  assert.equal(baseText("no.such.key"), "");
});

test("applyStatic 換掉 data-i18n 的文字與 data-i18n-attr 的屬性", () => {
  const text = { dataset: { i18n: "nav.home" }, textContent: "成果庫" };
  const attributes = {};
  const input = {
    dataset: { i18nAttr: " placeholder:top.searchPlaceholder  aria-label:top.searchLabel broken " },
    setAttribute: (name, value) => (attributes[name] = value),
  };
  const root = {
    querySelectorAll: (selector) => (selector === "[data-i18n]" ? [text] : selector === "[data-i18n-attr]" ? [input] : []),
  };
  withLanguage("en", () => applyStatic(root));
  assert.equal(text.textContent, "Library");
  assert.deepEqual(attributes, { placeholder: "Search titles, summaries or full text…", "aria-label": "Search memories" });
});

// ------------------------------------------------------------------ 頁面（index.html）

const HTML = readFileSync(new URL("../../src/hands/web/index.html", import.meta.url), "utf8");
const decode = (text) => text.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&amp;/g, "&");

test("頁面上 data-i18n 的元素只有文字，鍵都在字典裡，文字就是繁體中文的原文", () => {
  const total = [...HTML.matchAll(/\sdata-i18n="/g)].length;
  const matches = [...HTML.matchAll(/<([a-z0-9]+)\b[^>]*\sdata-i18n="([^"]+)"[^>]*>([^<]*)<\/\1>/g)];
  assert.ok(total > 50, `只找到 ${total} 個 data-i18n`);
  assert.equal(matches.length, total, "有 data-i18n 的元素裡面不能有其他元素");
  for (const [, , key, text] of matches) {
    assert.ok(MESSAGES[key], `字典裡沒有 ${key}`);
    assert.equal(decode(text), MESSAGES[key]["zh-Hant"], key);
  }
});

test("頁面上 data-i18n-attr 的鍵都在字典裡，屬性就是繁體中文的原文", () => {
  const tags = [...HTML.matchAll(/<[a-z0-9]+\b[^>]*\sdata-i18n-attr="([^"]+)"[^>]*>/g)];
  assert.ok(tags.length > 10, `只找到 ${tags.length} 個 data-i18n-attr`);
  for (const [tag, spec] of tags) {
    for (const pair of spec.trim().split(/\s+/)) {
      const [name, key] = pair.split(":");
      assert.ok(MESSAGES[key], `字典裡沒有 ${key}`);
      const value = tag.match(new RegExp(`\\s${name}="([^"]*)"`));
      assert.ok(value, `${key}：元素沒有 ${name} 屬性`);
      assert.equal(decode(value[1]), MESSAGES[key]["zh-Hant"], `${key}（${name}）`);
    }
  }
});

test("兩個語言選單都列四種語言，用各自的名稱，並標上 lang", () => {
  for (const id of ["ui-lang", "settings-lang"]) {
    const select = HTML.match(new RegExp(`<select id="${id}">(.*?)</select>`));
    assert.ok(select, id);
    const options = [...select[1].matchAll(/<option value="([^"]+)" lang="([^"]+)">([^<]+)<\/option>/g)].map(([, value, lang, name]) => [value, lang, name]);
    assert.deepEqual(options, [
      ["zh-Hant", "zh-Hant", "繁體中文"],
      ["en", "en", "English"],
      ["ja", "ja", "日本語"],
      ["ko", "ko", "한국어"],
    ]);
  }
});

// ------------------------------------------------------------------ 程式用到的鍵（0.3.4）

const JS_DIR = new URL("../../src/hands/web/js/", import.meta.url);
// 去掉註解：整行的 // 註解，以及從行首開始的 /* */ 區塊（授權聲明）。註解裡提到的鍵不算用到。
const code = (text) =>
  text
    .replace(/^\s*\/\*[\s\S]*?\*\//gm, "")
    .split("\n")
    .filter((line) => !line.trim().startsWith("//"))
    .join("\n");
const SOURCES = Object.fromEntries(
  readdirSync(JS_DIR)
    .filter((name) => name.endsWith(".js") && name !== "messages.js")
    .map((name) => [name, code(readFileSync(new URL(name, JS_DIR), "utf8"))]),
);
// 像鍵名的字串（a.b 形式）裡，這幾個不是字典的鍵：localStorage 與 sessionStorage 的鍵、選擇器、網域。
const NOT_KEYS = new Set(["hands.lang", "hands.theme", "hands.reopen", "hands.sidebar", "a.card", "github.com"]);
// 組合出來的鍵：內建領域（labels.js 的 domainLabel）與錯誤代碼（text.js 的 apiErrorMessage）。
const PREFIXES = ["domain.", "error.code."];
const PAGE_KEYS = [
  ...[...HTML.matchAll(/\sdata-i18n="([^"]+)"/g)].map((match) => match[1]),
  ...[...HTML.matchAll(/\sdata-i18n-attr="([^"]+)"/g)].flatMap((match) => match[1].trim().split(/\s+/).map((pair) => pair.split(":")[1])),
];

test("程式裡像鍵名的字串都在字典裡", () => {
  // 19 個模組，扣掉字典本身。
  assert.equal(Object.keys(SOURCES).length, 19, Object.keys(SOURCES).join(","));
  for (const [name, source] of Object.entries(SOURCES)) {
    for (const [, key] of source.matchAll(/"([a-z]+(?:\.[a-zA-Z_]+)+)"/g)) {
      if (!NOT_KEYS.has(key)) assert.ok(MESSAGES[key], `${name}：字典裡沒有 ${key}`);
    }
    for (const [, key] of source.matchAll(/\bt\(\s*"([^"]+)"/g)) assert.ok(MESSAGES[key], `${name}：t("${key}")`);
  }
});

test("字典裡每個鍵都有地方用到", () => {
  const used = new Set(PAGE_KEYS);
  for (const source of Object.values(SOURCES)) {
    for (const [, key] of source.matchAll(/"([a-z]+(?:\.[a-zA-Z_]+)+)"/g)) used.add(key);
    for (const [, key] of source.matchAll(/\bt\(\s*"([^"]+)"/g)) used.add(key);
  }
  const unused = Object.keys(MESSAGES).filter((key) => !used.has(key) && !PREFIXES.some((prefix) => key.startsWith(prefix)));
  assert.deepEqual(unused, []);
});
