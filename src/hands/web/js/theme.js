// 深淺色（frontendspec 13.3）：一般 script，放在 <head> 的樣式表之前，在畫面畫出來之前套用，不會先閃一下另一種顏色。
// 這不是 ES 模組；其他模組透過 window.handsTheme 讀寫（panels.js），每次套用後在 document 送出 hands:theme 事件。
//
// 選擇記在這個瀏覽器的 localStorage（hands.theme）：light、dark；沒有值就是跟隨系統，系統切換時跟著變。
// 其他分頁改了選擇時，這一頁也跟著變。localStorage 不能用時，選擇只在這一頁有效。
(() => {
  const KEY = "hands.theme";
  const CHOICES = ["system", "light", "dark"];
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  const normalize = (value) => (value === "light" || value === "dark" ? value : "system");

  let saved = null;
  try {
    saved = window.localStorage.getItem(KEY);
  } catch (error) {
    saved = null;
  }
  let choice = normalize(saved);

  const resolved = () => (choice === "system" ? (media.matches ? "dark" : "light") : choice);

  const apply = () => {
    document.documentElement.dataset.theme = resolved();
    document.dispatchEvent(new CustomEvent("hands:theme", { detail: { choice, theme: resolved() } }));
  };

  window.handsTheme = {
    choices: CHOICES.slice(),
    choice: () => choice,
    resolved,
    set(next) {
      choice = normalize(next);
      try {
        if (choice === "system") window.localStorage.removeItem(KEY);
        else window.localStorage.setItem(KEY, choice);
      } catch (error) {
        // 不能寫 localStorage（例如瀏覽器關閉了網站資料）：這一頁照樣切換，只是不會記住。
      }
      apply();
    },
  };

  media.addEventListener("change", () => {
    if (choice === "system") apply();
  });
  window.addEventListener("storage", (event) => {
    if (event.key !== KEY && event.key !== null) return;
    choice = normalize(event.key === null ? null : event.newValue);
    apply();
  });
  apply();
})();
