import { managementCommandIds, managementServiceIds } from './managementIds.mjs';

const audioSourceServices = new Set([
  managementServiceIds.musicMinimax,
  managementServiceIds.musicHeartmula,
  managementServiceIds.sfxDashengAudiogen,
]);

// 기존 게이트웨이와 호환되도록 별도 분기가 없는 서비스는 영상 상태를 조회한다.
export function generationSourceStatusCommand(service) {
  if (service === managementServiceIds.minimaxH3Image) return managementCommandIds.hermesImageSourceStatus;
  if (audioSourceServices.has(service)) return managementCommandIds.hermesAudioSourceStatus;
  return managementCommandIds.hermesVideoSourceStatus;
}
