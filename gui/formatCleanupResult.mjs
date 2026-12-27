import {generationStatus} from './generationIds.mjs';

const CLEANUP_COMPLETED = 'cleared';
const deletableStates = new Set([
  generationStatus.completed, generationStatus.failed, generationStatus.cancelled, generationStatus.paused,
]);

// 조회 화면은 두 취소 표기를 표시하지만 삭제 API는 cancelled만 받는다.
export function canDeleteHistoryJob(state) {
  return deletableStates.has(state);
}

export function validCleanupResult(result,selected=false) {
  return Boolean(result && result.status===CLEANUP_COMPLETED && Number.isSafeInteger(result.deleted_jobs) && result.deleted_jobs>=0 &&
    (!selected || result.deleted_jobs===1) && Number.isSafeInteger(result.deleted_bytes) && result.deleted_bytes>=0 &&
    (result.skipped_jobs===undefined || Array.isArray(result.skipped_jobs)));
}

export function formatCleanupResult(result) {
  if (!Number.isFinite(result.deleted_bytes)) {
    return "삭제 명령을 처리했습니다. 삭제 용량은 서비스에서 제공하지 않았습니다.";
  }
  const preserved = result.skipped_jobs?.length || 0;
  const summary = "작업 " + result.deleted_jobs + "건 삭제 · " + result.deleted_bytes.toLocaleString("ko-KR") + "바이트 정리";
  return preserved ? summary + " · 삭제 제외 " + preserved + "건 보존" : summary;
}
