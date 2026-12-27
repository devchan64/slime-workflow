import { managementServiceIds } from './managementIds.mjs';
import { generationStatus } from './generationIds.mjs';

export const historyErrorScope = Object.freeze({
  history: 'history',
  input: 'input',
  pagination: 'pagination',
});

const videoServices = new Set([
  managementServiceIds.minimaxH3I2v,
  managementServiceIds.minimaxH3Ref2va,
]);
const attemptPattern = /^[a-f0-9]{32}$/;

export function usesAttemptThumbnail(service) {
  return videoServices.has(service) || service === managementServiceIds.dwpose || service === managementServiceIds.kimodo;
}

// null은 이미지 없음, 누락 또는 잘못된 시도 ID는 조회 결과를 신뢰할 수 없는 경우다.
export function validAttemptSummary(summary) {
  if (!Object.hasOwn(summary, 'image_attempt')) return false;
  const attempt = summary.image_attempt;
  return attempt === null || (typeof attempt === 'string' && attemptPattern.test(attempt));
}

export function hasCompletedVideoPreview(service, status, summary) {
  return status === generationStatus.completed && videoServices.has(service) &&
    attemptPattern.test(summary?.image_attempt || '');
}

export function validGeneratorHistoryPage(page,offset,limit,snapshot) {
  if(!page || !Number.isSafeInteger(offset) || offset<0 || !Number.isSafeInteger(limit) || limit<1 ||
     !Number.isSafeInteger(page.total) || page.total<offset || page.offset!==offset ||
     !Array.isArray(page.records) || page.records.length>limit || offset+page.records.length>page.total ||
     !page.records.every(row=>row && typeof row.id==="string" && row.id.length>0 && typeof row.recorded_status==="string") ||
     new Set(page.records.map(row=>row.id)).size!==page.records.length ||
     typeof page.snapshot!=="string" || !/^[a-f0-9]{64}$/.test(page.snapshot) || (snapshot && page.snapshot!==snapshot))return false;
  const end=offset+page.records.length;
  return page.next_offset===null ? end===page.total : page.records.length===limit && page.next_offset===end && end<page.total;
}

// 현재 검색어와 페이지 스냅샷은 유지하고 해당 카드의 상태만 교체한다.
export function withJobStatus(page,id,status) {
  if(!status || !page?.records.some(row=>row.id===id && row.recorded_status!==status))return page;
  return {...page,records:page.records.map(row=>row.id===id ? {...row,recorded_status:status} : row)};
}
