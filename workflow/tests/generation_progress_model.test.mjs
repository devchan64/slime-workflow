import assert from 'node:assert/strict';
import {createRequire,Module} from 'node:module';
import {fileURLToPath} from 'node:url';
import {observedGenerationProgress,validInferenceCompletion,generationProgressSummary,ref2vaEncodingObservation} from '../../gui/generationProgressModel.mjs';
assert.equal(observedGenerationProgress({worker_progress:{stage:'inference',step:1,total:2,updated_at:'2026-11-25T00:00:00Z',scope:{unexpected:true}}}).scope,undefined);
assert.equal(generationProgressSummary({stage:'reference_vae_encode',step:0,total:8}),'참조 영상 인코딩');
assert.equal(generationProgressSummary({stage:'inference',step:3,total:8}),'단계 3/8');
assert.equal(generationProgressSummary({stage:'saving',step:8,total:8},'minimax-h3-ref2va'),'결과 저장');
assert.equal(generationProgressSummary({stage:'saving',step:8,total:8},'other'),'단계 8/8');

const guiRequire=createRequire(new URL('../../gui/package.json',import.meta.url));
const React=guiRequire('react'),{renderToStaticMarkup}=guiRequire('react-dom/server');
const output=guiRequire('esbuild').buildSync({entryPoints:[fileURLToPath(new URL('../../gui/GenerationProgress.jsx',import.meta.url))],bundle:true,platform:'node',format:'cjs',external:['react','react-dom'],write:false}).outputFiles[0].text;
const renderedModule=new Module(fileURLToPath(new URL('../../gui/progress-render-check.cjs',import.meta.url)));
renderedModule.filename=fileURLToPath(new URL('../../gui/progress-render-check.cjs',import.meta.url));
renderedModule.paths=Module._nodeModulePaths(fileURLToPath(new URL('../../gui/',import.meta.url)));
renderedModule._compile(output,renderedModule.filename);
const renderStage=(stage,service)=>renderToStaticMarkup(React.createElement(renderedModule.exports.default,{service,job:{status:'running',worker_progress:{stage,step:0,total:8,updated_at:'2026-11-25T00:00:00Z'}}}));
for(const stage of ['prepare','load','reference_prepare','reference_text_encode','reference_vae_encode','saving']){
  const html=renderStage(stage,'minimax-h3-ref2va');
  assert.match(html,/이 단계의 진행률은 제공되지 않습니다/);
  assert.doesNotMatch(html,/<progress|0\/8/);
}
assert.match(renderStage('inference','minimax-h3-ref2va'),/<progress aria-label="추론 단계 진행" aria-valuetext="0 \/ 8"/);
assert.match(renderStage('saving','other'),/<progress/);
for(const stage of ['__proto__','constructor','toString'])assert.ok(renderStage(stage,'other').includes(`${stage} 단계 진행`));
const damagedScope=renderToStaticMarkup(React.createElement(renderedModule.exports.default,{job:{status:'running',worker_progress:{stage:'inference',step:1,total:2,updated_at:'2026-11-25T00:00:00Z',scope:{invalid:true}}}}));
assert.match(damagedScope,/관측 범위 · 현재 단계/);
assert.match(damagedScope,/<progress/);
for(const id of ['job-a','job-b']){
  const html=renderToStaticMarkup(React.createElement(renderedModule.exports.default,{jobId:id,job:{status:'running',worker_progress:{stage:'inference',step:1,total:2,updated_at:'2026-11-25T00:00:00Z'}}}));
  assert.ok(html.includes(`aria-label="${id} · 추론 단계 진행"`));
}
const worker={stage:'inference',step:3,total:20,updated_at:'2026-11-22T14:45:00+09:00',scope:'추론 단계'};
assert.deepEqual(observedGenerationProgress({worker_progress:worker}),{stage:'inference',step:3,total:20,updatedAt:worker.updated_at,scope:'추론 단계'});
assert.equal(observedGenerationProgress({worker_progress:{...worker,step:21}}),null);
assert.equal(observedGenerationProgress({worker_progress:null}),null);
const event={'generation.stage':'inference','generation.step':4,'generation.step.total':20,'generation.updated_at':worker.updated_at};
assert.equal(observedGenerationProgress({progress_event:event,worker_progress:worker}).step,4);
assert.equal(observedGenerationProgress({progress_event:{...event,'generation.step':-1},worker_progress:worker}).step,3);

