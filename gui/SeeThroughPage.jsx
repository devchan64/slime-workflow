import SeeThroughPsd from "./SeeThroughPsd.jsx";
import React,{useEffect,useRef,useState} from "react";
import HistoryTagInput from "./HistoryTagInput.jsx";
import GeneratorPageIdentity from "./GeneratorPageIdentity.jsx";
import {focusGeneratorRegion} from "./GeneratorSectionNavigation.jsx";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import GeneratorUsage from "./GeneratorUsage.jsx";
import ModelReadiness from "./ModelReadiness.jsx";
import ReferenceImageInput from "./ReferenceImageInput.jsx";
import SeedInput from "./SeedInput.jsx";
import {randomSeed} from "./randomSeed.mjs";
import ActionButton from "./ActionButton.jsx";
import GenerationReviewActions from "./GenerationReviewActions.jsx";
import GpuQueueSummary from "./GpuQueueSummary.jsx";
import JobIdentifier from "./JobIdentifier.jsx";
import JobStatus from "./JobStatus.jsx";
import GenerationProgress from "./GenerationProgress.jsx";
import GeneratorJobControls from "./GeneratorJobControls.jsx";
import StandaloneGeneratorHistory from "./StandaloneGeneratorHistory.jsx";
import {validGenerationJobId} from "./generationJobId.mjs";
import {managementCommand} from "./managementCommand.js";
import {toolHistoryLink} from "./toolHistoryLink.mjs";
const service="see-through";
const toolId="see-through-generator";
const defaultSteps=120;
const page=`/management/frame/${toolId}/`;

function nextSeed(){
  try{return String(randomSeed(2147483647));}
  catch{return "";}
}

function inputHref(currentSessionId,restoreJobId){
  const inputQuery=new URLSearchParams();
  if(currentSessionId)inputQuery.set("session",currentSessionId);
  if(restoreJobId)inputQuery.set("restore",restoreJobId);
  return page+(inputQuery.size ? "?"+inputQuery : "");
}


async function readJob(id,{signal}={}){
  if(!validGenerationJobId(id))throw new Error("작업 번호를 확인하세요.");
  const response=await fetch('/management/assistant/see-through/'+id+'/input',{signal,cache:"no-store"});
  if(!response.ok)throw new Error("저장된 PNG와 시드를 확인할 수 없습니다.");
  const data=await response.json();
  if(data.id!==id || !data.request?.images?.[0])throw new Error("저장된 입력이 올바르지 않습니다.");
  return data;
}

function LayerResult({id,history=false}){
  const output="/management/assistant/see-through/"+id+"/";
  const [result,setResult]=useState(null),[error,setError]=useState(""),[revision,refresh]=useState(0);
  useEffect(()=>{
    if(!history)return;
    const resumed=event=>{if(event.detail===id)refresh(n=>n+1);};
    window.addEventListener("see-through-resumed",resumed);
    return ()=>window.removeEventListener("see-through-resumed",resumed);
  },[id,history]);
  useEffect(()=>{
    const controller=new AbortController();
    let timer;
    async function poll(){
      try{
        const next=await managementCommand(service,"status",{id},{signal:controller.signal});
        if(controller.signal.aborted)return;
        setResult({...next,queried_at:new Date().toISOString()});setError("");
        if(!["running","queued"].includes(next.status))return;
      }catch(problem){if(controller.signal.aborted)return;setError(problem.message);return;}
      timer=setTimeout(poll,5000);
    }
    poll();
    return ()=>{controller.abort();clearTimeout(timer);};
  },[id,revision]);
  const totalSteps=result?.metrics?.worker_progress?.step_total || result?.request?.steps || defaultSteps;
  return <section className="media-result-card"><h3>분리 결과</h3>
    <JobIdentifier id={id} action={<button onClick={()=>refresh(n=>n+1)}>결과 새로고침</button>}/>
    {error && <p role="alert">{error}</p>}
    {!result && !error && <p role="status">분리 결과를 불러오는 중입니다.</p>}
    {result && <><JobStatus state={result.status}/><GenerationProgress job={result} jobId={id} service={service}/>
      <GeneratorJobControls service={service} id={id} state={result.status} showActions={!history} refresh={()=>refresh(n=>n+1)}/>

      {result.status==="running" && result.metrics?.worker_progress?.stage==="inference" &&
        <p>{result.metrics.worker_progress.step < totalSteps/2 ? "몸과 의상 분리" : result.metrics.worker_progress.step < totalSteps ? "머리와 얼굴 분리" : "레이어 복원 및 깊이 추정"}</p>}
      {result.status==="failed" && <p role="alert">{result.error || "작업 로그에서 실패 원인을 확인하세요."}</p>}
      {result.status==="completed" &&
        <SeeThroughPsd key={revision} output={output}/>}
    </>}
  </section>;
}

