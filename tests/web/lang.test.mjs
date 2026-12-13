import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const SOURCE = readFileSync(new URL("../../src/hands/web/js/lang.js", import.meta.url), "utf8");

const HOME = "http://127.0.0.1:48731/";

// 在假的 window、document、navigator、localStorage 與網址裡執行 lang.js（它是一般 script，不是模組）。
// storageThrows：瀏覽器封鎖網站資料，讀寫都失敗；setThrows：讀得到舊的、寫不進新的（空間滿了）。
// 重新載入時記下當時的網址；要看重新載入後的樣子，用那個網址再 boot 一次。
function boot({ saved = null, languages = ["zh-TW"], language = undefined, storageThrows = false, setThrows = false, url = HOME } = {}) {
  const store = new Map(saved === null ? [] : [["hands.lang", saved]]);
  const timers = [];
  const attributes = new Map();
  const reloads = [];
  const localStorage = {
    getItem: (key) => {
      if (storageThrows) throw new Error("blocked");
      return store.has(key) ? store.get(key) : null;
    },
    setItem: (key, value) => {
      if (storageThrows || setThrows) throw new Error(storageThrows ? "blocked" : "quota");
      store.set(key, String(value));
    },
  };
  const location = {
    href: url,
    get search() {
      return new URL(location.href).search;
    },
    reload: () => reloads.push(location.href),
  };
  const history = {
    state: null,
    replaceState: (state, title, next) => {
      location.href = new URL(next, location.href).href;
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
    location,
    history,
    setTimeout: (callback, delay) => timers.push({ callback, delay }),
  };
  vm.runInNewContext(SOURCE, { window, document: { documentElement }, navigator, URL, URLSearchParams });
  return {
    lang: window.handsLang,
    html: documentElement,
    store,
    timers,
    location,
    reloads,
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

test("網址的 ?lang= 比記住的選擇優先；不認得的值不算", () => {
  const page = boot({ saved: "ja", languages: ["en-US"], url: `${HOME}?lang=ko#M01` });
  assert.equal(page.lang.choice(), "ko");
  assert.equal(page.html.lang, "ko");
  const odd = boot({ saved: "ja", languages: ["en-US"], url: `${HOME}?lang=fr` });
  assert.equal(odd.lang.choice(), "ja");
  const empty = boot({ languages: ["ko"], url: `${HOME}?lang=` });
  assert.equal(empty.lang.choice(), null);
  assert.equal(empty.lang.resolved(), "ko");
});

test("set 只接受支援的語言，寫入 localStorage 並改 <html lang>，回傳有沒有記住", () => {
  const page = boot({ languages: ["zh-TW"] });
  assert.deepEqual([...page.lang.supported], ["zh-Hant", "en", "ja", "ko"]);
  assert.equal(page.lang.set("ko"), true);
  assert.equal(page.store.get("hands.lang"), "ko");
  assert.equal(page.lang.choice(), "ko");
  assert.equal(page.html.lang, "ko");
  assert.equal(page.lang.set("xx"), false);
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
  assert.equal(page.lang.set("en"), false);
  assert.equal(page.lang.resolved(), "en");
  assert.equal(page.html.lang, "en");
});

test("switchTo 記得住時：寫進 localStorage，網址不帶 ?lang=，重新載入（# 不變）", () => {
  const page = boot({ url: `${HOME}#M01` });
  page.lang.switchTo("ja");
  assert.equal(page.store.get("hands.lang"), "ja");
  assert.deepEqual(page.reloads, [`${HOME}#M01`]);
  // 網址原本帶 ?lang=（之前記不住時留下的）：記得住了就拿掉，其他參數不動。
  const carried = boot({ url: `${HOME}?v=1&lang=ko#M01` });
  carried.lang.switchTo("en");
  assert.equal(carried.store.get("hands.lang"), "en");
  assert.deepEqual(carried.reloads, [`${HOME}?v=1#M01`]);
  assert.equal(boot({ saved: "en", url: carried.reloads[0] }).lang.resolved(), "en");
});

test("switchTo 記不住時（瀏覽器封鎖網站資料）：語言放在網址的 ?lang=，重新載入後照樣是新的語言", () => {
  const page = boot({ storageThrows: true, languages: ["zh-TW"], url: `${HOME}?v=1#M01` });
  page.lang.switchTo("en");
  assert.deepEqual(page.reloads, [`${HOME}?v=1&lang=en#M01`]);
  const reloaded = boot({ storageThrows: true, languages: ["zh-TW"], url: page.reloads[0] });
  assert.equal(reloaded.lang.resolved(), "en");
  assert.equal(reloaded.html.lang, "en");
});

test("switchTo 讀得到舊的、寫不進新的（空間滿了）：網址的 ?lang= 蓋過舊的選擇", () => {
  const page = boot({ saved: "ja", setThrows: true, url: `${HOME}#M01` });
  page.lang.switchTo("ko");
  assert.equal(page.store.get("hands.lang"), "ja");
  assert.deepEqual(page.reloads, [`${HOME}?lang=ko#M01`]);
  assert.equal(boot({ saved: "ja", setThrows: true, url: page.reloads[0] }).lang.resolved(), "ko");
});

test("switchTo 不接受不支援的語言：不改、不重新載入", () => {
  const page = boot({ saved: "ja", url: `${HOME}#M01` });
  page.lang.switchTo("xx");
  assert.equal(page.lang.resolved(), "ja");
  assert.deepEqual(page.reloads, []);
  assert.equal(page.location.href, `${HOME}#M01`);
});

test("兩個語言選單都交給 switchTo 換語言，不自己重新載入", () => {
  const panels = readFileSync(new URL("../../src/hands/web/js/panels.js", import.meta.url), "utf8");
  assert.match(panels, /lang\.switchTo\(select\.value\)/);
  assert.doesNotMatch(panels, /location\.reload/);
});
