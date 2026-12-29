import { managementCommandIds, managementServiceIds } from './managementIds.mjs';

// 음향과 번역은 일반 재개 명령에서 검토 지문을 확인한다. 미지원 서비스는 재개를 요청하지 않는다.
const reviewedResumeServices = new Set([
  managementServiceIds.minimaxH3Image,
  managementServiceIds.minimaxH3I2v,
  managementServiceIds.minimaxH3Ref2va,
  managementServiceIds.kimodo,
  managementServiceIds.dwpose,
]);
const fingerprintResumeServices = new Set([
  managementServiceIds.musicMinimax,
  managementServiceIds.sfxDashengAudiogen,
  managementServiceIds.promptTranslation,
]);

export function generationResumeCommand(service) {
  if (reviewedResumeServices.has(service)) return managementCommandIds.resumeReviewed;
  if (fingerprintResumeServices.has(service)) return managementCommandIds.resume;
  return null;
}
