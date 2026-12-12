import { test } from "node:test";
import assert from "node:assert/strict";
import { describeSync, formatTime, shortcutLabel, splitSentences } from "../../src/hands/web/js/text.js";

test("適用情境：在句號與分號後切開，括號與引號裡的不切", () => {
  assert.deepEqual(splitSentences("修改正式資料前（含批次更新。手動修正）。不適用於測試環境。"), [
    "修改正式資料前（含批次更新。手動修正）。",
    "不適用於測試環境。",
  ]);
  assert.deepEqual(splitSentences("要先備份；再修改。"), ["要先備份；", "再修改。"]);
  assert.deepEqual(splitSentences("使用者說「先做。再看」的時候"), ["使用者說「先做。再看」的時候"]);
  assert.deepEqual(splitSentences("第一句。 第二句"), ["第一句。", "第二句"]);
  assert.deepEqual(splitSentences("只有一句"), ["只有一句"]);
  assert.deepEqual(splitSentences("  "), []);
  assert.deepEqual(splitSentences(null), []);
});

test("適用情境：有換行時照行切，去掉清單符號，不再切句", () => {
  assert.deepEqual(splitSentences("- 第一項\n* 第二項。還有。\n\n3. 第三項\n4、第四項"), [
    "第一項",
    "第二項。還有。",
    "第三項",
    "第四項",
  ]);
  assert.deepEqual(splitSentences("2026 年起適用\n3.5 版以後"), ["2026 年起適用", "3.5 版以後"]);
});

test("時間以本機時間顯示到分鐘；無法解析時照原文", () => {
  assert.equal(formatTime("2026-12-13T00:41:00"), "2026-12-13 00:41");
  assert.equal(formatTime("不是時間"), "不是時間");
  assert.equal(formatTime(""), "");
  assert.equal(formatTime(null), "");
});

test("快捷鍵：Mac 顯示 ⌘ K，其他系統顯示 Ctrl K", () => {
  assert.equal(shortcutLabel({ platform: "MacIntel" }), "⌘ K");
  assert.equal(shortcutLabel({ userAgentData: { platform: "macOS" } }), "⌘ K");
  assert.equal(shortcutLabel({ userAgentData: { platform: "Windows" }, platform: "Win32" }), "Ctrl K");
  assert.equal(shortcutLabel({}), "Ctrl K");
  assert.equal(shortcutLabel(undefined), "Ctrl K");
});

test("同步狀態：每種狀態的文字、圖示與顏色", () => {
  assert.deepEqual(describeSync({ enabled: false }), {
    key: "disabled",
    label: "未啟用同步",
    icon: "cloud-off",
    tone: "muted",
    spin: false,
    filled: false,
    detail: "",
  });
  const synced = describeSync({ enabled: true, state: "synced", last_push_ok_at: "2026-12-13T00:41:00" });
  assert.equal(synced.label, "已同步");
  assert.equal(synced.tone, "success");
  assert.equal(synced.filled, true);
  assert.equal(synced.detail, "最後一次推送：2026-12-13 00:41");
  const pending = describeSync({ enabled: true, state: "pending_push", last_error_code: "offline" });
  assert.equal(pending.label, "待推送");
  assert.equal(pending.tone, "warn");
  assert.equal(pending.detail, "原因：離線");
  assert.equal(describeSync({ enabled: true, state: "running" }).spin, true);
  assert.equal(describeSync({ enabled: true, state: "scheduled" }).label, "同步中");
  assert.equal(describeSync({ enabled: true, state: "behind" }).label, "待同步");
  const failed = describeSync({ enabled: true, state: "snapshot_failed", last_error_code: "sync_failed" });
  assert.equal(failed.tone, "danger");
  assert.match(failed.detail, /原因：/);
  assert.match(describeSync({ enabled: true, state: "synced", push_enabled: false }).detail, /推送已關閉/);
  assert.equal(describeSync(null).label, "無法取得同步狀態");
  assert.equal(describeSync({ enabled: true, state: "以後才有的狀態" }).key, "unknown");
});
