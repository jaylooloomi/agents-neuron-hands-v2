// 介面語言（0.3.4，E65）：t(key, params) 找目前語言的文字，applyStatic() 換掉頁面上寫死的文字。
// 語言由 lang.js（<head> 裡的一般 script）決定，放在 window.handsLang；切換時重新載入頁面，所以一頁之內語言不變。
// 沒有 window.handsLang 時（例如 Node 測試）用繁體中文。純函式，只有 applyStatic 碰 DOM。
import { MESSAGES } from "./messages.js";

export const LANGUAGES = ["zh-Hant", "en", "ja", "ko"];
const BASE = "zh-Hant";

export function language() {
  const lang = globalThis.handsLang;
  const code = lang && typeof lang.resolved === "function" ? lang.resolved() : BASE;
  return LANGUAGES.includes(code) ? code : BASE;
}

const rules = new Map();

function pluralForm(lang, count) {
  if (!rules.has(lang)) rules.set(lang, new Intl.PluralRules(lang));
  return rules.get(lang).select(count);
}

// 找不到這個語言時退回繁體中文；再找不到時回傳鍵名，畫面上看得出漏了哪一個。
// 文字是 { one, other } 時依 params.count 選；{name} 換成 params.name，沒給的參數照原樣留著。
export function t(key, params = {}) {
  const entry = MESSAGES[key];
  if (!entry) return key;
  const lang = language();
  let text = entry[lang] ?? entry[BASE];
  if (text && typeof text === "object") text = text[pluralForm(lang, Number(params.count))] ?? text.other;
  if (typeof text !== "string") return key;
  return text.replace(/\{(\w+)\}/g, (match, name) => (Object.hasOwn(params, name) ? String(params[name]) : match));
}

export function hasText(key) {
  return Object.hasOwn(MESSAGES, key);
}

// 繁體中文的原文：內建領域用它判斷名稱有沒有被使用者改過（labels.js 的 domainLabel）。
export function baseText(key) {
  const entry = MESSAGES[key];
  return entry && typeof entry[BASE] === "string" ? entry[BASE] : "";
}

// 頁面上寫死的文字：data-i18n 換掉元素的文字；data-i18n-attr 換掉屬性，寫成「屬性:鍵」，多個以空白分隔。
export function applyStatic(root) {
  for (const node of root.querySelectorAll("[data-i18n]")) node.textContent = t(node.dataset.i18n);
  for (const node of root.querySelectorAll("[data-i18n-attr]")) {
    for (const pair of node.dataset.i18nAttr.trim().split(/\s+/)) {
      const at = pair.indexOf(":");
      if (at > 0) node.setAttribute(pair.slice(0, at), t(pair.slice(at + 1)));
    }
  }
}
