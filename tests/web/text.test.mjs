import { test } from "node:test";
import assert from "node:assert/strict";
import {
  describeAccount,
  describeStorage,
  describeSync,
  formatBytes,
  formatTime,
  shortcutLabel,
  splitSentences,
  themeToggleView,
} from "../../src/hands/web/js/text.js";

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

test("同步狀態：推送到 GitHub 時加上 GitHub，已同步換成 GitHub 標誌", () => {
  const synced = describeSync({ enabled: true, state: "synced", remote_host: "github.com", push_enabled: true });
  assert.equal(synced.label, "GitHub 已同步");
  assert.equal(synced.icon, "github");
  assert.equal(synced.tone, "plain");
  assert.equal(synced.filled, false);
  const pending = describeSync({ enabled: true, state: "pending_push", remote_host: "github.com" });
  assert.equal(pending.label, "GitHub 待推送");
  assert.equal(pending.icon, "clock");
  assert.equal(pending.tone, "warn");
  assert.equal(describeSync({ enabled: true, state: "running", remote_host: "github.com" }).label, "GitHub 同步中");
  // 推送關閉、其他主機、本機遠端或不明狀態：不加 GitHub。
  assert.equal(describeSync({ enabled: true, state: "synced", remote_host: "github.com", push_enabled: false }).label, "已同步");
  assert.equal(describeSync({ enabled: true, state: "synced", remote_host: "gitlab.com" }).label, "已同步");
  assert.equal(describeSync({ enabled: true, state: "synced", remote_host: null }).icon, "circle-check");
  assert.equal(describeSync({ enabled: true, state: "以後才有的狀態", remote_host: "github.com" }).label, "同步狀態不明");
});

test("容量：1024 進位、到小數一位", () => {
  assert.equal(formatBytes(0), "0 B");
  assert.equal(formatBytes(512), "512 B");
  assert.equal(formatBytes(1024), "1.0 KB");
  assert.equal(formatBytes(90068992), "85.9 MB");
  assert.equal(formatBytes(58091470848), "54.1 GB");
  assert.equal(formatBytes(5 * 1024 ** 5), "5120.0 TB");
  for (const bad of [null, undefined, "", -1, "abc", NaN]) assert.equal(formatBytes(bad), "");
});

test("本機儲存：大小、可用空間與磁碟已用比例", () => {
  const view = describeStorage({ home_bytes: 90068992, disk_total_bytes: 400, disk_free_bytes: 100 });
  assert.equal(view.label, "85.9 MB · 可用 100 B");
  assert.equal(view.ratio, 0.75);
  assert.equal(view.percent, 75);
  assert.match(view.detail, /不含執行環境/);
  assert.match(view.detail, /已用 75%/);
  assert.equal(describeStorage({ home_bytes: 1, disk_total_bytes: 10, disk_free_bytes: 20 }).ratio, 0);
  for (const bad of [null, undefined, {}, { home_bytes: 1, disk_total_bytes: 0, disk_free_bytes: 0 }]) {
    assert.equal(describeStorage(bad), null);
  }
});

test("帳號：頭像是遠端帳號的第一個字；本機遠端或沒有資料專案時沒有字", () => {
  const remote = describeAccount({
    path: "D:/data",
    branch: "main",
    remote: { host: "github.com", owner: "example-user", name: "hands-memory" },
    commit_name: "Test Writer",
  });
  assert.deepEqual(remote, {
    kind: "remote",
    initial: "E",
    owner: "example-user",
    host: "github.com",
    name: "hands-memory",
    commitName: "Test Writer",
  });
  const local = describeAccount({ path: "D:/data", remote: { host: null, owner: null, name: "mockup-remote" }, commit_name: "hands-sync" });
  assert.equal(local.kind, "local");
  assert.equal(local.initial, "");
  assert.equal(local.name, "mockup-remote");
  assert.equal(describeAccount({ path: "D:/data", remote: null, commit_name: null }).kind, "no-remote");
  assert.equal(describeAccount(null).kind, "none");
  assert.equal(describeAccount(undefined).initial, "");
});

test("深淺色按鈕顯示切換後的模式", () => {
  assert.deepEqual(themeToggleView("dark"), { icon: "sun", label: "淺色", action: "切換成淺色", next: "light" });
  assert.deepEqual(themeToggleView("light"), { icon: "moon", label: "深色", action: "切換成深色", next: "dark" });
});
