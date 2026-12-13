// 介面語言（0.3.4，E65）：一般 script，放在 <head> 的樣式表之前，在畫面畫出來之前決定語言。
// 這不是 ES 模組；其他模組透過 window.handsLang 讀寫（i18n.js、panels.js）。
//
// 選擇記在這個瀏覽器的 localStorage（hands.lang）：zh-Hant、en、ja、ko。沒有值（或值不認得）時跟隨瀏覽器：
// 依序看 navigator.languages，zh 開頭的都用繁體中文，en、ja、ko 用對應的語言，都對不上時用英文。
// 切換語言時重新載入頁面（switchTo，由 panels.js 的選單呼叫），所以一頁之內語言不變；其他分頁要等下次載入才換。
// localStorage 不能用時（瀏覽器封鎖網站資料、空間滿了），選擇改放在網址的 ?lang=，重新載入後照樣是新的語言。
// 網址的 ?lang= 比 localStorage 優先；記得住時切換會拿掉它（PR #19 的自動審查）。
//
// 頁面的原文是繁體中文。其他語言要等 main.js 換好文字，這段期間 <html> 有 data-i18n-pending，
// 樣式表把頁面藏起來，免得先閃一下中文；腳本失敗時 2 秒後照樣顯示。
(() => {
  const KEY = "hands.lang";
  const PARAM = "lang";
  const SUPPORTED = ["zh-Hant", "en", "ja", "ko"];
  const PRIMARY = { zh: "zh-Hant", en: "en", ja: "ja", ko: "ko" };
  const REVEAL_AFTER = 2000;
  const root = document.documentElement;
  const normalize = (value) => (SUPPORTED.includes(value) ? value : null);

  const fromBrowser = () => {
    const list = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language];
    for (const tag of list) {
      const code = PRIMARY[String(tag || "").toLowerCase().split("-")[0]];
      if (code) return code;
    }
    return "en";
  };

  const fromUrl = () => {
    try {
      return new URLSearchParams(window.location.search).get(PARAM);
    } catch (error) {
      return null;
    }
  };

  let saved = null;
  try {
    saved = window.localStorage.getItem(KEY);
  } catch (error) {
    saved = null;
  }
  let choice = normalize(fromUrl()) || normalize(saved);

  const resolved = () => choice || fromBrowser();

  root.lang = resolved();
  if (resolved() !== "zh-Hant") {
    root.setAttribute("data-i18n-pending", "");
    window.setTimeout(() => root.removeAttribute("data-i18n-pending"), REVEAL_AFTER);
  }

  // 換成 next；記住了回傳 true。不能寫 localStorage 時這一頁照樣切換，回傳 false。
  const set = (next) => {
    const code = normalize(next);
    if (!code) return false;
    choice = code;
    root.lang = code;
    try {
      window.localStorage.setItem(KEY, code);
      return true;
    } catch (error) {
      return false;
    }
  };

  // 換語言並重新載入這一頁（網址的 # 不變，選取還在）。記不住時把語言放在網址的 ?lang=，記得住時拿掉。
  const switchTo = (next) => {
    const code = normalize(next);
    if (!code) return;
    const url = new URL(window.location.href);
    if (set(code)) url.searchParams.delete(PARAM);
    else url.searchParams.set(PARAM, code);
    if (url.href !== window.location.href) window.history.replaceState(window.history.state, "", url.href);
    window.location.reload();
  };

  window.handsLang = {
    supported: SUPPORTED.slice(),
    choice: () => choice,
    resolved,
    set,
    switchTo,
  };
})();
