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

const BYTES_PER_MIB = 1024 ** 2;

export function formatCleanupResult(result, selectedJob) {
  if (!Number.isFinite(result.deleted_bytes)) {
    return "삭제 명령을 처리했습니다. 삭제 용량은 서비스에서 제공하지 않았습니다.";
  }
  const preserved = result.skipped_jobs?.length || 0;
  const target = selectedJob ? [selectedJob.tag?.trim(),selectedJob.id].filter(Boolean).join(" · ") + " · " : "";
  const bytes = result.deleted_bytes;
  const size = bytes >= BYTES_PER_MIB
    ? (bytes / BYTES_PER_MIB).toLocaleString("ko-KR",{maximumFractionDigits:1}) + " MiB"
    : bytes.toLocaleString("ko-KR") + "바이트";
  const summary = target + "작업 " + result.deleted_jobs + "건 삭제 · " + size + " 정리";
  return preserved ? summary + " · 삭제 제외 " + preserved + "건 보존" : summary;
}
