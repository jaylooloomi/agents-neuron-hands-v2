import { test } from "node:test";
import assert from "node:assert/strict";
import { languageLabel, normalizeLanguage, tokenize } from "../../src/hands/web/js/highlight.js";

const join = (tokens) => tokens.map((token) => token.text).join("");
const pick = (tokens, type) => tokens.filter((token) => token.type === type).map((token) => token.text);

test("語言名稱與標籤", () => {
  assert.equal(normalizeLanguage("sh"), "bash");
  assert.equal(normalizeLanguage("Shell"), "bash");
  assert.equal(normalizeLanguage("ps1"), "powershell");
  assert.equal(normalizeLanguage("py"), "python");
  assert.equal(normalizeLanguage("SQL"), "sql");
  assert.equal(normalizeLanguage("text"), "");
  assert.equal(normalizeLanguage(""), "");
  assert.equal(normalizeLanguage(undefined), "");
  assert.equal(normalizeLanguage("rust"), "rust");
  assert.equal(languageLabel("bash"), "Bash");
  assert.equal(languageLabel("pwsh"), "PowerShell");
  assert.equal(languageLabel("python"), "Python");
  assert.equal(languageLabel("sql"), "SQL");
  assert.equal(languageLabel("json"), "JSON");
  assert.equal(languageLabel("text"), "");
  assert.equal(languageLabel(""), "");
  assert.equal(languageLabel("Rust"), "Rust");
});

test("切出來的片段接起來與原文相同", () => {
  const samples = [
    ["-- 範例\nCREATE TABLE t AS\nSELECT * FROM users WHERE name = 'a''b';", "sql"],
    ['echo "$HOME" $PATH # 註解\nfor f in *.txt; do cat "$f"; done', "bash"],
    ["def f(x):\n    return \"a\" # c\n'''多行\n字串'''", "python"],
    ["$env:Path = 'x' # c\nForeach ($i in 1..3) { Write-Output $i }", "powershell"],
    ['{"a": 1, "b": [true, null, -2.5e3]}', "json"],
    ["未結束的字串 \"abc\nx = 'y", "python"],
    ["emoji 😀 與中文", "bash"],
    ["fn main() {}", "rust"],
  ];
  for (const [code, lang] of samples) assert.equal(join(tokenize(code, lang)), code);
  assert.deepEqual(tokenize("", "sql"), []);
});

test("SQL：註解、關鍵字、字串、數字", () => {
  const tokens = tokenize("-- 範例\nCREATE TABLE t AS\nSELECT * FROM users WHERE name = 'a' LIMIT 10;", "sql");
  assert.deepEqual(pick(tokens, "comment"), ["-- 範例"]);
  assert.deepEqual(pick(tokens, "keyword"), ["CREATE", "TABLE", "AS", "SELECT", "FROM", "WHERE", "LIMIT"]);
  assert.deepEqual(pick(tokens, "string"), ["'a'"]);
  assert.deepEqual(pick(tokens, "number"), ["10"]);
});

test("bash：變數、字串、註解；# 在字中間不是註解；關鍵字不比對字的中間", () => {
  const tokens = tokenize('echo "$HOME" $PATH a#b # 註解', "bash");
  assert.deepEqual(pick(tokens, "variable"), ["$PATH"]);
  assert.deepEqual(pick(tokens, "string"), ['"$HOME"']);
  assert.deepEqual(pick(tokens, "comment"), ["# 註解"]);
  assert.deepEqual(pick(tokenize("redo done1 done", "bash"), "keyword"), ["done"]);
});

test("Python 與 PowerShell 的關鍵字與變數", () => {
  assert.deepEqual(pick(tokenize("def f(x):\n    return x", "python"), "keyword"), ["def", "return"]);
  assert.deepEqual(pick(tokenize('x = f"{y}" + r\'z\'', "python"), "string"), ['f"{y}"', "r'z'"]);
  const ps = tokenize("Foreach ($i in $list) { $env:Path }", "powershell");
  assert.deepEqual(pick(ps, "keyword"), ["Foreach", "in"]);
  assert.deepEqual(pick(ps, "variable"), ["$i", "$list", "$env:Path"]);
});

test("JSON：字串、數字與常數", () => {
  const tokens = tokenize('{"a": -2.5e3, "b": true}', "json");
  assert.deepEqual(pick(tokens, "string"), ['"a"', '"b"']);
  assert.deepEqual(pick(tokens, "number"), ["-2.5e3"]);
  assert.deepEqual(pick(tokens, "keyword"), ["true"]);
});

test("不支援的語言只有一個純文字片段", () => {
  assert.deepEqual(tokenize("fn main() {}", "rust"), [{ type: "plain", text: "fn main() {}" }]);
  assert.deepEqual(tokenize("a b", ""), [{ type: "plain", text: "a b" }]);
});
