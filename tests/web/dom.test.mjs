import assert from "node:assert/strict";
import test from "node:test";

import { fill } from "../../src/hands/web/js/dom.js";

// 只記錄收到什麼的假節點（Node 沒有 DOM）。
const fakeNode = () => ({
  received: null,
  replaceChildren(...children) {
    this.received = children;
  },
});

test("fill：略過 null、undefined、false，攤平陣列，不會出現文字 null", () => {
  const node = fakeNode();
  assert.equal(fill(node, "a", null, undefined, false, ["b", [null, "c"]], 0, ""), node);
  assert.deepEqual(node.received, ["a", "b", "c", 0, ""]);
});

test("fill：沒有子節點時清空", () => {
  const node = fakeNode();
  fill(node, null);
  assert.deepEqual(node.received, []);
});
