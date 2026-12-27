import { generationStage, generationStatus } from './generationIds.mjs';
import { managementServiceIds } from './managementIds.mjs';
export function validInferenceCompletion(value) {
  return (
    typeof value === 'string' && /(?:Z|[+-]\d{2}:\d{2})$/i.test(value) && !Number.isNaN(Date.parse(value))
  );
}

export const referencePreparationLabels = Object.freeze({
  reference_prepare: '참조 영상 준비',
  reference_text_encode: '편집 지시 인코딩',
  reference_vae_encode: '참조 영상 인코딩',
});
const videoEditStageLabels = Object.freeze({
  ...referencePreparationLabels,
  prepare: '작업 준비',
  load: '모델 불러오기',
  saving: '결과 저장',
});
export function unmeasuredStageLabel(progress, service) {
  const labels = service === managementServiceIds.minimaxH3Ref2va ? videoEditStageLabels : referencePreparationLabels;
  return progress && Object.hasOwn(labels, progress.stage) ? labels[progress.stage] : '';
}
export function generationProgressSummary(progress, service) {
  if (!progress) return '';
  return unmeasuredStageLabel(progress, service) || `단계 ${progress.step}/${progress.total}`;
}

const progressEventFields = Object.freeze({
  stage: 'generation.stage',
  step: 'generation.step',
  total: 'generation.step.total',
  updatedAt: 'generation.updated_at',
  basis: 'generation.estimate.basis',
  scope: 'generation.estimate.scope',
  samples: 'generation.estimate.sample_count',
  remaining: 'generation.estimate.remaining_seconds',
  completion: 'generation.estimate.completion_time',
});

function readInferenceEstimate(generationEventRecord) {
  const estimateBasisText = generationEventRecord[progressEventFields.basis];
  const estimateScopeText = generationEventRecord[progressEventFields.scope];
  const estimateSampleCount = generationEventRecord[progressEventFields.samples];
  if (
    typeof estimateBasisText !== 'string' ||
    !estimateBasisText.trim() ||
    typeof estimateScopeText !== 'string' ||
    !estimateScopeText.trim() ||
    !Number.isSafeInteger(estimateSampleCount) ||
    estimateSampleCount < 0
  )
    return null;
  return {
    remaining: generationEventRecord[progressEventFields.remaining],
    completion: generationEventRecord[progressEventFields.completion],
    basis: estimateBasisText,
    samples: estimateSampleCount,
    scope: estimateScopeText,
  };
}

function validProgressObservation(progressObservationRecord) {
  if (!progressObservationRecord) return false;
  const { stage, step, total, updatedAt } = progressObservationRecord;
  return (
    typeof stage === 'string' &&
    stage.length > 0 &&
    typeof updatedAt === 'string' &&
    Number.isInteger(step) &&
    Number.isInteger(total) &&
    total > 0 &&
    step >= 0 &&
    step <= total
  );
}

// 단계 이벤트가 유효하면 추정치가 없어도 우선한다. 이벤트 자체가 손상된 경우에만 작업자 기록으로 대체한다.
export function observedGenerationProgress(generationJobRecord) {
  const generationEventRecord = generationJobRecord?.progress_event;
  if (generationEventRecord) {
    const eventProgressObservation = {
      stage: generationEventRecord[progressEventFields.stage],
      step: generationEventRecord[progressEventFields.step],
      total: generationEventRecord[progressEventFields.total],
      updatedAt: generationEventRecord[progressEventFields.updatedAt],
      scope: '추론 단계; 전체 작업 진행률과 별개',
      estimate: readInferenceEstimate(generationEventRecord),
    };
    if (validProgressObservation(eventProgressObservation)) return eventProgressObservation;
  }
  const workerProgressRecord =
    generationJobRecord?.worker_progress ?? generationJobRecord?.metrics?.worker_progress;
  if (!workerProgressRecord) return null;
  const workerProgressObservation = {
    stage: workerProgressRecord.stage,
    step: workerProgressRecord.step,
    total: workerProgressRecord.total,
    updatedAt: workerProgressRecord.updated_at,
    scope: typeof workerProgressRecord.scope === 'string' ? workerProgressRecord.scope : undefined,
  };
  return validProgressObservation(workerProgressObservation) ? workerProgressObservation : null;
}

/** 현재 Ref2VA 시도의 기록된 인코딩 관측이며 전체 비율을 추정하지 않는다. */
export function ref2vaEncodingObservation(detail) {
  if (detail?.status !== generationStatus.running || detail.worker_metrics?.stage !== generationStage.referenceVaeEncode) return null;
  const elapsed = detail.worker_metrics.elapsed_seconds;
  const matches =
    typeof detail.log === 'string'
      ? [...detail.log.matchAll(/(?:^|\n)REF2VA_VAE_CLIP_DONE (\d+) seconds=[0-9.]+/g)]
      : [];
  const completed = matches.length ? Number(matches[matches.length - 1][1]) : null;
  return {
    elapsed: Number.isFinite(elapsed) && elapsed >= 0 ? elapsed : null,
    completed: Number.isSafeInteger(completed) && completed > 0 ? completed : null,
  };
}
