import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const SOURCE = readFileSync(new URL("../../src/hands/web/js/theme.js", import.meta.url), "utf8");

// 在假的 window、document 與 localStorage 裡執行 theme.js（它是一般 script，不是模組）。
function boot({ saved = null, systemDark = false, storageThrows = false } = {}) {
  const store = new Map(saved === null ? [] : [["hands.theme", saved]]);
  const mediaListeners = [];
  const windowListeners = {};
  const events = [];
  const media = {
    matches: systemDark,
    addEventListener: (type, listener) => mediaListeners.push(listener),
  };
  const localStorage = {
    getItem: (key) => {
      if (storageThrows) throw new Error("blocked");
      return store.has(key) ? store.get(key) : null;
    },
    setItem: (key, value) => {
      if (storageThrows) throw new Error("blocked");
      store.set(key, String(value));
    },
    removeItem: (key) => {
      if (storageThrows) throw new Error("blocked");
      store.delete(key);
    },
  };
  const documentElement = { dataset: {} };
  const window = {
    matchMedia: () => media,
    localStorage,
    addEventListener: (type, listener) => {
      (windowListeners[type] ||= []).push(listener);
    },
  };
  const document = { documentElement, dispatchEvent: (event) => events.push(event.detail) };
  class CustomEvent {
    constructor(type, init) {
      this.type = type;
      this.detail = init.detail;
    }
  }
  vm.runInNewContext(SOURCE, { window, document, CustomEvent });
  return {
    theme: window.handsTheme,
    html: documentElement,
    store,
    events,
    systemChange(dark) {
      media.matches = dark;
      for (const listener of mediaListeners) listener();
    },
    otherTab(key, newValue) {
      for (const listener of windowListeners.storage || []) listener({ key, newValue });
    },
  };
}

test("沒有選過時跟隨系統，系統切換時跟著變", () => {
  const page = boot({ systemDark: true });
  assert.equal(page.html.dataset.theme, "dark");
  assert.equal(page.theme.choice(), "system");
  page.systemChange(false);
  assert.equal(page.html.dataset.theme, "light");
  assert.deepEqual({ ...page.events.at(-1) }, { choice: "system", theme: "light" });
});

test("選了淺色或深色就記住，不再跟著系統變", () => {
  const page = boot({ systemDark: false });
  page.theme.set("dark");
  assert.equal(page.html.dataset.theme, "dark");
  assert.equal(page.store.get("hands.theme"), "dark");
  page.systemChange(false);
  assert.equal(page.html.dataset.theme, "dark");
  page.theme.set("system");
  assert.equal(page.store.has("hands.theme"), false);
  assert.equal(page.html.dataset.theme, "light");
});

test("重新整理後沿用記住的選擇；不認得的值當成跟隨系統", () => {
  assert.equal(boot({ saved: "light", systemDark: true }).html.dataset.theme, "light");
  const odd = boot({ saved: "purple", systemDark: true });
  assert.equal(odd.theme.choice(), "system");
  assert.equal(odd.html.dataset.theme, "dark");
});

test("其他分頁改了選擇，這一頁也跟著變", () => {
  const page = boot({ systemDark: false });
  page.otherTab("hands.theme", "dark");
  assert.equal(page.html.dataset.theme, "dark");
  page.otherTab("other-key", "light");
  assert.equal(page.html.dataset.theme, "dark");
  page.otherTab("hands.theme", null);
  assert.equal(page.theme.choice(), "system");
  assert.equal(page.html.dataset.theme, "light");
});

test("localStorage 不能用時照樣切換，只是不會記住", () => {
  const page = boot({ storageThrows: true, systemDark: false });
  assert.equal(page.html.dataset.theme, "light");
  page.theme.set("dark");
  assert.equal(page.html.dataset.theme, "dark");
});
