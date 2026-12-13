import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const SOURCE = readFileSync(new URL("../../src/hands/web/js/lang.js", import.meta.url), "utf8");

// 在假的 window、document、navigator 與 localStorage 裡執行 lang.js（它是一般 script，不是模組）。
function boot({ saved = null, languages = ["zh-TW"], language = undefined, storageThrows = false } = {}) {
  const store = new Map(saved === null ? [] : [["hands.lang", saved]]);
  const timers = [];
  const attributes = new Map();
  const localStorage = {
    getItem: (key) => {
      if (storageThrows) throw new Error("blocked");
      return store.has(key) ? store.get(key) : null;
    },
    setItem: (key, value) => {
      if (storageThrows) throw new Error("blocked");
      store.set(key, String(value));
    },
  };
  const documentElement = {
    lang: "zh-Hant",
    setAttribute: (name, value) => attributes.set(name, String(value)),
    removeAttribute: (name) => attributes.delete(name),
    hasAttribute: (name) => attributes.has(name),
  };
  const navigator = { languages, language: language ?? (languages && languages[0]) };
  const window = {
    localStorage,
    setTimeout: (callback, delay) => timers.push({ callback, delay }),
  };
  vm.runInNewContext(SOURCE, { window, document: { documentElement }, navigator });
  return {
    lang: window.handsLang,
    html: documentElement,
    store,
    timers,
    runTimers() {
      for (const timer of timers.splice(0)) timer.callback();
    },
  };
}

test("沒有選過時跟隨瀏覽器的語言", () => {
  const cases = [
    [["zh-TW"], "zh-Hant"],
    [["zh-CN"], "zh-Hant"],
    [["zh"], "zh-Hant"],
    [["zh-Hant-HK"], "zh-Hant"],
    [["ja-JP"], "ja"],
    [["ko"], "ko"],
    [["en-US", "zh-TW"], "en"],
    [["fr-FR", "ja"], "ja"],
    [["fr-FR", "de"], "en"],
    [[], "en"],
  ];
  for (const [languages, expected] of cases) {
    const page = boot({ languages, language: languages[0] || "" });
    assert.equal(page.lang.resolved(), expected, languages.join(","));
    assert.equal(page.html.lang, expected);
    assert.equal(page.lang.choice(), null);
  }
});

test("沒有 navigator.languages 時看 navigator.language", () => {
  assert.equal(boot({ languages: null, language: "ko-KR" }).lang.resolved(), "ko");
  assert.equal(boot({ languages: null, language: "" }).lang.resolved(), "en");
});

test("選過的語言記在 localStorage，重新整理後沿用；不認得的值當成沒選過", () => {
  const page = boot({ saved: "ja", languages: ["en-US"] });
  assert.equal(page.lang.choice(), "ja");
  assert.equal(page.html.lang, "ja");
  const odd = boot({ saved: "fr", languages: ["ko"] });
  assert.equal(odd.lang.choice(), null);
  assert.equal(odd.lang.resolved(), "ko");
});

test("set 只接受支援的語言，寫入 localStorage 並改 <html lang>", () => {
  const page = boot({ languages: ["zh-TW"] });
  assert.deepEqual([...page.lang.supported], ["zh-Hant", "en", "ja", "ko"]);
  page.lang.set("ko");
  assert.equal(page.store.get("hands.lang"), "ko");
  assert.equal(page.lang.choice(), "ko");
  assert.equal(page.html.lang, "ko");
  page.lang.set("xx");
  assert.equal(page.store.get("hands.lang"), "ko");
  assert.equal(page.lang.resolved(), "ko");
});

test("不是繁體中文時先隱藏頁面，等換好文字；2 秒後無論如何都會顯示", () => {
  const english = boot({ languages: ["en"] });
  assert.equal(english.html.hasAttribute("data-i18n-pending"), true);
  assert.equal(english.timers.length, 1);
  assert.equal(english.timers[0].delay, 2000);
  english.runTimers();
  assert.equal(english.html.hasAttribute("data-i18n-pending"), false);
  const chinese = boot({ languages: ["zh-TW"] });
  assert.equal(chinese.html.hasAttribute("data-i18n-pending"), false);
  assert.equal(chinese.timers.length, 0);
});

test("localStorage 不能用時照樣跟隨瀏覽器，set 只在這一頁有效", () => {
  const page = boot({ storageThrows: true, languages: ["ja"] });
  assert.equal(page.lang.resolved(), "ja");
  page.lang.set("en");
  assert.equal(page.lang.resolved(), "en");
  assert.equal(page.html.lang, "en");
});
