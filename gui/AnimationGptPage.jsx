import React,{useEffect,useRef,useState} from 'react';
import GeneratorPageIdentity from './GeneratorPageIdentity.jsx';
import GeneratorSectionCard from './GeneratorSectionCard.jsx';
import GeneratorUsage from './GeneratorUsage.jsx';
import HistoryCleanup from './HistoryCleanup.jsx';
import SeedInput from './SeedInput.jsx';
import ModelReadiness from './ModelReadiness.jsx';
import AnimationGptPreview from './AnimationGptPreview.jsx';
import {downloadCpuArchive} from './cpuArchive.mjs';
import {motionRequest} from './animationGptMotion.mjs';
import {managementCommand} from './managementCommand.js';
import {managementServiceIds,managementCommandIds as commands} from './managementIds.mjs';
import {generationStatus as status} from './generationIds.mjs';

const service=managementServiceIds.animationGpt;
const call=(command,payload)=>managementCommand(service,command,payload);
const initial={history_tag:'',prompt:'',seed:42,yaw_degrees:0,scale:.8,include_face:false};
const example='A swordsman steps forward and swings a longsword diagonally downward with both hands.';
const jobParam='job';
const label=job=>job.status===status.failed?'실패':job.phase;
const row='ag-actions';

function Progress({job,onCancel,disabled}){
  const [confirm,setConfirm]=useState(false);
  const estimate=job.estimate;
  return <section aria-label="진행 상태">
    <p role="status">{job.history_tag} · {label(job)} · {job.processed}/4단계 완료</p>
    <progress max={4} value={job.processed}/>
    <p>{estimate?.completion ? '예상 '+estimate.estimated_progress+'% · 총 '+estimate.total_seconds+'초 · 남은 시간 '+estimate.remaining+'초 · 완료 예상 '+new Date(estimate.completion).toLocaleTimeString() : '예상 시간 계산 중'}</p>
    {estimate && <p>{estimate.scope} · {estimate.basis} · 표본 {estimate.sample_count}건</p>}
    {job.cancel_requested ? <p>취소 요청 처리 중</p> : confirm ?
      <div className={row}><span>{job.id} 작업을 중지할까요?</span>
        <button type="button" disabled={disabled} onClick={onCancel}>중지 확정</button>
        <button type="button" onClick={()=>setConfirm(false)}>계속 실행</button></div> :
      <button type="button" disabled={disabled} onClick={()=>setConfirm(true)}>작업 중지</button>}
  </section>;
}

