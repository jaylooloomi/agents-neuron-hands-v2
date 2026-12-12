// 程式碼標亮：把程式碼切成 { type, text } 片段，type 是 comment、keyword、string、number、variable 或 plain。
// 純函式，不碰 DOM；畫面用 textContent 放進 span（frontendspec 5.6）。Node 測試：tests/web/highlight.test.mjs。

const ALIASES = {
  bash: "bash",
  sh: "bash",
  shell: "bash",
  zsh: "bash",
  console: "bash",
  powershell: "powershell",
  ps1: "powershell",
  pwsh: "powershell",
  python: "python",
  py: "python",
  python3: "python",
  sql: "sql",
  json: "json",
};
const PLAIN = new Set(["", "text", "txt", "plain", "plaintext"]);
const LABELS = { bash: "Bash", powershell: "PowerShell", python: "Python", sql: "SQL", json: "JSON" };

const firstWord = (info) => String(info ?? "").trim().split(/\s+/)[0];

export function normalizeLanguage(info) {
  const word = firstWord(info).toLowerCase();
  if (PLAIN.has(word)) return "";
  return ALIASES[word] || word;
}

// 程式碼卡左上角的語言標籤；text 或沒寫語言時不顯示。
export function languageLabel(info) {
  const lang = normalizeLanguage(info);
  if (!lang) return "";
  return LABELS[lang] || firstWord(info);
}

const words = (list, flags = "") => new RegExp(`\\b(?:${list.trim().split(/\s+/).join("|")})\\b`, `y${flags}`);
const NUMBER = /\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b/y;

// 每種語言一組規則，依序在目前位置比對（sticky），先比中的勝出。
const RULES = {
  bash: [
    ["comment", /(?<=^|\s)#[^\n]*/y],
    ["string", /"(?:\\[\s\S]|[^"\\])*"|'[^']*'/y],
    ["variable", /\$\{[^}\n]*\}|\$[A-Za-z_]\w*|\$[0-9@#?$!*-]/y],
    [
      "keyword",
      words("if then else elif fi for in do done while until case esac function return export local set unset echo cd exit source"),
    ],
    ["number", NUMBER],
  ],
  powershell: [
    ["comment", /<#[\s\S]*?#>|#[^\n]*/y],
    ["string", /"(?:`[\s\S]|""|[^"`])*"|'(?:''|[^'])*'/y],
    ["variable", /\$(?:\{[^}\n]*\}|(?:[A-Za-z_]\w*:)?[A-Za-z_]\w*|[?^$])/y],
    [
      "keyword",
      words(
        "if else elseif foreach for while do switch function param return try catch finally throw in begin process end break continue",
        "i",
      ),
    ],
    ["number", NUMBER],
  ],
  python: [
    ["comment", /#[^\n]*/y],
    [
      "string",
      /(?:\b[rRbBuUfF]{1,2})?(?:"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\[\s\S]|[^"\\\n])*"|'(?:\\[\s\S]|[^'\\\n])*')/y,
    ],
    [
      "keyword",
      words(
        "False None True and as assert async await break case class continue def del elif else except finally for from global if import in is lambda match nonlocal not or pass raise return try while with yield",
      ),
    ],
    ["number", NUMBER],
  ],
  sql: [
    ["comment", /--[^\n]*|\/\*[\s\S]*?\*\//y],
    ["string", /'(?:''|[^'])*'/y],
    [
      "keyword",
      words(
        "select from where and or not insert into values update set delete create table view index as on join left right inner outer group by order having limit offset union all distinct drop alter add column primary key foreign references null is in exists case when then else end begin commit rollback transaction with default unique check if",
        "i",
      ),
    ],
    ["number", NUMBER],
  ],
  json: [
    ["string", /"(?:\\[\s\S]|[^"\\])*"/y],
    ["keyword", words("true false null")],
    ["number", /-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b/y],
  ],
};

// 沒有規則比中時，一次吃掉一整個識別字或一個字，避免關鍵字比對到字的中間。
const FALLBACK = /[A-Za-z_]\w*|[\s\S]/y;

export function tokenize(code, info) {
  const text = String(code ?? "");
  if (!text) return [];
  const rules = RULES[normalizeLanguage(info)];
  if (!rules) return [{ type: "plain", text }];
  const tokens = [];
  const push = (type, value) => {
    const last = tokens[tokens.length - 1];
    if (type === "plain" && last && last.type === "plain") last.text += value;
    else tokens.push({ type, text: value });
  };
  let index = 0;
  while (index < text.length) {
    let matched = null;
    for (const [type, pattern] of rules) {
      pattern.lastIndex = index;
      const match = pattern.exec(text);
      if (match && match[0].length > 0) {
        matched = [type, match[0]];
        break;
      }
    }
    if (!matched) {
      FALLBACK.lastIndex = index;
      matched = ["plain", FALLBACK.exec(text)[0]];
    }
    push(matched[0], matched[1]);
    index += matched[1].length;
  }
  return tokens;
}
