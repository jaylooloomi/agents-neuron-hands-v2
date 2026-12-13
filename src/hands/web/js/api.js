// 呼叫 hands 的 v1 讀取 API，錯誤轉成目前語言的訊息（text.js 的 apiErrorMessage）。
// 畫面只讀：唯一的 POST 是讀全文，而且用維護讀取（maintenance），不計任務使用次數。
import { UNASSIGNED } from "./labels.js";
import { apiErrorMessage } from "./text.js";

export const PAGE_SIZE = 50;

export async function api(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch (error) {
    throw new Error(apiErrorMessage(null));
  }
  let body = null;
  try {
    body = await response.json();
  } catch (error) {
    body = null;
  }
  if (!response.ok || !body || body.ok !== true) {
    const error = (body && body.error) || {};
    throw new Error(apiErrorMessage({ code: error.code, message: error.message, status: response.status }));
  }
  return body;
}

export function query(params) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== "" && value !== undefined && value !== null) search.set(key, String(value));
  }
  return search.toString();
}

export function getOverview(includeDisabled) {
  return api(`/v1/overview?${query({ include_disabled: includeDisabled })}`);
}

// 「未指定」領域送 domain_unassigned=true，不送 domain（E61）。
export function findMemories({ q, kind, domain, includeDisabled, offset }) {
  const params = { q, kind, include_disabled: includeDisabled, limit: PAGE_SIZE, offset };
  if (domain === UNASSIGNED) params.domain_unassigned = true;
  else params.domain = domain;
  return api(`/v1/find?${query(params)}`);
}

export async function getMemory(id) {
  const body = await api("/v1/get", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ids: [id], purpose: "maintenance" }),
  });
  return (body.items && body.items[0]) || null;
}

export function getRevisions(id) {
  return api(`/v1/memories/${encodeURIComponent(id)}/revisions`);
}

// 這台電腦的 hands 資訊（版本、工作目錄、本機儲存、資料專案）：只讀 GET /v1/about（frontendspec 13.6）。
export async function getAbout() {
  const body = await api("/v1/about");
  return body.about;
}

// 頂部同步狀態：只讀 GET /v1/sync，不觸發同步（D1）。
export async function getSync() {
  const body = await api("/v1/sync");
  return body.sync;
}

// 已沉澱的對話（frontendspec 第 14 節）：清單與一段對話的詳情，都只讀。status 是空字串時列全部。
export function listSessions({ status, offset, limit = PAGE_SIZE } = {}) {
  return api(`/v1/sessions?${query({ status, limit, offset })}`);
}

export async function getSession(agentTool, sessionId) {
  const body = await api(`/v1/sessions/${encodeURIComponent(agentTool)}/${encodeURIComponent(sessionId)}`);
  return body.session;
}
