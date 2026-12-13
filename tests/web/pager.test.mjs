// 清單分頁（pager.js）：成果與已沉澱的對話共用。用假的 IntersectionObserver 與按鈕測試，不需要瀏覽器。
import { test } from "node:test";
import assert from "node:assert/strict";
import { createPager } from "../../src/hands/web/js/pager.js";

class FakeObserver {
  constructor(callback) {
    this.callback = callback;
    this.watching = new Set();
    FakeObserver.last = this;
  }
  observe(node) {
    this.watching.add(node);
  }
  unobserve(node) {
    this.watching.delete(node);
  }
  // 底部進到畫面附近
  fire() {
    this.callback([{ isIntersecting: true }]);
  }
}
globalThis.IntersectionObserver = FakeObserver;

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((ok, fail) => {
    resolve = ok;
    reject = fail;
  });
  return { promise, resolve, reject };
}

function setup(responses) {
  const end = { name: "end" };
  const more = {
    hidden: true,
    addEventListener(type, handler) {
      this.click = handler;
    },
  };
  const calls = { fetch: [], start: 0, pages: [], errors: [] };
  const pager = createPager({
    end,
    more,
    fetchPage: (offset) => {
      calls.fetch.push(offset);
      const next = responses.shift();
      return next instanceof Error ? Promise.reject(next) : next && next.promise ? next.promise : Promise.resolve(next);
    },
    onStart: () => (calls.start += 1),
    onPage: (result, append) => calls.pages.push([result.items, append]),
    onError: (error) => calls.errors.push(error.message),
  });
  return { pager, end, more, calls, observer: FakeObserver.last };
}

const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

test("第一頁換掉清單，底部進到畫面時接著載入下一頁，最後一頁之後不再觀察", async () => {
  const { pager, end, calls, observer } = setup([
    { items: [1, 2], next_offset: 2 },
    { items: [3], next_offset: null },
  ]);
  await pager.load();
  assert.deepEqual(calls.pages, [[[1, 2], false]]);
  assert.equal(calls.start, 1);
  assert.ok(observer.watching.has(end));
  observer.fire();
  await tick();
  assert.deepEqual(calls.fetch, [0, 2]);
  assert.deepEqual(calls.pages[1], [[3], true]);
  assert.equal(observer.watching.has(end), false);
  observer.fire();
  await tick();
  assert.deepEqual(calls.fetch, [0, 2]);
});

test("換條件時，舊條件晚回來的第一頁被丟掉", async () => {
  const old = deferred();
  const { pager, calls } = setup([old, { items: ["新"], next_offset: null }]);
  const first = pager.load();
  await pager.load();
  old.resolve({ items: ["舊"], next_offset: 50 });
  await first;
  assert.deepEqual(calls.pages, [[["新"], false]]);
});

test("下一頁失敗時停掉自動載入，改用「載入更多」重試", async () => {
  const { pager, end, more, calls, observer } = setup([
    { items: [1], next_offset: 1 },
    new Error("暫時讀不到"),
    { items: [2], next_offset: null },
  ]);
  await pager.load();
  observer.fire();
  await tick();
  assert.equal(more.hidden, false);
  assert.equal(observer.watching.has(end), false);
  assert.deepEqual(calls.errors, []);
  more.click();
  await tick();
  assert.equal(more.hidden, true);
  assert.deepEqual(calls.fetch, [0, 1, 1]);
  assert.deepEqual(calls.pages[1], [[2], true]);
});

test("第一頁失敗時交給 onError，也不再自動載入", async () => {
  const { pager, end, calls, observer } = setup([new Error("hands 服務沒有在執行")]);
  await pager.load();
  assert.deepEqual(calls.errors, ["hands 服務沒有在執行"]);
  assert.equal(observer.watching.has(end), false);
});

test("舊條件的下一頁晚回來時，不擋住新條件的下一頁", async () => {
  const slow = deferred();
  const { pager, calls, observer } = setup([
    { items: [1], next_offset: 1 },
    slow,
    { items: ["新"], next_offset: 1 },
    { items: ["新 2"], next_offset: null },
  ]);
  await pager.load();
  observer.fire();
  await pager.load();
  slow.resolve({ items: ["舊的下一頁"], next_offset: null });
  await tick();
  observer.fire();
  await tick();
  assert.deepEqual(calls.fetch, [0, 1, 0, 1]);
  assert.deepEqual(calls.pages, [
    [[1], false],
    [["新"], false],
    [["新 2"], true],
  ]);
});