assert.equal(observedGenerationProgress({progress_event:event}).estimate,null);
const estimated={...event,'generation.estimate.basis':'추론 단계 표본','generation.estimate.scope':'추론 단계','generation.estimate.sample_count':2,'generation.estimate.remaining_seconds':120,'generation.estimate.completion_time':'2026-11-22T14:47:00+09:00'};
assert.equal(observedGenerationProgress({progress_event:estimated}).estimate.samples,2);
assert.equal(observedGenerationProgress({progress_event:{...estimated,'generation.estimate.sample_count':-1}}).estimate,null);

assert.equal(validInferenceCompletion('2026-11-22T14:47:00+09:00'),true);
assert.equal(validInferenceCompletion('2026-11-22T05:47:00Z'),true);
assert.equal(validInferenceCompletion('2026-11-22T14:47:00'),false);
assert.equal(validInferenceCompletion('not-a-date'),false);
assert.equal(validInferenceCompletion(null),false);
assert.equal(observedGenerationProgress({progress_event:{...estimated,'generation.estimate.scope':'  '}}).estimate,null);
assert.equal(observedGenerationProgress({progress_event:{...estimated,'generation.estimate.sample_count':Number.MAX_SAFE_INTEGER+1}}).estimate,null);

assert.deepEqual(ref2vaEncodingObservation({status:'running',worker_metrics:{stage:'reference_vae_encode',elapsed_seconds:125},log:'REF2VA_VAE_CLIP_DONE 3 seconds=60.98\nREF2VA_VAE_CLIP_START 4'}),{elapsed:125,completed:3});
assert.equal(ref2vaEncodingObservation({status:'completed',worker_metrics:{stage:'reference_vae_encode'}}),null);
assert.deepEqual(ref2vaEncodingObservation({status:'running',worker_metrics:{stage:'reference_vae_encode',elapsed_seconds:-1},log:'malformed'}),{elapsed:null,completed:null});

const workerProgressRecord = {stage:'saving',step:1,total:2,updated_at:'now'};
const currentProgressEvent = {'generation.stage':'inference','generation.step':0,'generation.step.total':3,'generation.updated_at':'now'};
const incompleteEventEstimate = observedGenerationProgress({worker_progress:workerProgressRecord,progress_event:currentProgressEvent});
assert.equal(incompleteEventEstimate.stage,'inference');
assert.equal(incompleteEventEstimate.estimate,null);
assert.equal(observedGenerationProgress({metrics:{worker_progress:workerProgressRecord},progress_event:{...currentProgressEvent,'generation.step':4}}).stage,'saving');

const renderMusicMetrics = metrics => renderToStaticMarkup(React.createElement(renderedModule.exports.default, {
  service: 'music-minimax', job: {status: 'running', metrics, estimate: {
    total_seconds:null, remaining:null, completion:null, estimated_progress:null, sample_count:0,
    updated_at:'2026-12-31T13:38:08+09:00',basis:'비교 표본',scope:'전체',
  }}, referenceTime:'2026-12-31T13:38:09+09:00',
}));
const musicStage = renderMusicMetrics({worker_progress:{
  stage:'denoise',step:257,total:960,updated_at:'2026-12-31T13:38:08+09:00'
}});
assert.match(musicStage,/오디오 노이즈 제거 · 단계 진행 257\/960 · 27%/);
assert.match(musicStage,/비교할 성공 이력이 없습니다/);
assert.match(musicStage,/전체 작업 진행률과 별개/);
const musicFrames = renderMusicMetrics({stage:'music_frames', generated_audio_seconds: 83.2});
assert.match(musicFrames,/생성 분량 83.2초/);
assert.doesNotMatch(musicFrames,/<progress/);
assert.match(renderMusicMetrics({stage:'separation'}),/MR·보컬 분리/);
