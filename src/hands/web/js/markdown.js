// 全文排版：parse() 把 Markdown 轉成節點樹（純函式，Node 測試：tests/web/markdown.test.mjs）。
// 只支援實際資料用到的語法（frontendspec 5.6）；HTML 與其他語法照原文顯示，不解析成元素。

const FENCE = /^(\s*)(`{3,}|~{3,})(.*)$/;
const HEADING = /^\s{0,3}(#{1,6})\s+(.+?)\s*$/;
const HR = /^\s{0,3}(?:(?:-\s*){3,}|(?:\*\s*){3,}|(?:_\s*){3,})$/;
const TABLE_LINE = /^\s*\|/;
const QUOTE_LINE = /^\s*>/;
const LIST_LINE = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
const TASK = /^\[([ xX])\]\s+/;
const MAX_DEPTH = 12;

const isBlank = (line) => !line.trim();
const indentOf = (line) => line.match(/^\s*/)[0].replace(/\t/g, "    ").length;
// 反引號圍欄的說明文字不能再有反引號，否則是行內程式碼（同 CommonMark）。
const fenceOf = (line) => {
  const match = line.match(FENCE);
  return match && !(match[2][0] === "`" && match[3].includes("`")) ? match : null;
};
const isBlockStart = (line) =>
  Boolean(fenceOf(line)) || HEADING.test(line) || HR.test(line) || TABLE_LINE.test(line) || QUOTE_LINE.test(line) || LIST_LINE.test(line);

const LINK = /\[([^\]\n]+)\]\(([^)\s]+)\)/y;

// 行內程式碼的結尾：同一行裡、長度相同的反引號串；找不到時回 -1。
function closingRun(source, from, length) {
  let index = from;
  while (index < source.length && source[index] !== "\n") {
    if (source[index] !== "`") {
      index += 1;
      continue;
    }
    let run = 1;
    while (source[index + run] === "`") run += 1;
    if (run === length) return index;
    index += run;
  }
  return -1;
}

// 行內語法：`程式碼`（可用多個反引號包住含反引號的程式碼）、**粗體**、[文字](網址)；其他都是文字。
export function parseInline(text) {
  const source = String(text ?? "");
  const out = [];
  let buffer = "";
  const pushText = () => {
    if (buffer) out.push({ type: "text", text: buffer });
    buffer = "";
  };
  let index = 0;
  while (index < source.length) {
    const ch = source[index];
    if (ch === "`") {
      let run = 1;
      while (source[index + run] === "`") run += 1;
      const end = closingRun(source, index + run, run);
      if (end === -1) {
        buffer += source.slice(index, index + run);
        index += run;
        continue;
      }
      let code = source.slice(index + run, end);
      if (code.length > 2 && code.startsWith(" ") && code.endsWith(" ") && code.trim()) code = code.slice(1, -1);
      pushText();
      out.push({ type: "code", text: code });
      index = end + run;
      continue;
    }
    if (ch === "*" && source[index + 1] === "*") {
      const end = source.indexOf("**", index + 2);
      const inner = end === -1 ? "" : source.slice(index + 2, end);
      // 粗體內容不能是空的、不能跨行，開頭不能是空白或星號，結尾不能是空白（近似 CommonMark 的規則）。
      if (inner && !inner.includes("\n") && !/^[\s*]/.test(inner) && !/\s$/.test(inner)) {
        pushText();
        out.push({ type: "strong", text: inner });
        index = end + 2;
        continue;
      }
    }
    if (ch === "[") {
      LINK.lastIndex = index;
      const link = LINK.exec(source);
      if (link) {
        pushText();
        out.push({ type: "link", text: link[1], url: link[2] });
        index += link[0].length;
        continue;
      }
    }
    buffer += ch;
    index += 1;
  }
  pushText();
  return out;
}

function dedent(lines) {
  const cut = lines.filter((line) => !isBlank(line)).reduce((least, line) => Math.min(least, indentOf(line)), Infinity);
  return lines.map((line) => {
    const expanded = line.replace(/^\s*/, (lead) => lead.replace(/\t/g, "    "));
    return expanded.slice(Math.min(cut === Infinity ? 0 : cut, indentOf(expanded)));
  });
}