export default function SeeThroughPage({embedded=false}){
  const query=new URLSearchParams(location.search);
  const currentSessionId=query.get("session");
  const inputBox=useRef(null);
  const selectedJob=query.get("job");
  if(validGenerationJobId(selectedJob) && ["layers","depth"].includes(query.get("psd"))){
    return <article className="media-generator-page generator-page-common">
      <a href={toolHistoryLink(toolId,currentSessionId)}>생성 이력</a>
      <h1>See-through PSD 미리보기</h1>
      <LayerResult key={selectedJob} id={selectedJob}/>
    </article>;
  }
  const historyView=!embedded && query.get("view")==="history";

  function focusInput(){
    const region=inputBox.current;
    if(!region)return;
    region.closest("details").open=true;
    focusGeneratorRegion(region);
  }
  return <article className="media-generator-page generator-page-common">
    <GeneratorPageIdentity service={service} embedded={embedded} returnHref="/management/" returnLabel="관리 화면" changelogCard/>
    <GeneratorUsage generator={service} title="사용설명서"/>
    <nav className="generator-section-navigation" aria-label="생성기 페이지 이동">
      {historyView ? <><a href={inputHref(currentSessionId)}>생성기 입력폼</a><span aria-current="page">생성 이력</span></> :
        <>{embedded ? <button type="button" onClick={focusInput}>생성 입력</button> : <span aria-current="page">생성기 입력폼</span>}<a href={toolHistoryLink(toolId,currentSessionId)} target="_blank" rel="noopener">생성 이력 (새 탭)</a></>}
    </nav>
    {historyView ? <StandaloneGeneratorHistory service={service} readJob={readJob}
      restore={(_,record)=>location.assign(inputHref(currentSessionId,record.id))}
      renderResult={id=><LayerResult key={id} id={id} history/>}/> : <LayerInput inputBox={inputBox}/>}
  </article>;
}

