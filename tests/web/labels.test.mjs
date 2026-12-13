import { test } from "node:test";
import assert from "node:assert/strict";
import {
  BASIS,
  domainLabel,
  FIELD_LABELS,
  KIND_ORDER,
  KINDS,
  labelOf,
  SESSION_STATUS,
  SESSION_VIA,
  STATUS,
  SYNC_ERRORS,
  SYNC_STATES,
  unassignedLabel,
  VERIFICATION,
} from "../../src/hands/web/js/labels.js";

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

test("標籤照目前的語言顯示，呼叫的地方不用改", () => {
  assert.equal(KINDS.experience.label, "經驗");
  assert.equal(KINDS.preference.short, "偏好");
  assert.equal(KINDS.preference.icon, "sliders-knobs");
  withLanguage("en", () => {
    assert.equal(KINDS.experience.label, "Experience");
    assert.equal(KINDS.preference.short, "Preference");
    assert.equal(labelOf(STATUS, "active"), "Active");
    assert.equal(labelOf(FIELD_LABELS, "summary"), "Summary");
    assert.equal(labelOf(FIELD_LABELS, "unknown_field"), "unknown_field");
    assert.equal(SYNC_ERRORS.offline, "Offline");
    assert.equal(SESSION_VIA.batch, "Batch distill");
    assert.equal(SYNC_STATES.running.label, SYNC_STATES.scheduled.label);
  });
  withLanguage("ko", () => assert.equal(BASIS.inference.label, "AI 추론"));
});

test("每個標籤在四種語言都有文字（不是鍵名）", () => {
  const maps = { BASIS, VERIFICATION, STATUS, SYNC_STATES, SESSION_STATUS };
  for (const lang of ["zh-Hant", "en", "ja", "ko"]) {
    withLanguage(lang, () => {
      for (const kind of KIND_ORDER) {
        assert.doesNotMatch(KINDS[kind].label, /^kind\./, `${lang} ${kind}`);
        assert.doesNotMatch(KINDS[kind].short, /^kind\./, `${lang} ${kind}`);
      }
      for (const [name, map] of Object.entries(maps)) {
        for (const [key, entry] of Object.entries(map)) assert.doesNotMatch(entry.label, /^[a-z]+\.[a-zA-Z.]+$/, `${lang} ${name}.${key}`);
      }
      for (const map of [SYNC_ERRORS, FIELD_LABELS, SESSION_VIA]) {
        for (const [key, value] of Object.entries(map)) assert.doesNotMatch(value, /^[a-z]+\.[a-zA-Z.]+$/, `${lang} ${key}`);
      }
    });
  }
});

test("內建領域的名稱還是預設的中文時才翻譯；改過名稱或自建的照存的名稱", () => {
  const builtIn = { code: "engineering", name: "工程" };
  const renamed = { code: "engineering", name: "軟體工程" };
  const custom = { code: "legal", name: "法務" };
  assert.equal(domainLabel(builtIn), "工程");
  assert.equal(domainLabel(null), "未指定");
  assert.equal(unassignedLabel(), "未指定");
  withLanguage("en", () => {
    assert.equal(domainLabel(builtIn), "Engineering");
    assert.equal(domainLabel({ code: "operations", name: "營運" }), "Operations");
    assert.equal(domainLabel(renamed), "軟體工程");
    assert.equal(domainLabel(custom), "法務");
    assert.equal(domainLabel({ code: "legal", name: "" }), "legal");
    assert.equal(domainLabel(null), "Unassigned");
  });
  withLanguage("ja", () => assert.equal(domainLabel(builtIn), "エンジニアリング"));
  withLanguage("ko", () => assert.equal(domainLabel(renamed), "軟體工程"));
});
