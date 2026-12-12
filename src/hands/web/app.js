// hands 成果瀏覽：唯讀網頁畫面（E59）；頂部只顯示 SQLite 的成果筆數，詳情顯示建議 prompt（E60）。
// 只呼叫既有的 v1 讀取 API；讀全文用維護讀取（maintenance），不計任務使用次數。
// 所有資料都用 textContent 或文字節點顯示，不把資料當 HTML 解析。
"use strict";

(() => {
  const PAGE_SIZE = 50;
  const KIND_LABELS = { experience: "經驗", preference: "偏好與習慣", standard: "規範與標準", procedure: "流程" };
  const BASIS_LABELS = { user_directive: "使用者要求", observation: "實際觀察", inference: "AI 推論" };
  const VERIFICATION_LABELS = { unverified: "未驗證", verified: "已驗證", disputed: "有爭議" };
  const STATUS_LABELS = { active: "啟用", disabled: "停用" };
  const FIELD_LABELS = {
    title: "標題",
    summary: "摘要",
    keywords: "關鍵字",
    kind: "類型",
    domain_id: "領域",
    content_md: "全文",
    applies_when: "適用情境",
    basis: "依據",
    verification_status: "驗證狀態",
    suggested_prompt: "建議 prompt",
    status: "狀態",
  };
  const PLACEHOLDER = "點一筆成果，查看全文、來源與版本歷史。";
  const PROMPT_KINDS = ["procedure", "experience"];
  const NARROW = window.matchMedia("(max-width: 899px)");

  const $ = (id) => document.getElementById(id);
  const state = {
    q: "",
    kind: "",
    domain: "",
    disabled: false,
    next: null,
    overview: null,
    selected: "",
    listSeq: 0,
    detailSeq: 0,
  };
  let searchTimer = 0;

  // ---------------------------------------------------------------- 共用

  function el(tag, props, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props || {})) {
      if (value === undefined || value === null || value === false) continue;
      if (key === "text") node.textContent = String(value);
      else if (key === "className") node.className = value;
      else node.setAttribute(key, value === true ? "" : String(value));
    }
    for (const child of children) {
      if (child !== undefined && child !== null && child !== false) node.append(child);
    }
    return node;
  }

  async function api(path, options) {
    let response;
    try {
      response = await fetch(path, options);
    } catch (error) {
      throw new Error("hands 服務沒有在執行：請執行 hands ui，再重新整理這一頁。");
    }
    let body = null;
    try {
      body = await response.json();
    } catch (error) {
      body = null;
    }
    if (!response.ok || !body || body.ok !== true) {
      const message = body && body.error && body.error.message;
      throw new Error(message || `hands 服務回應錯誤（HTTP ${response.status}）。`);
    }
    return body;
  }

  function query(params) {
    const search = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (value !== "" && value !== undefined && value !== null) search.set(key, String(value));
    }
    return search.toString();
  }

  function pad(value) {
    return String(value).padStart(2, "0");
  }

  function formatTime(iso) {
    const date = new Date(iso);
    if (!iso || Number.isNaN(date.getTime())) return iso || "";
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  function label(map, value) {
    return map[value] || value || "";
  }

  function showBanner(message) {
    const banner = $("banner");
    banner.textContent = message || "";
    banner.hidden = !message;
  }

  function selectedHash() {
    try {
      return decodeURIComponent(window.location.hash.slice(1));
    } catch (error) {
      return "";
    }
  }

  function memoryLink(id) {
    return el("a", { className: "ref", href: `#${encodeURIComponent(id)}`, text: id });
  }

  function joinLinks(ids) {
    const out = [];
    ids.forEach((id, index) => {
      if (index > 0) out.push("、");
      out.push(memoryLink(id));
    });
    return out;
  }

  // ---------------------------------------------------------------- 頂部與統計

  function renderStatus(overview) {
    const counts = overview.by_status || {};
    $("status").textContent = `成果 ${counts.active ?? overview.total} 筆（停用 ${counts.disabled ?? 0} 筆）`;
  }

  function chip(text, count, pressed, onClick) {
    if (!onClick) return el("span", { className: "chip static" }, text, el("b", { text: count }));
    const button = el(
      "button",
      { type: "button", className: "chip", "aria-pressed": pressed ? "true" : "false" },
      text,
      el("b", { text: count }),
    );
    button.addEventListener("click", onClick);
    return button;
  }

  function renderStats() {
    const overview = state.overview;
    if (!overview) return;
    $("kind-stats").replaceChildren(
      ...Object.keys(KIND_LABELS).map((kind) =>
        chip(KIND_LABELS[kind], overview.by_kind[kind] || 0, state.kind === kind, () =>
          setFilter("kind", state.kind === kind ? "" : kind),
        ),
      ),
    );
    $("domain-stats").replaceChildren(
      ...overview.by_domain
        .filter((domain) => domain.count > 0)
        .map((domain) =>
          domain.code
            ? chip(domain.name || domain.code, domain.count, state.domain === domain.code, () =>
                setFilter("domain", state.domain === domain.code ? "" : domain.code),
              )
            : chip(domain.name || "未指定", domain.count, false, null),
        ),
    );
  }

  async function loadStats() {
    try {
      state.overview = await api(`/v1/overview?${query({ include_disabled: state.disabled })}`);
      renderStats();
    } catch (error) {
      showBanner(error.message);
    }
  }

  function setFilter(name, value) {
    state[name] = value;
    $(name).value = value;
    renderStats();
    loadList();
  }

  // ---------------------------------------------------------------- 清單

  function listItem(item) {
    const link = el(
      "a",
      { className: "item", href: `#${encodeURIComponent(item.id)}`, "aria-current": item.id === state.selected ? "true" : null },
      el(
        "span",
        { className: "item-title" },
        item.title,
        item.status === "disabled" ? el("span", { className: "badge off", text: "停用" }) : null,
      ),
      el(
        "span",
        { className: "item-meta" },
        el("span", { className: `badge kind-${item.kind}`, text: label(KIND_LABELS, item.kind) }),
        item.domain ? el("span", { text: item.domain.name || item.domain.code }) : null,
        el("span", { text: `第 ${item.current_revision} 版` }),
        el("span", { text: formatTime(item.updated_at) }),
      ),
      el("span", { className: "item-summary", text: item.summary }),
    );
    link.dataset.id = item.id;
    return el("li", null, link);
  }

  async function loadList(append = false) {
    const seq = append ? state.listSeq : ++state.listSeq;
    const offset = append ? state.next : 0;
    const more = $("more");
    more.disabled = true;
    if (!append) $("list-meta").textContent = "讀取中…";
    try {
      const params = {
        q: state.q,
        kind: state.kind,
        domain: state.domain,
        include_disabled: state.disabled,
        limit: PAGE_SIZE,
        offset,
      };
      const result = await api(`/v1/find?${query(params)}`);
      if (seq !== state.listSeq) return;
      showBanner("");
      const items = result.items.map(listItem);
      if (append) $("list").append(...items);
      else $("list").replaceChildren(...items);
      state.next = result.next_offset;
      more.hidden = result.next_offset === null || result.next_offset === undefined;
      const order = state.q ? "依相關度排序" : "由新到舊";
      $("list-meta").textContent = result.no_match ? "沒有符合的成果。" : `共 ${result.total} 筆，${order}`;
    } catch (error) {
      if (seq !== state.listSeq) return;
      showBanner(error.message);
      if (!append) $("list-meta").textContent = "";
    } finally {
      if (seq === state.listSeq) more.disabled = false;
    }
  }

  // ---------------------------------------------------------------- 詳情

  function section(title, ...children) {
    return el("section", { className: "block" }, el("h3", { text: title }), ...children);
  }

  function markSelected() {
    for (const link of document.querySelectorAll("#list a.item")) {
      if (link.dataset.id === state.selected) link.setAttribute("aria-current", "true");
      else link.removeAttribute("aria-current");
    }
  }

  function renderSources(sources) {
    if (!sources || !sources.length) return el("p", { className: "muted", text: "這一版沒有記錄來源。" });
    return el(
      "ul",
      { className: "sources" },
      ...sources.map((source) =>
        el(
          "li",
          null,
          el("span", { text: source.session_title || source.session_id }),
          el("small", {
            text: [source.agent_tool, source.session_title ? source.session_id : null, source.locator].filter(Boolean).join("｜"),
          }),
        ),
      ),
    );
  }

  function renderRelations(relations) {
    const outgoing = (relations && relations.outgoing) || [];
    const incoming = (relations && relations.incoming) || [];
    const derived = outgoing.filter((relation) => relation.type === "derived_from").map((relation) => relation.to);
    const merged = incoming.filter((relation) => relation.type === "derived_from").map((relation) => relation.from);
    const rows = [];
    if (derived.length) rows.push(el("p", null, "整併自：", ...joinLinks(derived)));
    if (merged.length) rows.push(el("p", null, "已整併進：", ...joinLinks(merged)));
    return rows.length ? el("div", { className: "relations" }, ...rows) : null;
  }

  function renderRevisions(items) {
    return el(
      "ol",
      { className: "revisions" },
      ...[...items].reverse().map((item) => {
        const changed = (item.changed_fields || []).map((name) => label(FIELD_LABELS, name));
        return el(
          "li",
          null,
          el("span", {
            className: "rev-head",
            text: `第 ${item.revision} 版｜${formatTime(item.created_at)}｜${label(STATUS_LABELS, item.status)}`,
          }),
          el("span", { text: item.change_reason || "（沒有記錄原因）" }),
          changed.length ? el("small", { text: `改了：${changed.join("、")}` }) : null,
        );
      }),
    );
  }

  async function copyPrompt(text, body, button, hint) {
    try {
      if (!navigator.clipboard || !window.isSecureContext) throw new Error("clipboard unavailable");
      await navigator.clipboard.writeText(text);
      hint.textContent = "";
      button.textContent = "已複製";
      window.setTimeout(() => {
        button.textContent = "複製";
      }, 2000);
    } catch (error) {
      const range = document.createRange();
      range.selectNodeContents(body);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      hint.textContent = "請按 Ctrl+C 複製";
    }
  }

  function renderPrompt(memory) {
    const text = memory.suggested_prompt;
    if (!text) {
      if (!PROMPT_KINDS.includes(memory.kind)) return null;
      return el(
        "section",
        { className: "prompt empty" },
        el("h3", { text: "建議 prompt" }),
        el("p", { className: "muted", text: "還沒有建議 prompt。" }),
      );
    }
    const body = el("pre", { className: "prompt-text" }, text);
    const hint = el("span", { className: "copy-hint", role: "status" });
    const button = el("button", { type: "button", className: "copy", text: "複製" });
    button.addEventListener("click", () => copyPrompt(text, body, button, hint));
    return el(
      "section",
      { className: "prompt" },
      el("div", { className: "prompt-head" }, el("h3", { text: "建議 prompt" }), hint, button),
      body,
    );
  }

  function renderDetail(memory, revisions) {
    const badges = el(
      "p",
      { className: "badges" },
      el("span", { className: `badge kind-${memory.kind}`, text: label(KIND_LABELS, memory.kind) }),
      memory.domain ? el("span", { className: "badge", text: memory.domain.name || memory.domain.code }) : null,
      el("span", { className: memory.status === "active" ? "badge" : "badge off", text: label(STATUS_LABELS, memory.status) }),
      el("span", {
        className: `badge verify-${memory.verification_status}`,
        text: label(VERIFICATION_LABELS, memory.verification_status),
      }),
      el("span", { className: "badge", text: `依據：${label(BASIS_LABELS, memory.basis)}` }),
      el("span", { className: "badge", text: `第 ${memory.current_revision} 版` }),
    );
    const facts = el(
      "dl",
      { className: "facts" },
      el("dt", { text: "ID" }),
      el("dd", { text: memory.id }),
      el("dt", { text: "建立" }),
      el("dd", { text: formatTime(memory.created_at) }),
      el("dt", { text: "更新" }),
      el("dd", { text: formatTime(memory.updated_at) }),
      el("dt", { text: "任務使用次數" }),
      el("dd", { text: memory.use_count }),
    );
    const body = el("div", { className: "md" });
    body.append(renderMarkdown(memory.content_md));
    const parts = [el("h2", { text: memory.title }), badges];
    const prompt = renderPrompt(memory);
    if (prompt) parts.push(prompt);
    parts.push(facts, section("摘要", el("p", { text: memory.summary })));
    if (memory.applies_when) parts.push(section("適用情境", el("p", { text: memory.applies_when })));
    if (memory.keywords && memory.keywords.length) {
      const words = memory.keywords.map((word) => el("span", { className: "kw", text: word }));
      parts.push(section("關鍵字", el("p", { className: "keywords" }, ...words)));
    }
    parts.push(section("全文", body));
    parts.push(section("來源", renderSources(memory.sources)));
    const relations = renderRelations(memory.relations);
    if (relations) parts.push(section("相關成果", relations));
    parts.push(section("版本歷史", renderRevisions(revisions.items || [])));
    $("detail").replaceChildren(...parts);
  }

  async function showDetail(id) {
    const seq = ++state.detailSeq;
    const detail = $("detail");
    state.selected = id;
    markSelected();
    if (!id) {
      detail.replaceChildren(el("p", { className: "placeholder", text: PLACEHOLDER }));
      return;
    }
    detail.replaceChildren(el("p", { className: "placeholder", text: "讀取中…" }));
    try {
      const [loaded, revisions] = await Promise.all([
        api("/v1/get", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ids: [id], purpose: "maintenance" }),
        }),
        api(`/v1/memories/${encodeURIComponent(id)}/revisions`),
      ]);
      if (seq !== state.detailSeq) return;
      const memory = loaded.items[0];
      if (!memory) {
        detail.replaceChildren(el("p", { className: "placeholder", text: `找不到成果 ${id}。` }));
        return;
      }
      renderDetail(memory, revisions);
      if (NARROW.matches) detail.scrollIntoView({ block: "start" });
    } catch (error) {
      if (seq !== state.detailSeq) return;
      detail.replaceChildren(el("p", { className: "placeholder error", text: error.message }));
    }
  }

  // ---------------------------------------------------------------- 全文：簡單的 Markdown

  const LIST_LINE = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
  const TABLE_LINE = /^\s*\|/;
  const QUOTE_LINE = /^\s*>/;

  function inline(text) {
    const pattern = /`([^`]+)`|\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)\s]+)\)/g;
    const out = [];
    let last = 0;
    let match;
    while ((match = pattern.exec(text)) !== null) {
      if (match.index > last) out.push(text.slice(last, match.index));
      if (match[1] !== undefined) out.push(el("code", { text: match[1] }));
      else if (match[2] !== undefined) out.push(el("strong", { text: match[2] }));
      else out.push(`${match[3]}（${match[4]}）`);
      last = pattern.lastIndex;
    }
    if (last < text.length) out.push(text.slice(last));
    return out;
  }

  function renderList(lines) {
    const list = el("ul", { className: "md-list" });
    for (const line of lines) {
      const [, indent, marker, text] = line.match(LIST_LINE);
      const level = Math.min(Math.floor(indent.replace(/\t/g, "  ").length / 2), 2);
      const ordered = /\d/.test(marker);
      const item = el("li", { className: ordered ? `lvl-${level} ordered` : `lvl-${level}` });
      if (ordered) item.append(el("span", { className: "num", text: marker }));
      item.append(...inline(text));
      list.append(item);
    }
    return list;
  }

  function tableCells(line) {
    return line
      .trim()
      .replace(/^\|/, "")
      .replace(/\|$/, "")
      .split("|")
      .map((cell) => cell.trim());
  }

  function renderTable(lines) {
    const rows = lines.map(tableCells).filter((row) => !row.every((cell) => /^:?-{2,}:?$/.test(cell)));
    const table = el("table");
    rows.forEach((row, index) => {
      const tag = index === 0 ? "th" : "td";
      table.append(el("tr", null, ...row.map((cell) => el(tag, null, ...inline(cell)))));
    });
    return el("div", { className: "table-wrap" }, table);
  }

  function renderMarkdown(source) {
    const fragment = document.createDocumentFragment();
    const lines = String(source || "").replace(/\r\n?/g, "\n").split("\n");
    let paragraph = [];
    const flush = () => {
      if (paragraph.length) fragment.append(el("p", null, ...inline(paragraph.join("\n"))));
      paragraph = [];
    };
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      const fence = line.match(/^\s*(`{3,}|~{3,})/);
      if (fence) {
        flush();
        const code = [];
        i += 1;
        while (i < lines.length && !lines[i].trim().startsWith(fence[1])) {
          code.push(lines[i]);
          i += 1;
        }
        i += 1;
        fragment.append(el("pre", null, el("code", { text: code.join("\n") })));
        continue;
      }
      const heading = line.match(/^(#{1,6})\s+(.*)$/);
      if (heading) {
        flush();
        fragment.append(el(`h${Math.min(heading[1].length + 3, 6)}`, null, ...inline(heading[2])));
        i += 1;
        continue;
      }
      const block = [QUOTE_LINE, TABLE_LINE, LIST_LINE].find((pattern) => pattern.test(line));
      if (block) {
        flush();
        const group = [];
        while (i < lines.length && block.test(lines[i])) {
          group.push(lines[i]);
          i += 1;
        }
        if (block === QUOTE_LINE) {
          const quote = group.map((text) => text.replace(/^\s*>\s?/, "")).join("\n");
          fragment.append(el("blockquote", null, ...inline(quote)));
        } else if (block === TABLE_LINE) {
          fragment.append(renderTable(group));
        } else {
          fragment.append(renderList(group));
        }
        continue;
      }
      if (line.trim()) paragraph.push(line);
      else flush();
      i += 1;
    }
    flush();
    return fragment;
  }

  // ---------------------------------------------------------------- 事件與啟動

  function bindEvents() {
    $("filters").addEventListener("submit", (event) => event.preventDefault());
    $("q").addEventListener("input", () => {
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(() => {
        state.q = $("q").value.trim();
        loadList();
      }, 300);
    });
    $("kind").addEventListener("change", () => setFilter("kind", $("kind").value));
    $("domain").addEventListener("change", () => setFilter("domain", $("domain").value));
    $("disabled").addEventListener("change", () => {
      state.disabled = $("disabled").checked;
      loadStats();
      loadList();
    });
    $("more").addEventListener("click", () => loadList(true));
    window.addEventListener("hashchange", () => showDetail(selectedHash()));
  }

  async function start() {
    for (const [value, text] of Object.entries(KIND_LABELS)) $("kind").append(el("option", { value, text }));
    bindEvents();
    try {
      const overview = await api(`/v1/overview?${query({ include_disabled: true })}`);
      renderStatus(overview);
      for (const domain of overview.by_domain) {
        if (domain.code) $("domain").append(el("option", { value: domain.code, text: domain.name || domain.code }));
      }
    } catch (error) {
      $("status").textContent = "";
      showBanner(error.message);
    }
    await Promise.all([loadStats(), loadList()]);
    if (selectedHash()) showDetail(selectedHash());
  }

  start();
})();
