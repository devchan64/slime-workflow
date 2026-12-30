import {chatQuery} from "../projectChatNavigation.mjs";
import {lookupId, lookupQuery} from "../managementLookupPages.mjs";
import {answerState, classifyAnswers, filterOptions} from "./reportProgress.mjs";

export const reportKey = "report";
export const pageSizes = [8, 16, 32];
const keys = {term:"reportSearch", state:"answerState", size:"reportSize", page:"reportPage", focus:"returnTo"};
const base = lookupQuery(lookupId.reports);

export function readListQuery(search) {
  const params = new URLSearchParams(search);
  const size = Number(params.get(keys.size));
  const page = Number(params.get(keys.page));
  const state = params.get(keys.state);
  return {
    session:params.get(chatQuery.session),
    term:params.get(keys.term)?.trim() ?? "",
    state:filterOptions.some(option => option.value === state) ? state : answerState.all,
    size:pageSizes.includes(size) ? size : pageSizes[0],
    page:Number.isSafeInteger(page) && page > 0 ? page : 1,
  };
}

export function listQuery({term, state, size, page, session}, {report, focus} = {}) {
  const params = new URLSearchParams(base);
  if (session) params.set(chatQuery.session, session);
  if (term) params.set(keys.term, term);
  if (state !== answerState.all) params.set(keys.state, state);
  if (size !== pageSizes[0]) params.set(keys.size, size);
  if (page > 1) params.set(keys.page, page);
  if (report) params.set(reportKey, report);
  if (focus) params.set(keys.focus, focus);
  return "?" + params;
}

export function returnTarget(search) {
  return new URLSearchParams(search).get(keys.focus);
}

export function reportPage(reports, query, returnId) {
  const term = query.term.toLowerCase();
  // 상태별 건수는 같은 검색어를 기준으로 계산한다. 미확인 상태는 전체에만 포함한다.
  const counts = Object.fromEntries(filterOptions.map(option => [option.value, 0]));
  const filtered = reports.filter(row => {
    if (![row.title, row.report_id].some(text => text.toLowerCase().includes(term))) return false;
    const state = classifyAnswers(row.progress);
    counts[answerState.all]++;
    if (state) counts[state]++;
    return query.state === answerState.all || state === query.state;
  });
  const total = filtered.length;
  const pages = Math.ceil(total / query.size);
  // 새 등록으로 순서가 바뀌어도 상세에서 돌아온 카드가 있는 페이지를 연다.
  const index = returnId ? filtered.findIndex(row => row.report_id === returnId) : -1;
  const page = index < 0 ? Math.min(query.page, Math.max(1, pages)) : Math.floor(index / query.size) + 1;
  const start = (page - 1) * query.size;
  const rows = filtered.slice(start, start + query.size);
  return {rows, counts, total, pages, page, first:total ? start + 1 : 0, last:start + rows.length};
}
