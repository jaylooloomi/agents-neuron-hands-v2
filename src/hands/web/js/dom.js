// 建立元素的小工具。資料一律用 textContent 或文字節點顯示，不把資料當 HTML 解析；
// 不接受 style 屬性（CSP 是 style-src 'self'，動態樣式只用 class）。
import { t } from "./i18n.js";
import { icon } from "./icons.js";

// 子節點裡的 null、undefined、false 是「這裡不放東西」，一律略過。
const present = (child) => child !== undefined && child !== null && child !== false;

// el("a", { className, text, dataset, onClick, 其他屬性 }, ...子節點)；子節點可以是元素、字串或陣列。
export function el(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "style") throw new Error("不能用 style 屬性，請改用 class");
    if (key === "text") node.textContent = String(value);
    else if (key === "className") node.className = value;
    else if (key === "dataset") Object.assign(node.dataset, value);
    else if (key.startsWith("on") && typeof value === "function") node.addEventListener(key.slice(2).toLowerCase(), value);
    else node.setAttribute(key, value === true ? "" : String(value));
  }
  for (const child of children.flat(Infinity)) {
    if (present(child)) node.append(child);
  }
  return node;
}

// 換掉 node 的子節點，規則和 el() 一樣；原生的 replaceChildren 會把 null 變成文字「null」。
export function fill(node, ...children) {
  node.replaceChildren(...children.flat(Infinity).filter(present));
  return node;
}

// 複製圖示按鈕：平常是 copy 圖示，複製成功的 2 秒內是 check 圖示（CSS 依 data-copied 切換）。
export function copyButton(label, { size = 16, className = "" } = {}) {
  return el(
    "button",
    { type: "button", className: ["copy-button", className].filter(Boolean).join(" "), "aria-label": label, title: label, dataset: { label } },
    icon("copy", { size, className: "copy-idle" }),
    icon("check", { size, className: "copy-done" }),
  );
}

const resetTimers = new WeakMap();

// 複製文字到剪貼簿；不能用剪貼簿時（例如不是安全環境）改成選取文字，請使用者自己按 Ctrl+C。
export async function copyText(text, { button = null, selectNode = null, hint = null } = {}) {
  try {
    if (!navigator.clipboard || !window.isSecureContext) throw new Error("clipboard unavailable");
    await navigator.clipboard.writeText(text);
  } catch (error) {
    if (selectNode) {
      const range = document.createRange();
      range.selectNodeContents(selectNode);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    }
    if (hint) hint.textContent = t("copy.manual");
    return false;
  }
  const done = t("copy.done");
  if (hint) hint.textContent = done;
  if (button) {
    button.dataset.copied = "true";
    button.setAttribute("aria-label", done);
    button.title = done;
  }
  window.clearTimeout(resetTimers.get(button || hint));
  resetTimers.set(
    button || hint,
    window.setTimeout(() => {
      if (button) {
        delete button.dataset.copied;
        button.setAttribute("aria-label", button.dataset.label || t("copy.copy"));
        button.title = button.dataset.label || t("copy.copy");
      }
      if (hint && hint.textContent === done) hint.textContent = "";
    }, 2000),
  );
  return true;
}
