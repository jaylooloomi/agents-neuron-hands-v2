import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { GLYPHS, ICONS, LOGO } from "../../src/hands/web/js/icons.js";
import { BASIS, DOMAIN_FALLBACK_ICON, DOMAIN_ICONS, KINDS, STATUS, SYNC_STATES, UNASSIGNED_ICON, VERIFICATION } from "../../src/hands/web/js/labels.js";

const TAGS = new Set(["path", "circle", "rect", "line", "polyline", "polygon", "ellipse"]);
const ATTRS = new Set(["d", "cx", "cy", "r", "x", "y", "width", "height", "rx", "ry", "x1", "y1", "x2", "y2", "points"]);
const SAFE = /^[0-9A-Za-z .,-]+$/;

test("每個圖示只用安全的圖形、屬性與字元", () => {
  assert.ok(Object.keys(ICONS).length >= 30);
  for (const [name, shapes] of Object.entries(ICONS)) {
    assert.ok(shapes.length > 0, name);
    for (const [tag, attrs] of shapes) {
      assert.ok(TAGS.has(tag), `${name}: ${tag}`);
      for (const [key, value] of Object.entries(attrs)) {
        assert.ok(ATTRS.has(key) || (key === "fill" && value === "currentColor"), `${name}: ${key}`);
        assert.match(String(value), SAFE, `${name}: ${value}`);
      }
    }
  }
});

test("logo 只用圓角矩形", () => {
  for (const [tag, attrs] of LOGO) {
    assert.equal(tag, "rect");
    for (const value of Object.values(attrs)) assert.match(String(value), /^[0-9A-Za-z .,()-]+$/);
  }
});

test("對照表與畫面用到的圖示都存在", () => {
  const used = [
    ...Object.values(KINDS).map((kind) => kind.icon),
    ...Object.values(DOMAIN_ICONS),
    DOMAIN_FALLBACK_ICON,
    UNASSIGNED_ICON,
    ...[BASIS, VERIFICATION, STATUS, SYNC_STATES].flatMap((map) => Object.values(map).map((entry) => entry.icon)),
    "layers",
    "search",
    "chevron-right",
    "chevron-down",
    "copy",
    "check",
    "info",
    "panel-left",
    "arrow-left",
    "x",
    "chart-no-axes-column",
    "settings",
    "user",
    "sun",
    "moon",
    "circle-question-mark",
    "hard-drive",
  ];
  for (const name of used) assert.ok(ICONS[name], name);
  assert.ok(GLYPHS.github, "github");
});

test("實心圖示只有 path 與 d，字元安全，名稱不和線條圖示重複", () => {
  assert.deepEqual(Object.keys(GLYPHS), ["github"]);
  for (const [name, shapes] of Object.entries(GLYPHS)) {
    assert.ok(!ICONS[name], name);
    assert.ok(shapes.length > 0, name);
    for (const [tag, attrs] of shapes) {
      assert.equal(tag, "path", name);
      assert.deepEqual(Object.keys(attrs), ["d"], name);
      assert.match(attrs.d, SAFE, name);
    }
  }
});

test("頁面骨架的 data-icon 名稱都存在", () => {
  const html = readFileSync(new URL("../../src/hands/web/index.html", import.meta.url), "utf8");
  const names = [...html.matchAll(/data-icon="([^"]+)"/g)].map((match) => match[1]);
  assert.ok(names.length >= 10);
  for (const name of names) assert.ok(ICONS[name] || GLYPHS[name], name);
});

test("icons.js 附上 Lucide 的 ISC 授權、Feather 與 Octicons 的 MIT 授權全文", () => {
  const source = readFileSync(new URL("../../src/hands/web/js/icons.js", import.meta.url), "utf8");
  for (const text of [
    "ISC License",
    "Copyright (c) 2026 Lucide Icons and Contributors",
    "The MIT License (MIT)",
    "Copyright (c) 2013-present Cole Bemis",
    "THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND",
    "Copyright (c) 2026 GitHub Inc.",
    "標誌使用規範",
  ]) {
    assert.ok(source.includes(text), text);
  }
});
