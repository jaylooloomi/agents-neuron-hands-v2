import { test } from "node:test";
import assert from "node:assert/strict";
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
