// 圖示：Lucide 的線條圖示、自繪的 hands logo 與一個自繪圖示；用 createElementNS 逐一建立圖形，不解析 SVG 字串，
// 也不另外載入 SVG 檔（frontendspec 5.1、D8）。
//
// 圖示來源：Lucide 官方 GitHub 儲存庫（lucide-icons/lucide），2026-12-13 下載 34 個 SVG，收錄其中 33 個
// （偏好與習慣改用自繪的圓鈕滑桿，沒有收錄 sliders-horizontal）；只取圖形資料，
// 轉換時只接受 path、circle、rect、line 等圖形與白名單屬性。兩個圖示在上游已更名：警告用
// triangle-exclamation-point，有爭議用 shield-exclamation-point。授權照錄 Lucide 的 LICENSE：
//
// ISC License
//
// Copyright (c) 2026 Lucide Icons and Contributors
//
// Permission to use, copy, modify, and/or distribute this software for any
// purpose with or without fee is hereby granted, provided that the above
// copyright notice and this permission notice appear in all copies.
//
// THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
// WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
// MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
// ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
// WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
// ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
// OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
//
// ---
//
// 本檔用到的圖示中，下列衍生自 Feather 專案，依 Lucide 的 LICENSE 另適用 MIT 授權：
// arrow-left、check、chevron-down、chevron-right、clock、info、panel-left（舊名 sidebar）、search、x。
//
// The MIT License (MIT) (for the icons listed above)
//
// Copyright (c) 2013-present Cole Bemis
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in all
// copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
// SOFTWARE.

const SVG_NS = "http://www.w3.org/2000/svg";

