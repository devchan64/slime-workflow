import { managementServiceIds } from './managementIds.mjs';
import { translationTargetLabel } from './translationTargets.mjs';
import { validGenerationJobId } from './generationJobId.mjs';
import React, { useState } from 'react';

function MediaThumbnail({ item }) {
  const [failed, setFailed] = useState(!item.src);
  return (
    <figure>
      {failed ? (
        <span role="status">미리보기를 불러올 수 없습니다.</span>
      ) : item.type === INPUT_IMAGE_TYPE ? (
        <img src={item.src} alt={item.label} onError={() => setFailed(true)} />
      ) : (
        <video
          src={item.src}
          controls
          preload="metadata"
          muted
          playsInline
          aria-label={item.label}
          onError={() => setFailed(true)}
        />
      )}
      <figcaption>{item.label}</figcaption>
    </figure>
  );
}

import {
  historyInputAdditionalSettings,
  historyInputDetails,
  historyInputSummary,
  hasMusicHistory,
  supportsLoopHistory,
  isTranslationCheckTerms,
  historyImageSource,
  historyVideoSource,
} from './historyInputSummary.mjs';

const REF2VA_SERVICE_ID = 'minimax-h3-ref2va';
const REF2VA_INPUT_PATH = '/management/assistant/minimax-h3-ref2va-input';
const INPUT_IMAGE_TYPE = 'image';
const INPUT_VIDEO_TYPE = 'video';

function savedInputMedia(savedInputRequest, generatorServiceId, generationJobId) {
  const previewMediaItems = [];
  if (Array.isArray(savedInputRequest.images)) {
    savedInputRequest.images.forEach((sourceImageValue, sourceImageIndex) => {
      if (typeof sourceImageValue !== 'string' || !sourceImageValue) return;
      previewMediaItems.push({
        label: `참조 이미지 ${sourceImageIndex + 1}`,
        src: historyImageSource(sourceImageValue),
        type: INPUT_IMAGE_TYPE,
      });
    });
  }
  const sourceVideoValue = savedInputRequest.edit_video;
  if (typeof sourceVideoValue === 'string' && sourceVideoValue) {
    const useJobPreview = generatorServiceId === REF2VA_SERVICE_ID && validGenerationJobId(generationJobId);
    const videoPreviewSource = useJobPreview
      ? `${REF2VA_INPUT_PATH}/${generationJobId}/preview`
      : historyVideoSource(sourceVideoValue);
    previewMediaItems.push({ label: '원본 영상', src: videoPreviewSource, type: INPUT_VIDEO_TYPE });
  }
  return previewMediaItems;
}

/** 저장 입력은 읽기 전용으로 표시하고 첨부 데이터는 미디어 미리보기로 표시한다. */
export default function HistoryInputPreview({ request, service, jobId }) {
  const summary = historyInputSummary(request, service);
  const isTranslation = service === managementServiceIds.promptTranslation;
  const targetLabel = isTranslation && translationTargetLabel(request.target_language);
  const prompts = [
    ['user_prompt', '사용자 프롬프트'],
    [
      'prompt',
      service === managementServiceIds.musicHeartmula
        ? '음악 태그'
        : service === managementServiceIds.sfxDashengAudiogen
          ? '효과음 설명'
          : '프롬프트',
    ],
    ['negative_prompt', '부정 프롬프트'],
    ['translation_source_ko', '번역 원문'],
    ...(isTranslation ? [['text', '한국어 원문']] : []),
  ].filter(([key]) => typeof request[key] === 'string' && request[key].trim());
  const additional = historyInputAdditionalSettings(request, service);
  const media = savedInputMedia(request, service, jobId);
  return (
    <>
      <strong>저장된 입력</strong>
      {summary.length > 0 && <p>{summary.join(' · ')}</p>}
      {prompts.map(([key, label]) => (
        <div key={key}>
          <strong>{label}</strong>
          <pre>{request[key]}</pre>
        </div>
      ))}
      {targetLabel && (
        <p>목표 언어 · {targetLabel}</p>
      )}
      {isTranslation &&
        Array.isArray(request.glossary) &&
        request.glossary.every(
          (term) => term && typeof term.source === 'string' && typeof term.target === 'string',
        ) && (
          <section aria-label="사용자가 지정한 용어">
            <strong>사용자가 지정한 용어</strong>
            {request.glossary.length ? (
              <ul>
                {request.glossary.map((term, index) => (
                  <li key={index}>
                    {term.source} → {term.target}
                  </li>
                ))}
              </ul>
            ) : (
              <p>지정한 용어 없음</p>
            )}
          </section>
        )}
      {isTranslation && isTranslationCheckTerms(request.check_terms) && (
        <section aria-label="번역 검사 용어">
          <strong>번역 검사 용어</strong>
          {request.check_terms.length ? (
            <ul>
              {request.check_terms.map((term, index) => (
                <li key={index}>
                  {term.source} → {term.target} · 출처: {term.source_ref}
                </li>
              ))}
            </ul>
          ) : (
            <p>검사 용어 없음</p>
          )}
        </section>
      )}
      {isTranslation &&
        typeof request.model_id === 'string' &&
        request.model_id.trim() && <p>번역 모델 · {request.model_id}</p>}
      {hasMusicHistory(service) && typeof request.lyrics === 'string' && (
        <section aria-label="가사·구간 태그">
          <strong>가사·구간 태그</strong>
          {request.lyrics.trim() ? <pre>{request.lyrics}</pre> : <p>입력된 가사 없음</p>}
        </section>
      )}
      {supportsLoopHistory(service) &&
        typeof request.loop_request === 'boolean' && (
          <p>반복 구조 · {request.loop_request ? '요청' : '없음'}</p>
        )}
      {media.length > 0 && (
        <div className="history-input-media" aria-label="입력 미디어">
          {media.map((item) => (
            <MediaThumbnail key={item.label} item={item} />
          ))}
        </div>
      )}
      {Object.keys(additional).length > 0 && (
        <section aria-label="추가 입력 설정">
          <strong>추가 입력 설정</strong>
          <pre>{historyInputDetails(additional)}</pre>
        </section>
      )}
    </>
  );
}
