import { test } from "node:test";
import assert from "node:assert/strict";
import { parse, parseInline } from "../../src/hands/web/js/markdown.js";

const text = (value) => ({ type: "text", text: value });

test("標題與段落", () => {
  assert.deepEqual(parse("## 目標\n內容第一行\n內容第二行\n\n### 小節\n#### 更小\n#沒有空白"), [
    { type: "heading", level: 2, inline: [text("目標")] },
    { type: "paragraph", inline: [text("內容第一行\n內容第二行")] },
    { type: "heading", level: 3, inline: [text("小節")] },
    { type: "heading", level: 4, inline: [text("更小")] },
    { type: "paragraph", inline: [text("#沒有空白")] },
  ]);
  assert.deepEqual(parse(""), []);
  assert.deepEqual(parse(null), []);
});

test("編號清單與巢狀項目、續行與空行", () => {
  const [list, ...rest] = parse("1. **確認範圍**：說明\n   補充一句\n   - 理由：x\n\n2. 第二步");
  assert.equal(rest.length, 0);
  assert.equal(list.type, "list");
  assert.equal(list.items.length, 2);
  const [first, second] = list.items;
  assert.equal(first.marker, "1.");
  assert.equal(first.ordered, true);
  assert.equal(first.task, null);
  assert.deepEqual(first.inline, [{ type: "strong", text: "確認範圍" }, text("：說明\n補充一句")]);
  assert.equal(first.children.length, 1);
  assert.equal(first.children[0].type, "list");
  assert.equal(first.children[0].items[0].ordered, false);
  assert.deepEqual(first.children[0].items[0].inline, [text("理由：x")]);
  assert.deepEqual(second.inline, [text("第二步")]);
  assert.deepEqual(second.children, []);
});

test("清單項目裡的程式碼區塊與段落", () => {
  const [list] = parse("1. 執行：\n   ```bash\n   uv venv\n   ```\n\n   完成後再檢查。\n2. 下一步");
  const [first, second] = list.items;
  assert.deepEqual(first.inline, [text("執行：")]);
  assert.deepEqual(first.children, [
    { type: "code", lang: "bash", text: "uv venv" },
    { type: "paragraph", inline: [text("完成後再檢查。")] },
  ]);
  assert.deepEqual(second.inline, [text("下一步")]);
});

test("清單：項目符號換成編號時另起一份清單；段落後面可以直接接清單", () => {
  const blocks = parse("做法：\n- 甲\n- 乙\n1. 一");
  assert.deepEqual(blocks.map((block) => block.type), ["paragraph", "list", "list"]);
  assert.deepEqual(blocks[1].items.map((item) => item.ordered), [false, false]);
  assert.deepEqual(blocks[2].items.map((item) => item.marker), ["1."]);
});

test("勾選清單", () => {
  const [list] = parse("- [x] 已完成\n- [ ] 未完成\n- [X] 大寫也算");
  assert.deepEqual(
    list.items.map((item) => [item.task, item.inline]),
    [
      [true, [text("已完成")]],
      [false, [text("未完成")]],
      [true, [text("大寫也算")]],
    ],
  );
});

test("程式碼區塊：語言、內容，沒有結尾也到文件結束", () => {
  assert.deepEqual(parse("```sql\nSELECT 1;\n```\n後面"), [
    { type: "code", lang: "sql", text: "SELECT 1;" },
    { type: "paragraph", inline: [text("後面")] },
  ]);
  assert.deepEqual(parse("```\na\n\nb"), [{ type: "code", lang: "", text: "a\n\nb" }]);
  assert.deepEqual(parse("~~~python extra\nx = 1\n~~~"), [{ type: "code", lang: "python", text: "x = 1" }]);
  assert.deepEqual(parse("``` 行內 ``` 不是程式碼區塊"), [
    { type: "paragraph", inline: [{ type: "code", text: "行內" }, text(" 不是程式碼區塊")] },
  ]);
});

test("表格、引言、分隔線", () => {
  assert.deepEqual(parse("| a | b |\n|---|:-:|\n| 1 | **2** |"), [
    {
      type: "table",
      rows: [
        [[text("a")], [text("b")]],
        [[text("1")], [{ type: "strong", text: "2" }]],
      ],
    },
  ]);
  assert.deepEqual(parse("> 引言\n> 第二行"), [{ type: "quote", inline: [text("引言\n第二行")] }]);
  assert.deepEqual(parse("上\n\n---\n\n下"), [
    { type: "paragraph", inline: [text("上")] },
    { type: "hr" },
    { type: "paragraph", inline: [text("下")] },
  ]);
  assert.deepEqual(parse("* * *").map((block) => block.type), ["hr"]);
});

test("行內語法；HTML 只當文字", () => {
  assert.deepEqual(parseInline("`code` 與 **粗體** 與 [文字](https://example.test) 與 <b>x</b>"), [
    { type: "code", text: "code" },
    text(" 與 "),
    { type: "strong", text: "粗體" },
    text(" 與 "),
    { type: "link", text: "文字", url: "https://example.test" },
    text(" 與 <b>x</b>"),
  ]);
  assert.deepEqual(parseInline("`a **b** c`"), [{ type: "code", text: "a **b** c" }]);
  assert.deepEqual(parseInline("`` a`b `` 與 `沒有結尾"), [{ type: "code", text: "a`b" }, text(" 與 `沒有結尾")]);
  assert.deepEqual(parseInline("**** 與 **跨\n行**"), [text("**** 與 **跨\n行**")]);
  assert.deepEqual(parseInline(""), []);
});

test("很深的巢狀不會讓解析失敗", () => {
  const deep = Array.from({ length: 60 }, (_, index) => `${" ".repeat(index * 2)}- 第 ${index} 層`).join("\n");
  const blocks = parse(deep);
  assert.equal(blocks[0].type, "list");
});