// 名稱 → [[圖形, 屬性], …]，24×24 的線條圖示。
export const ICONS = {
  "arrow-left": [["path", {"d": "m12 19-7-7 7-7"}], ["path", {"d": "M19 12H5"}]],
  "book-open": [["path", {"d": "M12 5v16"}], ["path", {"d": "M20.001 19A2 2 0 0 0 22 17V5a2 2 0 0 0-1.999-2L16 3.002A5 5 0 0 0 12 5a5 5 0 0 0-4-2H4a2 2 0 0 0-2 2v12a2 2 0 0 0 1.999 2H8a5 5 0 0 1 4 2 5 5 0 0 1 4-2z"}]],
  "box": [["path", {"d": "M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"}], ["path", {"d": "m3.3 7 8.7 5 8.7-5"}], ["path", {"d": "M12 22V12"}]],
  "briefcase": [["path", {"d": "M16 20V4a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"}], ["rect", {"x": "2", "y": "6", "width": "20", "height": "14", "rx": "2"}]],
  "chart-no-axes-column": [["path", {"d": "M5 21v-6"}], ["path", {"d": "M12 21V3"}], ["path", {"d": "M19 21V9"}]],
  "check": [["path", {"d": "M20 6 9 17l-5-5"}]],
  "chevron-down": [["path", {"d": "m6 9 6 6 6-6"}]],
  "chevron-right": [["path", {"d": "m9 18 6-6-6-6"}]],
  "circle-check": [["circle", {"cx": "12", "cy": "12", "r": "10"}], ["path", {"d": "m16 9-5.5 5.5L8 12"}]],
  "circle-dashed": [["path", {"d": "M10.1 2.182a10 10 0 0 1 3.8 0"}], ["path", {"d": "M13.9 21.818a10 10 0 0 1-3.8 0"}], ["path", {"d": "M17.609 3.721a10 10 0 0 1 2.69 2.7"}], ["path", {"d": "M2.182 13.9a10 10 0 0 1 0-3.8"}], ["path", {"d": "M20.279 17.609a10 10 0 0 1-2.7 2.69"}], ["path", {"d": "M21.818 10.1a10 10 0 0 1 0 3.8"}], ["path", {"d": "M3.721 6.391a10 10 0 0 1 2.7-2.69"}], ["path", {"d": "M6.391 20.279a10 10 0 0 1-2.69-2.7"}]],
  "circle-pause": [["circle", {"cx": "12", "cy": "12", "r": "10"}], ["line", {"x1": "10", "y1": "15", "x2": "10", "y2": "9"}], ["line", {"x1": "14", "y1": "15", "x2": "14", "y2": "9"}]],
  "clock": [["circle", {"cx": "12", "cy": "12", "r": "10"}], ["path", {"d": "M12 6v6l4 2"}]],
  "cloud-off": [["path", {"d": "M10.94 5.274A7 7 0 0 1 15.71 10h1.79a4.5 4.5 0 0 1 4.222 6.057"}], ["path", {"d": "M18.796 18.81A4.5 4.5 0 0 1 17.5 19H9A7 7 0 0 1 5.79 5.78"}], ["path", {"d": "m2 2 20 20"}]],
  "code-xml": [["path", {"d": "m18 16 4-4-4-4"}], ["path", {"d": "m6 8-4 4 4 4"}], ["path", {"d": "m14.5 4-5 16"}]],
  "copy": [["rect", {"x": "8", "y": "8", "width": "14", "height": "14", "rx": "2", "ry": "2"}], ["path", {"d": "M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"}]],
  "eye": [["path", {"d": "M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0"}], ["circle", {"cx": "12", "cy": "12", "r": "3"}]],
  "flask-conical": [["path", {"d": "M14 2v6a2 2 0 0 0 .245.96l5.51 10.08A2 2 0 0 1 18 22H6a2 2 0 0 1-1.755-2.96l5.51-10.08A2 2 0 0 0 10 8V2"}], ["path", {"d": "M6.453 15h11.094"}], ["path", {"d": "M8.5 2h7"}]],
  "info": [["circle", {"cx": "12", "cy": "12", "r": "10"}], ["path", {"d": "M12 16v-4"}], ["path", {"d": "M12 8h.01"}]],
  "layers": [["path", {"d": "M12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83z"}], ["path", {"d": "M2 12a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 12"}], ["path", {"d": "M2 17a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 17"}]],
  "megaphone": [["path", {"d": "M11 6a13 13 0 0 0 8.4-2.8A1 1 0 0 1 21 4v12a1 1 0 0 1-1.6.8A13 13 0 0 0 11 14H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2z"}], ["path", {"d": "M6 14a12 12 0 0 0 2.4 7.2 2 2 0 0 0 3.2-2.4A8 8 0 0 1 10 14"}], ["path", {"d": "M8 6v8"}]],
  "panel-left": [["rect", {"x": "3", "y": "3", "width": "18", "height": "18", "rx": "2"}], ["path", {"d": "M9 3v18"}]],
  "refresh-cw": [["path", {"d": "M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"}], ["path", {"d": "M21 3v5h-5"}], ["path", {"d": "M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"}], ["path", {"d": "M8 16H3v5"}]],
  "search": [["path", {"d": "m21 21-4.34-4.34"}], ["circle", {"cx": "11", "cy": "11", "r": "8"}]],
  "settings": [["path", {"d": "M9.671 4.136a2.34 2.34 0 0 1 4.659 0 2.34 2.34 0 0 0 3.319 1.915 2.34 2.34 0 0 1 2.33 4.033 2.34 2.34 0 0 0 0 3.831 2.34 2.34 0 0 1-2.33 4.033 2.34 2.34 0 0 0-3.319 1.915 2.34 2.34 0 0 1-4.659 0 2.34 2.34 0 0 0-3.32-1.915 2.34 2.34 0 0 1-2.33-4.033 2.34 2.34 0 0 0 0-3.831A2.34 2.34 0 0 1 6.35 6.051a2.34 2.34 0 0 0 3.319-1.915"}], ["circle", {"cx": "12", "cy": "12", "r": "3"}]],
  "shield-check": [["path", {"d": "M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"}], ["path", {"d": "m9 12 2 2 4-4"}]],
  "shield-exclamation-point": [["path", {"d": "M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"}], ["path", {"d": "M12 8v4"}], ["path", {"d": "M12 16h.01"}]],
  "sparkles": [["path", {"d": "M11.017 2.814a1 1 0 0 1 1.966 0l1.051 5.558a2 2 0 0 0 1.594 1.594l5.558 1.051a1 1 0 0 1 0 1.966l-5.558 1.051a2 2 0 0 0-1.594 1.594l-1.051 5.558a1 1 0 0 1-1.966 0l-1.051-5.558a2 2 0 0 0-1.594-1.594l-5.558-1.051a1 1 0 0 1 0-1.966l5.558-1.051a2 2 0 0 0 1.594-1.594z"}], ["path", {"d": "M20 2v4"}], ["path", {"d": "M22 4h-4"}], ["circle", {"cx": "4", "cy": "20", "r": "2"}]],
  "tag": [["path", {"d": "M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z"}], ["circle", {"cx": "7.5", "cy": "7.5", "r": ".5", "fill": "currentColor"}]],
  "triangle-exclamation-point": [["path", {"d": "m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"}], ["path", {"d": "M12 9v4"}], ["path", {"d": "M12 17h.01"}]],
  "user": [["path", {"d": "M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"}], ["circle", {"cx": "12", "cy": "7", "r": "4"}]],
  "users": [["path", {"d": "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"}], ["path", {"d": "M16 3.128a4 4 0 0 1 0 7.744"}], ["path", {"d": "M22 21v-2a4 4 0 0 0-3-3.87"}], ["circle", {"cx": "9", "cy": "7", "r": "4"}]],
  "workflow": [["rect", {"x": "3", "y": "3", "width": "8", "height": "8", "rx": "2"}], ["path", {"d": "M7 11v4a2 2 0 0 0 2 2h4"}], ["rect", {"x": "13", "y": "13", "width": "8", "height": "8", "rx": "2"}]],
  "x": [["path", {"d": "M18 6 6 18"}], ["path", {"d": "m6 6 12 12"}]],
  // 以下是自繪圖示，不是 Lucide 的圖示：偏好與習慣用的圓鈕滑桿，照設計圖的樣子畫。
  "sliders-knobs": [["path", {"d": "M3 7h2"}], ["path", {"d": "M11 7h10"}], ["circle", {"cx": "8", "cy": "7", "r": "3"}], ["path", {"d": "M3 17h10"}], ["path", {"d": "M19 17h2"}], ["circle", {"cx": "16", "cy": "17", "r": "3"}]],
};

