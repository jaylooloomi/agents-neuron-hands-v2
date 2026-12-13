import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const SOURCE = readFileSync(new URL("../../src/hands/web/js/layout.js", import.meta.url), "utf8");

// 在假的 window、document 與 localStorage 裡執行 layout.js（它是一般 script，不是模組）。
function boot({ saved = null, storageThrows = false } = {}) {
  const store = new Map(saved === null ? [] : [["hands.sidebar", saved]]);
  const windowListeners = {};
  const events = [];
  const properties = new Map();
  const blocked = () => {
    if (storageThrows) throw new Error("blocked");
  };
  const localStorage = {
    getItem: (key) => (blocked(), store.has(key) ? store.get(key) : null),
    setItem: (key, value) => (blocked(), store.set(key, String(value))),
    removeItem: (key) => (blocked(), store.delete(key)),
  };
  const documentElement = { style: { setProperty: (name, value) => properties.set(name, value) } };
  const window = {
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
    layout: window.handsLayout,
    width: () => properties.get("--sidebar-w"),
    store,
    events,
    otherTab(key, newValue) {
      for (const listener of windowListeners.storage || []) listener({ key, newValue });
    },
  };
}

test("沒有記過寬度時用預設的 248px，畫面畫出來之前就套用；預設也是最窄的寬度", () => {
  const page = boot();
  assert.equal(page.width(), "248px");
  assert.equal(page.layout.width(), 248);
  assert.deepEqual([page.layout.min, page.layout.max, page.layout.initial], [248, 400, 248]);
  assert.deepEqual({ ...page.events.at(-1) }, { width: 248 });
});

test("記過的寬度在載入時套用；超出範圍時改成邊界，不是數字時用預設", () => {
  assert.equal(boot({ saved: "320" }).width(), "320px");
  assert.equal(boot({ saved: "200" }).width(), "248px");
  assert.equal(boot({ saved: "999" }).width(), "400px");
  assert.equal(boot({ saved: "301.6" }).width(), "302px");
  for (const saved of ["", "  ", "wide", "NaN", "Infinity"]) assert.equal(boot({ saved }).width(), "248px", saved);
});

test("調整後記住；拖拉途中不記；回到預設時清掉紀錄", () => {
  const page = boot();
  page.layout.set(300, { save: false });
  assert.equal(page.width(), "300px");
  assert.equal(page.store.has("hands.sidebar"), false);
  page.layout.set(310);
  assert.equal(page.store.get("hands.sidebar"), "310");
  assert.equal(page.layout.set(1000), 400);
  assert.equal(page.store.get("hands.sidebar"), "400");
  assert.equal(page.layout.set("x"), 400);
  assert.equal(page.layout.set(null), 400);
  page.layout.reset();
  assert.equal(page.width(), "248px");
  assert.equal(page.store.has("hands.sidebar"), false);
  page.layout.set(260);
  page.layout.set(248);
  assert.equal(page.store.has("hands.sidebar"), false);
});

test("localStorage 不能用時照樣調整，只是不記住", () => {
  const page = boot({ storageThrows: true });
  assert.equal(page.width(), "248px");
  assert.equal(page.layout.set(330), 330);
  assert.equal(page.width(), "330px");
});

test("其他分頁改了寬度，這一頁跟著變；清掉網站資料時回到預設", () => {
  const page = boot({ saved: "300" });
  page.otherTab("hands.theme", "dark");
  assert.equal(page.width(), "300px");
  page.otherTab("hands.sidebar", "360");
  assert.equal(page.width(), "360px");
  page.otherTab(null, null);
  assert.equal(page.width(), "248px");
});
