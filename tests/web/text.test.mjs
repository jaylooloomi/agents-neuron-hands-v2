import { test } from "node:test";
import assert from "node:assert/strict";
import {
  apiErrorMessage,
  describeAccount,
  describeResult,
  describeSessionStatus,
  describeStorage,
  describeSync,
  describeVia,
  formatBytes,
  formatTime,
  parseRoute,
  sessionHash,
  sessionKey,
  sessionLabel,
  sessionNote,
  sessionPrompt,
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

// ------------------------------------------------------------------ 已沉澱的對話（frontendspec 第 14 節）

test("網址：#sessions 是對話清單，#sessions/<工具>/<ID> 是選了對話，其他是成果", () => {
  assert.deepEqual(parseRoute(""), { mode: "memories", id: "" });
  assert.deepEqual(parseRoute("#"), { mode: "memories", id: "" });
  assert.deepEqual(parseRoute("#M01ABC"), { mode: "memories", id: "M01ABC" });
  assert.deepEqual(parseRoute("#sessions"), { mode: "sessions", session: null });
  assert.deepEqual(parseRoute("#sessions/"), { mode: "sessions", session: null });
  assert.deepEqual(parseRoute("#sessions/claude-code"), { mode: "sessions", session: null });
  assert.deepEqual(parseRoute("#sessions/claude-code/a/b"), { mode: "sessions", session: null });
  assert.deepEqual(parseRoute("#sessions/claude-code/0f3c-77"), {
    mode: "sessions",
    session: { agent_tool: "claude-code", session_id: "0f3c-77" },
  });
  assert.deepEqual(parseRoute("#sessions/claude-code/legacy%20session%2001").session, {
    agent_tool: "claude-code",
    session_id: "legacy session 01",
  });
});

test("網址：壞掉的編碼回到成果、不選任何一筆", () => {
  assert.deepEqual(parseRoute("#sessions/claude-code/%E0%A4%A"), { mode: "memories", id: "" });
  assert.deepEqual(parseRoute("#%E0%A4%A"), { mode: "memories", id: "" });
});

test("對話的網址與 parseRoute 可以互換", () => {
  for (const session of [
    { agent_tool: "claude-code", session_id: "0f3c-77" },
    { agent_tool: "claude-code", session_id: "legacy session 01" },
    { agent_tool: "codex", session_id: "a/b#c?d" },
  ]) {
    assert.deepEqual(parseRoute(sessionHash(session)), { mode: "sessions", session });
  }
  assert.equal(sessionHash(null), "#sessions");
  assert.equal(sessionHash({ agent_tool: "claude-code" }), "#sessions");
  assert.equal(sessionKey({ agent_tool: "claude-code", session_id: "x" }), "claude-code/x");
  assert.equal(sessionKey(null), "");
});

test("對話的標題：沒有標題時用 session ID 的前 8 碼", () => {
  assert.equal(sessionLabel({ title: "  修正登入流程  ", session_id: "0123456789" }), "修正登入流程");
  assert.equal(sessionLabel({ title: null, session_id: "0123456789abcdef" }), "session 01234567");
  assert.equal(sessionLabel({ title: "", session_id: "abc" }), "session abc");
  assert.equal(sessionLabel({}), "（沒有標題）");
});

test("對話的狀態：文字、色調與圖示", () => {
  assert.deepEqual(describeSessionStatus({ status: "new_messages", new_messages: 3 }), {
    key: "new_messages",
    label: "有 3 則新訊息",
    icon: "refresh-cw",
    tone: "warn",
    filled: false,
  });
  assert.deepEqual(describeSessionStatus({ status: "no_new", new_messages: 0 }), {
    key: "no_new",
    label: "沒有新訊息",
    icon: "circle-check",
    tone: "success",
    filled: true,
  });
  assert.equal(describeSessionStatus({ status: "file_missing" }).label, "紀錄檔已不在");
  assert.equal(describeSessionStatus({ status: "file_missing" }).icon, "cloud-off");
  assert.equal(describeSessionStatus({ status: "unknown" }).label, "無法判斷");
  assert.equal(describeSessionStatus({ status: "unknown" }).icon, "circle-question-mark");
  assert.equal(describeSessionStatus({ status: "something-else" }).key, "unknown");
  assert.equal(describeSessionStatus(null).key, "unknown");
  // 缺數字時不顯示「有 undefined 則」
  assert.equal(describeSessionStatus({ status: "new_messages" }).label, "有新訊息");
});

test("沉澱的方式與這次的結果", () => {
  const batch = { via: "batch", job: { id: "J1", title: "昨天的對話" } };
  assert.equal(describeVia(batch), "批次沉澱（昨天的對話）");
  assert.equal(describeVia(batch, { short: true }), "批次沉澱");
  assert.equal(describeVia({ via: "batch", job: null }), "批次沉澱");
  assert.equal(describeVia({ via: "distill" }), "單次沉澱");
  assert.equal(describeVia({ via: "source" }), "依成果來源推定");
  assert.equal(describeResult({ created: 2, updated: 1, skipped: 0, conflicts: null }), "新增 2、更新 1");
  assert.equal(describeResult({ created: 0, updated: 0, skipped: 3, conflicts: 1 }), "新增 0、更新 0、略過 3、未解衝突 1");
  assert.equal(describeResult({ created: null, updated: null, coverage: "全部" }), "");
  assert.equal(describeResult(null), "");
});

test("狀態說明", () => {
  const at = "2026-12-10T01:00:00Z";
  assert.equal(
    sessionNote({ status: "new_messages", new_messages: 2, last_message_at: at }),
    `上次沉澱之後有 2 則新訊息（最後一則在 ${formatTime(at)}）。可以複製下面的 prompt，只沉澱新的部分。`,
  );
  assert.equal(sessionNote({ status: "new_messages" }), "上次沉澱之後有新訊息。可以複製下面的 prompt，只沉澱新的部分。");
  // 依成果來源推定的對話沒有沉澱點：建議整段重新沉澱，不說只沉澱新的部分。
  assert.equal(
    sessionNote({ status: "new_messages", new_messages: 1, via: "source" }),
    "上次沉澱之後有 1 則新訊息。這段對話沒有處理紀錄，不確定上次讀到哪裡；可以複製下面的 prompt 重新沉澱整段對話，已保存的內容會在比對時略過。",
  );
  assert.equal(sessionNote({ status: "no_new", via: "source" }), "上次沉澱之後沒有新訊息，不需要重新沉澱。");
  assert.equal(sessionNote({ status: "no_new" }), "上次沉澱之後沒有新訊息，不需要重新沉澱。");
  assert.match(sessionNote({ status: "file_missing" }), /^找不到這段對話的紀錄檔/);
  assert.equal(sessionNote({ status: "unknown", agent_tool: "codex" }), "不是 Claude Code 的對話，無法判斷有沒有新訊息。");
  assert.match(sessionNote({ status: "unknown", agent_tool: "claude-code" }), /^無法判斷有沒有新訊息/);
});

test("可以複製的 prompt：只在有新訊息時提供", () => {
  const base = { agent_tool: "claude-code", session_id: "0f3c-77", status: "new_messages", new_messages: 2 };
  assert.equal(sessionPrompt({ ...base, title: "修正登入流程" }), "用 hands 批次沉澱這個 session 上次沉澱之後的新內容：0f3c-77（修正登入流程）");
  assert.equal(sessionPrompt({ ...base, title: null }), "用 hands 批次沉澱這個 session 上次沉澱之後的新內容：0f3c-77");
  assert.equal(sessionPrompt({ ...base, via: "batch", title: "修正登入流程" }), "用 hands 批次沉澱這個 session 上次沉澱之後的新內容：0f3c-77（修正登入流程）");
  assert.equal(sessionPrompt({ ...base, via: "source", title: "修正登入流程" }), "用 hands 重新批次沉澱這個 session 的整段對話：0f3c-77（修正登入流程）");
  assert.equal(sessionPrompt({ ...base, via: "source", status: "no_new" }), null);
  assert.equal(sessionPrompt({ ...base, status: "no_new" }), null);
  assert.equal(sessionPrompt({ ...base, status: "file_missing" }), null);
  assert.equal(sessionPrompt(null), null);
});

// ------------------------------------------------------------------ API 的錯誤（0.3.4）

test("API 的錯誤：繁體中文照舊顯示服務的訊息，沒有訊息時才用對應的文字", () => {
  assert.equal(apiErrorMessage({ code: "busy", message: "資料庫忙碌中", status: 503 }), "資料庫忙碌中");
  assert.equal(apiErrorMessage({ status: 404 }), "hands 服務回應錯誤（HTTP 404）。");
  assert.equal(apiErrorMessage({ code: "busy", status: 503 }), "hands 服務忙碌中，請稍後再試。");
  assert.equal(apiErrorMessage(null), "hands 服務沒有在執行：請執行 hands ui，再重新整理這一頁。");
});

// ------------------------------------------------------------------ 其他語言（0.3.4，frontendspec 第 15 節）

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

const AT = "2026-12-10T01:00:00Z";
const SESSION = { agent_tool: "claude-code", session_id: "0f3c-77", status: "new_messages", new_messages: 2, title: "Fix login" };

// 每個文字函式的每種寫法各一個；資料只用英文，才看得出介面有沒有漏翻。
function samples() {
  return {
    syncGithub: describeSync({ enabled: true, state: "synced", remote_host: "github.com", last_push_ok_at: AT }).label,
    syncDetail: describeSync({ enabled: true, state: "pending_push", last_push_ok_at: AT, last_error_code: "offline" }).detail,
    syncPushOff: describeSync({ enabled: true, state: "synced", push_enabled: false }).detail,
    syncFailed: describeSync({ enabled: true, state: "snapshot_failed", last_error_code: "remote_diverged" }).label,
    syncNull: describeSync(null).label,
    storageLabel: describeStorage({ home_bytes: 1024, disk_total_bytes: 4096, disk_free_bytes: 1024 }).label,
    storageDetail: describeStorage({ home_bytes: 1024, disk_total_bytes: 4096, disk_free_bytes: 1024 }).detail,
    themeLight: themeToggleView("dark").label,
    themeAction: themeToggleView("light").action,
    untitled: sessionLabel({}),
    newCount: describeSessionStatus({ status: "new_messages", new_messages: 3 }).label,
    noNew: describeSessionStatus({ status: "no_new" }).label,
    via: describeVia({ via: "batch", job: { title: "weekly" } }),
    viaSource: describeVia({ via: "source" }),
    result: describeResult({ created: 9, updated: 4, skipped: 4, conflicts: 1 }),
    noteBatch: sessionNote({ ...SESSION, last_message_at: AT }),
    noteSome: sessionNote({ status: "new_messages" }),
    noteSource: sessionNote({ ...SESSION, via: "source" }),
    noteNoNew: sessionNote({ status: "no_new" }),
    noteMissing: sessionNote({ status: "file_missing" }),
    noteOther: sessionNote({ status: "unknown", agent_tool: "codex" }),
    noteUnknown: sessionNote({ status: "unknown", agent_tool: "claude-code" }),
    promptBatch: sessionPrompt(SESSION),
    promptSource: sessionPrompt({ ...SESSION, via: "source" }),
    errorBusy: apiErrorMessage({ code: "busy", message: "資料庫忙碌中", status: 503 }),
    errorUnknown: apiErrorMessage({ code: "weird", message: "怪怪的", status: 500 }),
    errorHttp: apiErrorMessage({ status: 404 }),
    errorOffline: apiErrorMessage(null),
  };
}

const HAN_OR_KANA = /[\u3040-\u30ff\u3400-\u9fff]/;
const FULLWIDTH = /[\u3000-\u303f\uff00-\uffef]/;
const HANGUL = /[\uac00-\ud7af]/;

test("英文：文字函式的結果", () => {
  withLanguage("en", () => {
    const text = samples();
    assert.equal(text.syncGithub, "GitHub · Synced");
    assert.equal(text.syncDetail, `Last push: ${formatTime(AT)}; Reason: Offline`);
    assert.equal(text.syncPushOff, "Push is off: changes are only committed to the local data project");
    assert.equal(text.storageLabel, "1.0 KB · 1.0 KB free");
    assert.equal(text.storageDetail, "hands working directory: 1.0 KB (excluding the runtime); disk: 1.0 KB free, 75% used");
    assert.equal(text.newCount, "3 new messages");
    assert.equal(describeSessionStatus({ status: "new_messages", new_messages: 1 }).label, "1 new message");
    assert.equal(text.via, "Batch distill (weekly)");
    assert.equal(text.result, "9 added, 4 updated, 4 skipped, 1 unresolved conflict");
    assert.equal(
      text.noteBatch,
      `There are 2 new messages since the last distill (latest at ${formatTime(AT)}). Copy the prompt below to distill only the new part.`,
    );
    assert.equal(sessionNote({ status: "new_messages", new_messages: 1 }), "There is 1 new message since the last distill. Copy the prompt below to distill only the new part.");
    assert.equal(text.promptBatch, "Use hands-batch-distill to distill what is new in this session since the last distill: 0f3c-77 (Fix login)");
    assert.equal(text.promptSource, "Use hands-batch-distill to distill this entire session again: 0f3c-77 (Fix login)");
    assert.equal(sessionPrompt({ ...SESSION, title: "" }), "Use hands-batch-distill to distill what is new in this session since the last distill: 0f3c-77");
    assert.equal(text.errorBusy, "The hands service is busy. Try again in a moment.");
    assert.equal(text.errorUnknown, "The hands service returned an error (weird, HTTP 500).");
    assert.equal(text.errorHttp, "The hands service returned an error (HTTP 404).");
    for (const [name, value] of Object.entries(text)) {
      assert.doesNotMatch(value, HAN_OR_KANA, name);
      assert.doesNotMatch(value, FULLWIDTH, name);
    }
  });
});

test("日文與韓文：文字函式的結果都換成這個語言", () => {
  const chinese = samples();
  for (const lang of ["ja", "ko"]) {
    withLanguage(lang, () => {
      for (const [name, value] of Object.entries(samples())) {
        assert.notEqual(value, chinese[name], `${lang} ${name} 沒有翻譯`);
        if (lang === "ko") {
          assert.doesNotMatch(value, HAN_OR_KANA, `${lang} ${name}`);
          assert.doesNotMatch(value, FULLWIDTH, `${lang} ${name}`);
        } else {
          assert.doesNotMatch(value, HANGUL, `${lang} ${name}`);
        }
      }
    });
  }
  withLanguage("ja", () => assert.equal(describeResult({ created: 9, updated: 4, skipped: 4, conflicts: 1 }), "新規 9、更新 4、スキップ 4、未解決の衝突 1"));
  withLanguage("ko", () => assert.equal(describeSessionStatus({ status: "new_messages", new_messages: 3 }).label, "새 메시지 3개"));
});
