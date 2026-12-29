import { translationTargetLabel } from './translationTargets.mjs';
import { imageSampler, videoInputField } from './generationProposalIds.mjs';
import { managementServiceIds } from './managementIds.mjs';

const musicHistoryServices = new Set([
  managementServiceIds.musicMinimax,
]);
export function hasMusicHistory(service) {
  return musicHistoryServices.has(service);
}

export function supportsLoopHistory(service) {
  return service === managementServiceIds.musicMinimax || service === managementServiceIds.sfxDashengAudiogen;
}

export function historyImageSource(value) {
  if (typeof value !== 'string') return '';
  if (value.startsWith('data:image/')) return value;
  if (value.startsWith('iVBORw0KGgo') || value.startsWith('/9j/'))
    return `data:${value.startsWith('/9j/') ? 'image/jpeg' : 'image/png'};base64,${value}`;
  return '';
}

export function historyVideoSource(value) {
  if (typeof value !== 'string') return '';
  if (value.startsWith('data:video/')) return value;
  return value.length > 100 && /^[A-Za-z0-9+/=]+$/.test(value) ? `data:video/mp4;base64,${value}` : '';
}

export function isTranslationCheckTerms(value) {
  return (
    Array.isArray(value) &&
    value.every(
      (term) =>
        term &&
        typeof term.source === 'string' &&
        typeof term.target === 'string' &&
        typeof term.source_ref === 'string' &&
        Object.keys(term).every((key) => ['source', 'target', 'source_ref'].includes(key)),
    )
  );
}

export function historyInputSummary(request, service = '') {
  if (!request || typeof request !== 'object' || Array.isArray(request)) return [];
  const result = [];
  if (typeof request.history_tag === 'string' && request.history_tag.trim())
    result.push(`태그 ${request.history_tag.trim()}`);
  const imageTagEdited = service === managementServiceIds.minimaxH3Image && typeof request.history_tag === 'string';
  if (!imageTagEdited && typeof request.tag === 'string' && request.tag.trim() && request.tag.trim() !== service)
    result.push(`태그 ${request.tag.trim()}`);
  if (
    Number.isInteger(request.width) &&
    request.width > 0 &&
    Number.isInteger(request.height) &&
    request.height > 0
  )
    result.push(`${request.width} × ${request.height}`);
  if (service === managementServiceIds.musicMinimax && request.separate_mr) result.push('MR·보컬 분리');
  if (service === managementServiceIds.musicMinimax)
    result.push(`최소 시간 ${request.min_duration_seconds ?? 0}초`);
  if (
    typeof request.duration_seconds === 'number' &&
    Number.isFinite(request.duration_seconds) &&
    request.duration_seconds > 0
  )
    result.push(
      `${musicHistoryServices.has(service) ? '최대 출력 시간' : '길이'} ${request.duration_seconds}초`,
    );
  if (request.audio_available === true) result.push('WAV 오디오 결과');
  if (service !== managementServiceIds.dwpose && Number.isInteger(request.frames) && request.frames > 0)
    result.push(`${request.frames}프레임`);
  if (service !== managementServiceIds.dwpose && Number.isInteger(request.steps) && request.steps > 0)
    result.push(`${request.steps}스텝`);
  if (service === managementServiceIds.minimaxH3Image)
    result.push(
      request.sampler === imageSampler.euler ? 'Euler' : request.sampler === imageSampler.lcm ? 'LCM · 실험' : '샘플러 확인 필요',
    );
  if (service !== managementServiceIds.dwpose && Number.isInteger(request.seed) && request.seed >= 0)
    result.push(`시드 ${request.seed}`);
  if (typeof request.pose_include_hands === 'boolean')
    result.push(`손 상세 ${request.pose_include_hands ? '포함' : '제외'}`);
  if (typeof request.pose_include_face === 'boolean')
    result.push(`얼굴 상세 ${request.pose_include_face ? '포함' : '제외'}`);
  return result;
}