export default function AnimationGptPage(){
  const [values,setValues]=useState(initial),[review,setReview]=useState(null),[model,setModel]=useState(null);
  const [jobs,setJobs]=useState([]),[selected,select]=useState(()=>new URLSearchParams(location.search).get(jobParam)||'');
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
  const pending=useRef(false),form=useRef();
  const running=jobs.find(item=>item.status===status.running);
  const selectedJob=jobs.find(item=>item.id===selected);
  const reason=running ? '현재 CPU 생성이 끝나면 다음 모션을 접수할 수 있습니다.' :
    !model?.ready ? '모델 준비 상태를 확인하세요.' :
    model.generation_ready===false ? model.message :
    !values.history_tag.trim() || !values.prompt.trim() ? '생성 이력 태그와 영어 동작 설명을 입력하세요.' : '';
  const change=patch=>setValues(old=>({...old,...patch}));
  async function perform(task){
    if(pending.current)return;
    pending.current=true;setBusy(true);setError('');setNotice('');
    try{await task();}catch(problem){setError(problem.message);}finally{pending.current=false;setBusy(false);}
  }
  function refresh(clear=true){
    if(clear)select('');
    return perform(async()=>setJobs((await call(commands.history)).jobs));
  }
  useEffect(()=>{refresh(false);},[]);
  function update(job){setJobs(list=>list.map(item=>item.id===job.id ? job : item));}
  useEffect(()=>{
    if(!running || busy)return;
    const controller=new AbortController();
    const timer=setTimeout(async()=>{
      try{
        const result=await managementCommand(service,commands.status,{id:running.id},{signal:controller.signal});
        if(!controller.signal.aborted)update(result);
      }catch(problem){if(!controller.signal.aborted)setError(problem.message+' · 이력을 새로고침하세요.');}
    },2000);
    return ()=>{clearTimeout(timer);controller.abort();};
  },[running,busy]);
  function submit(){
    perform(async()=>{
      const job=await call(commands.generate,review);
      setReview(null);setJobs(list=>[job,...list]);select(current=>current || job.id);
      setNotice('접수한 작업 · '+job.id);
    });
  }
  function restore(job){
    setValues({...job.request,history_tag:job.history_tag});
    setReview(null);setNotice('입력을 불러왔습니다. 다음 검수 회차의 태그를 확인하세요.');
    form.current.open=true;form.current.scrollIntoView({block:'start'});
  }
  return <main className="single-generator-shell generator-page-standalone-shell">
    <article className="single-generator-page generator-page-common ag-motion">
      <GeneratorPageIdentity service={service} changelogCard showReturn={false}
        description="영어로 동작을 설명하면 20fps 22관절 모션과 16fps BODY18 포즈 영상을 생성합니다. 검과 손가락 좌표는 포함되지 않습니다."/>
      <GeneratorUsage generator={service}/>
      <GeneratorSectionCard title="모델 준비" summary={model?.generation_ready?'제작자 가중치 · CPU':'준비 상태 확인'}>
        <ModelReadiness service={service} onStatus={setModel}/>
      </GeneratorSectionCard>
      <GeneratorSectionCard cardRef={form} title="동작 입력" summary="CPU · 한 번에 한 건 · 길이 자동 결정" defaultOpen>
        <form onSubmit={e=>{e.preventDefault();if(!busy && !reason && !review)setReview(motionRequest(values));}}>
          <fieldset disabled={busy || !!review}>
            <label>생성 이력 태그<input required maxLength={80} placeholder="롱소드·사선베기·r1" value={values.history_tag} onChange={e=>change({history_tag:e.target.value})}/></label>
            <label>동작 설명 · 영어<textarea required rows={4} maxLength={2000} value={values.prompt} placeholder={example} onChange={e=>change({prompt:e.target.value})}/></label>
            <div className={row}>
              <button type="button" onClick={()=>change({prompt:example})}>사선 베기 예시 입력</button>
              <span>{values.prompt.length} / 2000자</span>
            </div>
            <SeedInput value={values.seed} onChange={seed=>change({seed})} max={2147483647}/>
            <div className={row}>
              <label>투영 각도 (°)<input required type="number" min="-180" max="180" step="any" value={values.yaw_degrees} onChange={e=>change({yaw_degrees:e.target.value})}/></label>
              <label>화면 배율<input required type="number" min="0.1" max="1" step="any" value={values.scale} onChange={e=>change({scale:e.target.value})}/></label>
              <label><input type="checkbox" checked={values.include_face} onChange={e=>change({include_face:e.target.checked})}/> 얼굴점 추정</label>
            </div>
            <p>각도와 배율은 포즈 영상에 적용됩니다. 0°가 인물 정면을 보장하지 않습니다.</p>
            <button type="submit" disabled={!!reason}>생성 요청 검토</button>
          </fieldset>
          {reason && <p>{reason}</p>}
          {review && <section className="generator-request-review">
            <h3>{review.history_tag}</h3><p>{review.prompt}</p>
            <p>시드 {review.seed} · {review.yaw_degrees}° · 배율 {review.scale} · 얼굴점 추정 {review.include_face?'사용':'꺼짐'}</p>
            <div className={row}>
              <button type="button" disabled={busy || !!reason} onClick={submit}>모션 생성 시작</button>
              <button type="button" disabled={busy} onClick={()=>setReview(null)}>입력 수정</button>
            </div>
          </section>}
        </form>
      </GeneratorSectionCard>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {busy && <p role="status">요청 처리 중…</p>}
      {running && <Progress key={running.id} job={running} disabled={busy} onCancel={()=>perform(async()=>update(await call(commands.cancel,{id:running.id})))}/>}
      <GeneratorSectionCard title="생성 이력과 결과" summary={jobs.length+'건'} defaultOpen>
        <button type="button" disabled={busy} onClick={()=>refresh()}>이력 새로고침</button>
        {!jobs.length && !busy && <p>생성 이력이 없습니다.</p>}
        {jobs.map(job=><section key={job.id} className="ag-record">
          <button type="button" className="ag-toggle" aria-expanded={job===selectedJob} onClick={()=>select(job===selectedJob?'':job.id)}>
            <strong>{job.history_tag}</strong><span>{label(job)} · {job.id}</span>
          </button>
          {job===selectedJob && <>
            <p>{job.request.prompt}</p>
            <p>시드 {job.request.seed} · {job.request.yaw_degrees}° · 배율 {job.request.scale} · 얼굴점 {job.request.include_face?'추정':'꺼짐'}</p>
            <div className={row}>
              <button type="button" disabled={busy} onClick={()=>restore(job)}>입력값 불러오기</button>
              {job.status===status.completed && <button type="button" disabled={busy}
                onClick={()=>perform(()=>downloadCpuArchive(job,part=>call(commands.motionExport,part)))}>결과 ZIP 저장</button>}
            </div>
            {job.error && <p role="alert">{job.error}</p>}
            {job.status===status.completed && <>
              <p>{job.frames}프레임 · {job.fps}fps · {(job.frames/job.fps).toFixed(2)}초 · 생성 소요 {(job.finished-job.started).toFixed(1)}초</p>
              <AnimationGptPreview job={job}/>
            </>}
          </>}
        </section>)}
        <HistoryCleanup key={selected} service={service} scopeLabel="AnimationGPT" job={selectedJob?.id}
          state={selectedJob?.status} blockedReason={running?'CPU 생성이 끝난 뒤 삭제하세요.':busy?'요청 처리 중입니다.':''}
          onDeleted={message=>{refresh();setNotice(message);}}/>
      </GeneratorSectionCard>
    </article>
  </main>;
}
