// 側欄寬度（0.3.4，frontendspec 15.5）：一般 script，放在 <head> 的樣式表之前，在畫面畫出來之前套用記住的寬度，
// 三欄不會先用預設寬度畫一次再跳開。這不是 ES 模組；sidebar.js 透過 window.handsLayout 讀寫（拖拉、按兩下、鍵盤），
// 每次套用後在 document 送出 hands:layout 事件。
//
// 寬度記在這個瀏覽器的 localStorage（hands.sidebar），範圍 248–400px：最窄就是預設寬度，再窄繁體中文的
// 「已沉澱的對話」與左下角的按鈕就放不下。預設寬度不記。只用在寬版的三欄：
// 設定 app.css 的 --sidebar-w。用的是 CSSOM，CSP 擋的是 style 屬性，不擋 CSSOM。其他分頁改了寬度時，這一頁也跟著變。
(() => {
  const KEY = "hands.sidebar";
  const MIN = 248;
  const MAX = 400;
  const INITIAL = 248;
  const clamp = (value) => Math.min(MAX, Math.max(MIN, Math.round(value)));
  const parse = (value) => {
    if (value === null || value === undefined || String(value).trim() === "") return INITIAL;
    const number = Number(value);
    return Number.isFinite(number) ? clamp(number) : INITIAL;
  };

  let saved = null;
  try {
    saved = window.localStorage.getItem(KEY);
  } catch (error) {
    saved = null;
  }
  let width = parse(saved);

  const apply = () => {
    document.documentElement.style.setProperty("--sidebar-w", `${width}px`);
    document.dispatchEvent(new CustomEvent("hands:layout", { detail: { width } }));
  };

  const remember = () => {
    try {
      if (width === INITIAL) window.localStorage.removeItem(KEY);
      else window.localStorage.setItem(KEY, String(width));
    } catch (error) {
      // 不能寫 localStorage（例如瀏覽器關閉了網站資料）：這一頁照樣調整，只是不會記住。
    }
  };

  window.handsLayout = {
    min: MIN,
    max: MAX,
    initial: INITIAL,
    width: () => width,
    // 拖拉途中用 save: false，放開時才記住。不是數字時不變。
    set(next, { save = true } = {}) {
      const number = Number(next);
      if (next !== null && next !== "" && Number.isFinite(number)) width = clamp(number);
      apply();
      if (save) remember();
      return width;
    },
    reset() {
      width = INITIAL;
      apply();
      remember();
      return width;
    },
  };

  window.addEventListener("storage", (event) => {
    if (event.key !== KEY && event.key !== null) return;
    width = parse(event.key === null ? null : event.newValue);
    apply();
  });
  apply();
})();