export function historyInputDetails(request) {
  return JSON.stringify(
    request,
    (key, value) => {
      if (key === videoInputField.images && Array.isArray(value))
        return value.map((item) =>
          typeof item === 'string' &&
          (item.startsWith('data:') || /^(?:iVBORw0KGgo|\/9j\/|R0lGOD|UklGR|Qk0)/.test(item))
            ? '[이미지 데이터 생략]'
            : item,
        );
      if (
        key === videoInputField.editVideo &&
        typeof value === 'string' &&
        value.length > 100 &&
        /^[A-Za-z0-9+/=]+$/.test(value)
      )
        return '[영상 데이터 생략]';
      return typeof value === 'string' && (value.startsWith('data:') || value.length > 10000)
        ? '[첨부 또는 긴 데이터 생략]'
        : value;
    },
    2,
  );
}

/** 미리보기에서 이미 표시한 최상위 필드만 제외하고 나머지 설정은 보존한다. */
export function historyInputAdditionalSettings(request, service = '') {
  if (!request || typeof request !== 'object' || Array.isArray(request)) return {};
  const rest = { ...request };
  if (service === managementServiceIds.musicMinimax) {
    delete rest.min_duration_seconds;
    delete rest.separate_mr;
  }
  if (service === managementServiceIds.promptTranslation) {
    if (typeof request.text === 'string' && request.text.trim()) delete rest.text;
    if (translationTargetLabel(request.target_language)) delete rest.target_language;
    if (
      Array.isArray(request.glossary) &&
      request.glossary.every(
        (term) =>
          term &&
          typeof term.source === 'string' &&
          typeof term.target === 'string' &&
          Object.keys(term).every((key) => ['source', 'target'].includes(key)),
      )
    )
      delete rest.glossary;
    if (isTranslationCheckTerms(request.check_terms)) delete rest.check_terms;
    if (typeof request.model_id === 'string' && request.model_id.trim()) delete rest.model_id;
  }
  if (hasMusicHistory(service) && typeof request.lyrics === 'string') delete rest.lyrics;
  if (
    supportsLoopHistory(service) &&
    typeof request.loop_request === 'boolean'
  )
    delete rest.loop_request;
  for (const key of ['user_prompt', 'prompt', 'negative_prompt', 'translation_source_ko']) {
    if (typeof request[key] === 'string' && request[key].trim()) delete rest[key];
  }
  if (
    Array.isArray(request.images) &&
    request.images.length &&
    request.images.every((value) => Boolean(historyImageSource(value)))
  )
    delete rest.images;
  for (const key of [videoInputField.editVideo]) {
    if (historyVideoSource(request[key])) delete rest[key];
  }
  if (typeof request.tag === 'string' && request.tag.trim()) delete rest.tag;
  if (
    Number.isInteger(request.width) &&
    request.width > 0 &&
    Number.isInteger(request.height) &&
    request.height > 0
  ) {
    delete rest.width;
    delete rest.height;
  }
  if (
    typeof request.duration_seconds === 'number' &&
    Number.isFinite(request.duration_seconds) &&
    request.duration_seconds > 0
  )
    delete rest.duration_seconds;
  if (request.audio_available === true) delete rest.audio_available;
  if (service !== managementServiceIds.dwpose)
    for (const key of ['frames', 'steps'])
      if (Number.isInteger(request[key]) && request[key] > 0) delete rest[key];
  if (service !== managementServiceIds.dwpose && Number.isInteger(request.seed) && request.seed >= 0)
    delete rest.seed;
  if (typeof request.pose_include_hands === 'boolean') delete rest.pose_include_hands;
  if (typeof request.pose_include_face === 'boolean') delete rest.pose_include_face;
  if (service === managementServiceIds.minimaxH3Image && [imageSampler.euler, imageSampler.lcm].includes(request.sampler))
    delete rest.sampler;
  return rest;
}