function tableCells(line) {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

// 清單：縮排比項目符號深的行都屬於那一項（子清單、程式碼、段落）；換成另一種符號（編號／圓點）時另起一份清單。
function parseList(lines, start, depth) {
  const first = lines[start].match(LIST_LINE);
  const base = indentOf(first[1]);
  const ordered = /\d/.test(first[2]);
  const items = [];
  let i = start;
  while (i < lines.length) {
    const match = lines[i].match(LIST_LINE);
    if (!match || indentOf(match[1]) !== base || /\d/.test(match[2]) !== ordered) break;
    let content = match[3];
    let task = null;
    const box = content.match(TASK);
    if (box) {
      task = box[1] !== " ";
      content = content.slice(box[0].length);
    }
    const textLines = [content.trim()];
    const body = [];
    let inFirstParagraph = true;
    i += 1;
    while (i < lines.length) {
      const line = lines[i];
      if (isBlank(line)) {
        let next = i + 1;
        while (next < lines.length && isBlank(lines[next])) next += 1;
        if (next < lines.length && indentOf(lines[next]) > base) {
          inFirstParagraph = false;
          body.push(...lines.slice(i, next));
          i = next;
          continue;
        }
        break;
      }
      const deeper = indentOf(line) > base;
      if (inFirstParagraph && !isBlockStart(line)) {
        textLines.push(line.trim());
        i += 1;
        continue;
      }
      if (!deeper) break;
      inFirstParagraph = false;
      body.push(line);
      i += 1;
    }
    items.push({
      marker: match[2],
      ordered,
      task,
      inline: parseInline(textLines.join("\n")),
      children: body.length ? parseBlocks(dedent(body), depth + 1) : [],
    });
    let next = i;
    while (next < lines.length && isBlank(lines[next])) next += 1;
    const sibling = next < lines.length && lines[next].match(LIST_LINE);
    if (!sibling || indentOf(sibling[1]) !== base || /\d/.test(sibling[2]) !== ordered) break;
    i = next;
  }
  return [{ type: "list", items }, i];
}

function parseBlocks(lines, depth) {
  if (depth > MAX_DEPTH) {
    const text = lines.map((line) => line.trim()).filter(Boolean).join("\n");
    return text ? [{ type: "paragraph", inline: parseInline(text) }] : [];
  }
  const blocks = [];
  let paragraph = [];
  const flush = () => {
    if (paragraph.length) blocks.push({ type: "paragraph", inline: parseInline(paragraph.join("\n")) });
    paragraph = [];
  };
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (isBlank(line)) {
      flush();
      i += 1;
      continue;
    }
    const fence = fenceOf(line);
    if (fence) {
      flush();
      const indent = fence[1].length;
      const close = new RegExp(`^\\s*${fence[2][0]}{${fence[2].length},}\\s*$`);
      const code = [];
      i += 1;
      while (i < lines.length && !close.test(lines[i])) {
        code.push(lines[i].replace(new RegExp(`^ {0,${indent}}`), ""));
        i += 1;
      }
      i += 1;
      blocks.push({ type: "code", lang: fence[3].trim().split(/\s+/)[0] || "", text: code.join("\n") });
      continue;
    }
    const heading = line.match(HEADING);
    if (heading) {
      flush();
      blocks.push({ type: "heading", level: heading[1].length, inline: parseInline(heading[2]) });
      i += 1;
      continue;
    }
    if (HR.test(line)) {
      flush();
      blocks.push({ type: "hr" });
      i += 1;
      continue;
    }
    if (TABLE_LINE.test(line)) {
      flush();
      const rows = [];
      while (i < lines.length && TABLE_LINE.test(lines[i])) {
        const cells = tableCells(lines[i]);
        if (!cells.every((cell) => /^:?-+:?$/.test(cell))) rows.push(cells.map(parseInline));
        i += 1;
      }
      blocks.push({ type: "table", rows });
      continue;
    }
    if (QUOTE_LINE.test(line)) {
      flush();
      const quote = [];
      while (i < lines.length && QUOTE_LINE.test(lines[i])) {
        quote.push(lines[i].replace(/^\s*>\s?/, ""));
        i += 1;
      }
      blocks.push({ type: "quote", inline: parseInline(quote.join("\n")) });
      continue;
    }
    if (LIST_LINE.test(line)) {
      flush();
      const [list, next] = parseList(lines, i, depth);
      blocks.push(list);
      i = next;
      continue;
    }
    paragraph.push(line.trim());
    i += 1;
  }
  flush();
  return blocks;
}

export function parse(source) {
  const text = String(source ?? "").replace(/\r\n?/g, "\n");
  if (!text.trim()) return [];
  return parseBlocks(text.split("\n"), 0);
}