function LayerInput({inputBox}){

  const [file,setFile]=useState(null);
  const [seed,setSeed]=useState(nextSeed);
  const [randomize,setRandomize]=useState(true);
  const [model,setModel]=useState(null);
  const [historyTag,setHistoryTag]=useState("");
  const [pending,setPending]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
  const [checking,setChecking]=useState(false),[imageError,setImageError]=useState(false),[previewError,setPreviewError]=useState(false);
  const [job,setJob]=useState(()=>new URLSearchParams(location.search).get("job"));
  const [restoring,setRestoring]=useState(()=>new URLSearchParams(location.search).has("restore"));
  const submitLock=useRef(false),reviewButton=useRef(null),reviewBox=useRef(null);
  const seedValid=seed.trim()!=="" && Number.isInteger(Number(seed)) && Number(seed)>=0 && Number(seed)<=2147483647;

  const reasons=[!model?.generation_ready && "모델과 실행 환경을 확인하세요.",checking && "PNG 확인 중입니다.",
    (imageError || previewError) && "PNG를 다시 확인하세요.",!file && "원본 PNG를 선택하세요.",!seedValid && "시드를 확인하세요."];
  useEffect(()=>{
    const id=new URLSearchParams(location.search).get("restore");
    if(!id)return;
    const controller=new AbortController();
    readJob(id,{signal:controller.signal}).then(({request:r})=>{
      const bytes=Uint8Array.from(atob(r.images[0]),c=>c.charCodeAt(0));
      setFile(new File([bytes],"reference-1.png",{type:"image/png"}));
      setSeed(String(r.seed));setHistoryTag(r.history_tag ?? "");
      setNotice("저장한 입력을 복원했습니다.");inputBox.current?.focus();
    }).catch(e=>{if(!controller.signal.aborted)setError(e.message);}).finally(()=>{
      if(!controller.signal.aborted){setRestoring(false);const url=new URL(location.href);url.searchParams.delete("restore");history.replaceState(history.state,"",url);}
    });
    return ()=>controller.abort();
  },[]);
  useEffect(()=>{if(pending)reviewBox.current?.focus();},[pending]);
  async function review(){
    if(reasons.some(Boolean) || submitLock.current)return;
    submitLock.current=true;setBusy(true);setError("");
    try{
      const bitmap=await createImageBitmap(file);
      const size=bitmap.width+"×"+bitmap.height;bitmap.close();
      const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(",")[1]);reader.onerror=()=>reject(new Error("PNG를 다시 선택하세요."));reader.readAsDataURL(file);});
      setPending({name:file.name,size,payload:{action:"generate",images:[data],steps:defaultSteps,seed:Number(seed),history_tag:historyTag.trim()}});
    }catch(e){setError(e.message);}finally{submitLock.current=false;setBusy(false);}
  }
  async function submit(){
    if(!pending || submitLock.current || reasons.some(Boolean))return;
    submitLock.current=true;setBusy(true);setError("");
    try{
      const next=await managementCommand(service,"generate",pending.payload);
      if(!validGenerationJobId(next.id))throw new Error("접수 여부를 생성 이력에서 확인하세요.");
      setJob(next.id);setPending(null);
      setNotice("GPU 대기열에 접수했습니다. 사용한 시드 "+pending.payload.seed);
      if(randomize)setSeed(nextSeed());
      const url=new URL(location.href);url.searchParams.set("job",next.id);history.replaceState(history.state,"",url);
    }catch(e){setError(e.message);}finally{submitLock.current=false;setBusy(false);}
  }
  const locked=busy || Boolean(pending) || restoring;
  return <>
    <GeneratorSectionCard title="모델 준비"><ModelReadiness service={service} onStatus={setModel}/></GeneratorSectionCard>
    <GeneratorSectionCard title="생성 입력" summary="캐릭터 한 명이 담긴 PNG" defaultOpen>
      <div role="group" aria-label="레이어 분리 입력" tabIndex={-1} ref={inputBox}><fieldset className="dwpose-workflow" disabled={locked}><legend className="generator-visually-hidden">레이어 분리 입력</legend>
        <ReferenceImageInput label="원본 PNG 한 장 (필수) · RGB/RGBA · 최대 3MB" accept="image/png" maxBytes={3000000} source={file} disabled={locked} onChange={setFile} onCheckingChange={setChecking} onErrorChange={setImageError} onPreviewErrorChange={setPreviewError}/>

        <p>1024×1024에서 몸과 머리를 각각 {defaultSteps/2}스텝씩 총 {defaultSteps}스텝으로 분리합니다. 깊이는 768 해상도에서 별도로 추정합니다.</p>
        <HistoryTagInput value={historyTag} onChange={setHistoryTag}/>
        <SeedInput value={seed} onChange={setSeed} max={2147483647} error={seedValid ? "" : "0부터 2,147,483,647까지의 정수로 입력하세요."}/>
        <label><input type="checkbox" checked={randomize} onChange={event=>setRandomize(event.target.checked)}/> 접수 후 다음 작업에 랜덤 시드 사용</label>
        <ActionButton variant={pending ? undefined : "primary"} buttonRef={reviewButton} reasons={reasons} onClick={review}>생성 요청 검토</ActionButton>
      </fieldset></div>
    </GeneratorSectionCard>
    {pending && <section className="generator-request-review" ref={reviewBox} tabIndex={-1} aria-label="생성 요청 확인"><h2>생성 요청 확인</h2>

      <p>{pending.name} · {pending.size} · 총 {pending.payload.steps}스텝 · 시드 {pending.payload.seed} · 태그 {pending.payload.history_tag || "없음"}</p>
      <p>원본과 설정을 로컬 작업 이력에 저장합니다. 캐릭터 PSD, 깊이 PSD와 재합성 PNG를 생성합니다.</p>
      <GpuQueueSummary/>
      <GenerationReviewActions busy={busy} disabledReason={reasons.filter(Boolean).join(" ")} onConfirm={submit} onCancel={()=>{setPending(null);requestAnimationFrame(()=>reviewButton.current?.focus());}}/>
    </section>}
    {notice && <p role="status">{notice}</p>}{error && <p role="alert">{error}</p>}
    {validGenerationJobId(job) && <LayerResult key={job} id={job}/>}
  </>;
}
