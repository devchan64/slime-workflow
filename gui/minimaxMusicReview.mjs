import {managementCommandIds} from './managementIds.mjs';

export const MUSIC_GENERATION_ACTION = managementCommandIds.generate;
export const MUSIC_PREPARATION_ACTION = managementCommandIds.prepare;

// 이전 작업에는 최소 시간이 없을 수 있다. 명시된 시간이 손상됐을 때는 기본값으로 덮지 않는다.
export function readSavedMusicInput(savedMusicRecord, expectedMusicJobId) {
  const savedMusicRequest = savedMusicRecord?.request;
  const maximumDurationSeconds = savedMusicRequest?.duration_seconds;
  const minimumDurationSeconds = savedMusicRequest?.min_duration_seconds;
  if (savedMusicRecord?.id !== expectedMusicJobId || typeof savedMusicRequest?.prompt !== 'string' ||
      (maximumDurationSeconds !== undefined && !Number.isFinite(maximumDurationSeconds)) ||
      (minimumDurationSeconds !== undefined && !Number.isFinite(minimumDurationSeconds))) {
    throw new Error('저장된 생성 입력을 확인할 수 없습니다.');
  }
  return savedMusicRequest;
}

export function buildMusicReviewPayload(musicInputForm, formattedMusicCaption) {
  const musicReviewPayload = {
    ...musicInputForm,
    prompt: formattedMusicCaption,
    action: MUSIC_GENERATION_ACTION,
    seed: Number(musicInputForm.seed),
    duration_seconds: Number(musicInputForm.duration_seconds),
    min_duration_seconds: Number(musicInputForm.min_duration_seconds),
  };
  if (!musicReviewPayload.lyrics.trim()) delete musicReviewPayload.lyrics;
  if (!musicReviewPayload.separate_mr) delete musicReviewPayload.separate_mr;
  return musicReviewPayload;
}
