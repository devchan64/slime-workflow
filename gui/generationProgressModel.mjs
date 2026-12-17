export function validInferenceCompletion(value){
  return typeof value==='string' && /(?:Z|[+-]\d{2}:\d{2})$/i.test(value) && !Number.isNaN(Date.parse(value));
}

export const referencePreparationLabels=Object.freeze({reference_prepare:'참조 영상 준비',reference_text_encode:'편집 지시 인코딩',reference_vae_encode:'참조 영상 인코딩'});
const videoEditStageLabels=Object.freeze({...referencePreparationLabels,prepare:'작업 준비',load:'모델 불러오기',saving:'결과 저장'});
export function unmeasuredStageLabel(progress,service){
  if(service==='see-through'){
    const labels={prepare:'작업 준비',load:'모델 불러오기',depth:'깊이 추정',save:'PSD 저장'};
    return Object.hasOwn(labels,progress?.stage) ? labels[progress.stage] : '';
  }
  if(service==='qwen-image-layered' && progress?.stage==='save')return '결과 저장';
  const labels=service==='qwen-image-layered' || service==='minimax-h3-ref2va' ? videoEditStageLabels : referencePreparationLabels;
  return progress && Object.hasOwn(labels,progress.stage) ? labels[progress.stage] : '';
}
export function generationProgressSummary(progress,service){
  if(!progress)return '';
  return unmeasuredStageLabel(progress,service) || `단계 ${progress.step}/${progress.total}`;
}

/** 공용 진행 UI가 표시할 실제 단계 관측을 정규화한다. */
export function observedGenerationProgress(job){
  const event=job?.progress_event;
  const worker=job?.worker_progress ?? job?.metrics?.worker_progress;
  const eventEstimate=event && typeof event['generation.estimate.basis']==='string' && event['generation.estimate.basis'].trim() && typeof event['generation.estimate.scope']==='string' && event['generation.estimate.scope'].trim() && Number.isSafeInteger(event['generation.estimate.sample_count']) && event['generation.estimate.sample_count']>=0 ? {remaining:event['generation.estimate.remaining_seconds'],completion:event['generation.estimate.completion_time'],basis:event['generation.estimate.basis'],samples:event['generation.estimate.sample_count'],scope:event['generation.estimate.scope']} : null;
  const candidates=[event && {stage:event['generation.stage'],step:event['generation.step'],total:event['generation.step.total'],updatedAt:event['generation.updated_at'],scope:'추론 단계; 전체 작업 진행률과 별개',estimate:eventEstimate},worker && {stage:worker.stage,step:worker.step,total:worker.total,updatedAt:worker.updated_at,scope:typeof worker.scope==='string' ? worker.scope : undefined}];
  return candidates.find(value=>value && typeof value.stage==='string' && value.stage && Number.isInteger(value.step) && Number.isInteger(value.total) && value.total>0 && value.step>=0 && value.step<=value.total && typeof value.updatedAt==='string') || null;
}

/** 현재 Ref2VA 시도의 기록된 인코딩 관측이며 전체 비율을 추정하지 않는다. */
export function ref2vaEncodingObservation(detail){
  if(detail?.status!=="running" || detail.worker_metrics?.stage!=="reference_vae_encode")return null;
  const elapsed=detail.worker_metrics.elapsed_seconds;
  const matches=typeof detail.log==="string" ? [...detail.log.matchAll(/(?:^|\n)REF2VA_VAE_CLIP_DONE (\d+) seconds=[0-9.]+/g)] : [];
  const completed=matches.length ? Number(matches[matches.length-1][1]) : null;
  return {elapsed:Number.isFinite(elapsed) && elapsed>=0 ? elapsed : null,completed:Number.isSafeInteger(completed) && completed>0 ? completed : null};
}