// hands logo：自繪的實心手形（手掌、四指與拇指），不是 Lucide 的圖示；有正式 logo 時替換這一段（D8）。
export const LOGO = [
  ["rect", { x: "6.6", y: "10.4", width: "11.6", height: "11.2", rx: "4.6" }],
  ["rect", { x: "6.8", y: "4.4", width: "2.8", height: "10", rx: "1.4" }],
  ["rect", { x: "10", y: "2.4", width: "2.8", height: "11.5", rx: "1.4" }],
  ["rect", { x: "13.2", y: "3.4", width: "2.8", height: "10.5", rx: "1.4" }],
  ["rect", { x: "16.2", y: "6", width: "2.5", height: "8.5", rx: "1.25" }],
  ["rect", { x: "2.4", y: "11", width: "2.8", height: "8", rx: "1.4", transform: "rotate(-40 3.8 15)" }],
];

function shape(tag, attrs) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}

function svgRoot(size, className, label, extra) {
  const svg = shape("svg", { width: String(size), height: String(size), viewBox: "0 0 24 24", focusable: "false", ...extra });
  svg.setAttribute("class", className);
  if (label) {
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", label);
  } else {
    svg.setAttribute("aria-hidden", "true");
  }
  return svg;
}

// 線條圖示。filled：第一個圖形填滿，其餘圖形加上 icon-knockout（CSS 讓它變白），用於實心的勾選圓圈。
export function icon(name, { size = 20, className = "", filled = false, label = "" } = {}) {
  const shapes = ICONS[name];
  if (!shapes) throw new Error(`沒有這個圖示：${name}`);
  const svg = svgRoot(size, ["icon", filled ? "icon-filled" : "", className].filter(Boolean).join(" "), label, {
    fill: "none",
    stroke: "currentColor",
    "stroke-width": "2",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
  });
  shapes.forEach(([tag, attrs], index) => {
    const node = shape(tag, attrs);
    if (filled && index === 0) node.setAttribute("fill", "currentColor");
    else if (filled) node.setAttribute("class", "icon-knockout");
    svg.append(node);
  });
  return svg;
}

export function logo(size = 32) {
  const svg = svgRoot(size, "logo", "", { fill: "currentColor" });
  const hand = shape("g", { transform: "rotate(14 12 13)" });
  for (const [tag, attrs] of LOGO) hand.append(shape(tag, attrs));
  svg.append(hand);
  return svg;
}

// 頁面骨架裡的 <span data-icon="名稱"> 換成圖示；data-size 指定大小，class 照搬到圖示上。
export function hydrateIcons(root) {
  for (const slot of root.querySelectorAll("[data-icon]")) {
    const size = Number(slot.dataset.size) || 20;
    slot.replaceWith(icon(slot.dataset.icon, { size, className: slot.className }));
  }
}
