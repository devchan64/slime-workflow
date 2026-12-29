import { fileObservation, generationStatus, mediaKind, mediaResultStatus } from './generationIds.mjs';
import { managementServiceIds } from './managementIds.mjs';
const resultStatuses = new Set(Object.values(mediaResultStatus));

export function isMediaResultStatus(value) {
  return resultStatuses.has(value);
}

function validAudioTracks(tracks) {
  if (!Array.isArray(tracks)) return false;
  const paths = new Set();
  for (const track of tracks) {
    if (typeof track?.label !== "string" || !track.label.trim()) return false;
    if (typeof track.wav !== "string" || !track.wav.trim() || paths.has(track.wav)) return false;
    if (track.mp3 != null && typeof track.mp3 !== "string") return false;
    paths.add(track.wav);
  }
  return true;
}

export function validMediaResultDetails(job,kind,service) {
  if (job.note!=null && typeof job.note!=="string") return false;
  if (job.result_status===mediaResultStatus.available && [mediaKind.image,mediaKind.video].includes(kind)) {
    const field=kind===mediaKind.video && service!==managementServiceIds.dwpose ? mediaKind.video : mediaKind.image;
    if (typeof job[field]!=="string" || !job[field]) return false;
  }
  if (kind!==mediaKind.audio) return true;
  if (job.tracks != null && !validAudioTracks(job.tracks)) return false;
  if (job.result_status !== mediaResultStatus.available || job.file_observation === fileObservation.unavailable) return true;
  // 분리 트랙이 없는 이전 이력은 단일 원곡 주소로 재생한다.
  return Boolean(job.tracks?.length || (typeof job.audio === "string" && job.audio));
}

export function mediaResultPendingMessage(job){
  if(job?.result_status!==mediaResultStatus.not_ready || job.file_observation===fileObservation.unavailable)return "";
  if([generationStatus.queued,generationStatus.running].includes(job.status))return "결과 파일은 아직 준비되지 않았습니다. 작업 진행 상태를 확인하세요.";
  if([generationStatus.failed,generationStatus.cancelled,generationStatus.canceled,generationStatus.paused].includes(job.status))return "결과 파일을 표시할 수 없습니다. 작업 상태와 이력을 확인하세요.";
  return "결과 파일이 아직 준비되지 않았습니다. 작업 상태와 이력을 확인하세요.";
}

export function mediaResultErrorMessage(problem,fallback){
  if(problem instanceof TypeError)return fallback;
  return typeof problem?.message==="string" && problem.message.trim() ? problem.message : fallback;
}

// 선택이 바뀌거나 이미 실행된 경우 직전 조회의 대기 순서를 표시하지 않는다.
export function mediaQueuePosition(detail, id, state) {
  if (state !== generationStatus.queued || detail?.id !== id || detail.status !== state) return null;
  return Number.isSafeInteger(detail.queue_position) && detail.queue_position > 0 ? detail.queue_position : null;
}
