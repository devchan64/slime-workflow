import React,{useEffect,useRef,useState} from "react";
import ActionButton from "./ActionButton.jsx";
import ActiveGeneratorProgress from "./ActiveGeneratorProgress.jsx";
import AudioHistoryPage,{audioHistoryUrl} from "./AudioHistoryPage.jsx";
import GeneratorPageIdentity from "./GeneratorPageIdentity.jsx";
import GeneratorUsage from "./GeneratorUsage.jsx";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import ModelReadiness from "./ModelReadiness.jsx";
import SeedInput from "./SeedInput.jsx";
import GenerationReviewActions from "./GenerationReviewActions.jsx";
import GpuQueueSummary from "./GpuQueueSummary.jsx";
import {generationReady} from "./generationReady.mjs";
import {validGenerationJobId} from "./generationJobId.mjs";
import {audioSeedValid} from "./audioInputIssues.mjs";
import {managementCommand} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";

const service="music-minimax";
const inputPath="/management/assistant/minimax-music-input";
const defaults={prompt:"",lyrics:"",seed:42,min_duration_seconds:0,duration_seconds:30,loop_request:false,tag:""};

export default function MiniMaxMusicPage(){
  const query=new URLSearchParams(location.search);
  if(query.has("job"))return <AudioHistoryPage service={service}/>;
  return <MusicForm session={query.get("session") || ""} restore={query.get("restore")}/>;
}

function MusicForm({session,restore}){
  const [form,setForm]=useState(defaults),[model,setModel]=useState(null);
  const [review,setReview]=useState(null),[busy,setBusy]=useState(false);
  const [error,setError]=useState(""),[notice,setNotice]=useState(""),[job,setJob]=useState("");
  const [restoring,setRestoring]=useState(restore!==null);
  const panel=useRef(null),origin=useRef(null),prompt=useRef(null),pending=useRef(false);
  const ready=generationReady(model);
  const locked=busy || restoring || !!review;
  const edit=(key,value)=>{setForm(current=>({...current,[key]:value}));setError("");setNotice("");};
  const historyUrl=id=>audioHistoryUrl(service,session,id);
  useEffect(()=>{
    if(restore===null)return;
    const controller=new AbortController();
    let active=true;
    const timer=setTimeout(()=>controller.abort(),30000);
    (async()=>{
      try{
        if(!validGenerationJobId(restore))throw Error("작업 ID를 확인하세요.");
        const response=await fetch(inputPath+"/"+restore,{signal:controller.signal,cache:"no-store"});
        const record=await response.json();
        if(!response.ok || record.id!==restore || typeof record.request?.prompt!=="string")
          throw Error("저장된 생성 입력을 확인할 수 없습니다.");
        if(!active)return;
        setForm({...defaults,...record.request});
        setNotice("저장 입력을 불러왔습니다. 설정을 확인한 뒤 생성 요청을 검토하세요.");
        const url=new URL(location.href);
        url.searchParams.delete("restore");
        history.replaceState(history.state,"",url);
      }catch(problem){
        if(active)setError(requestErrorMessage(problem)+" 생성 이력에서 입력을 다시 선택하세요.");
      }finally{
        clearTimeout(timer);
        if(active){setRestoring(false);requestAnimationFrame(()=>prompt.current?.focus());}
      }
    })();
    return ()=>{active=false;clearTimeout(timer);controller.abort();};
  },[restore]);
  useEffect(()=>{if(review)panel.current?.focus();},[review]);
  const maximum=Number(form.duration_seconds),minimum=Number(form.min_duration_seconds);
  const problems={
    prompt:form.prompt.trim()?"":"음악 설명을 입력하세요.",
    minimum:form.min_duration_seconds!=="" && minimum>=0 && minimum<=maximum?"":"최소 시간은 0초 이상, 최대 시간 이하로 입력하세요.",
    maximum:maximum>=5 && maximum<=120?"":"최대 시간은 5~120초로 입력하세요.",
    seed:audioSeedValid(form.seed)?"":"시드는 0~4,294,967,295 사이의 정수로 입력하세요."
  };
  const reasons=[...Object.values(problems),!ready && "모델 준비 상태를 확인하고 준비를 완료하세요."].filter(Boolean);
  function closeReview(){
    setReview(null);
    requestAnimationFrame(()=>{const target=origin.current; (target?.isConnected && !target.disabled ? target : prompt.current)?.focus();});
  }
  async function preview(event){
    event.preventDefault();
    if(locked || pending.current || reasons.length)return;
    origin.current=event.nativeEvent.submitter || prompt.current;
    pending.current=true;setBusy(true);setError("");setNotice("");
    const payload={...form,action:"generate",seed:Number(form.seed),duration_seconds:maximum,min_duration_seconds:minimum};
    if(!payload.lyrics.trim())delete payload.lyrics;
    try{
      const response=await fetch(inputPath,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload),signal:AbortSignal.timeout(30000)});
      const result=await response.json();
      if(!response.ok || !result.final_prompt)throw Error(result.detail || "입력 설정을 확인하세요.");
      setReview({payload,finalPrompt:result.final_prompt});
    }catch(problem){setError(requestErrorMessage(problem));}
    finally{pending.current=false;setBusy(false);}
  }
  async function submit(){
    if(!review || pending.current || (review.payload.action==="generate" && !ready))return;
    pending.current=true;setBusy(true);setError("");setNotice("");
    try{
      const result=await managementCommand(service,review.payload.action,review.payload);
      if(!validGenerationJobId(result?.id))throw Error("작업 ID를 확인할 수 없습니다.");
      setJob(result.id);
    }catch(problem){setError(requestErrorMessage(problem)+" · 재시도 전에 이력을 확인하세요.");}
    finally{pending.current=false;setBusy(false);closeReview();}
  }
  const fieldError=key=>problems[key] && <small id={key+"-error"}>{problems[key]}</small>;
  const validation=key=>problems[key]?{"aria-invalid":true,"aria-describedby":key+"-error"}:{};
  return <article className="audio-generator-page generator-page-common audio-standalone">
    <GeneratorPageIdentity service={service} session={session} withNavigation changelogCard/>
    <GeneratorUsage generator={service}/>
    <nav className="generator-section-navigation" aria-label="생성기 페이지 이동">
      <span aria-current="page">생성기 입력폼</span>
      <a href={historyUrl()} target="_blank" rel="noopener">생성기 생성이력 (새 탭)</a>
    </nav>
    <GeneratorSectionCard title="모델 준비" summary={ready?"준비 완료":model?"준비 필요":"상태 확인"} defaultOpen>
      <ModelReadiness session={session} service={service} onStatus={setModel}/>
      {model?.can_prepare && !ready && <ActionButton disabled={locked} onClick={event=>{
        origin.current=event.currentTarget;setError("");setReview({payload:{action:"prepare"}});
      }}>모델 준비 요청 검토</ActionButton>}
    </GeneratorSectionCard>
    <ActiveGeneratorProgress service={service} revision={job} resultHref={historyUrl}/>
    {job && <p role="status">접수 완료 · <a href={historyUrl(job)} target="_blank" rel="noopener">{job} 작업 상세 및 로그 (새 탭)</a></p>}
    {restoring && <p role="status">저장 입력을 불러오는 중입니다.</p>}
    {notice && <p role="status">{notice}</p>}
    <GeneratorSectionCard title="생성 입력" summary="음악 설명과 길이" defaultOpen>
      <form onSubmit={preview}><fieldset disabled={locked}>
        <label>음악 설명 (필수 · 최대 4,000자)<textarea ref={prompt} required maxLength={4000} value={form.prompt} {...validation("prompt")} onChange={e=>edit("prompt",e.target.value)}/></label>
        {fieldError("prompt")}
        <label>가사와 구간 태그 (선택 · 최대 20,000자)<textarea maxLength={20000} placeholder="비워 두면 연주곡을 요청합니다." value={form.lyrics} onChange={e=>edit("lyrics",e.target.value)}/></label>
        <label>최소 시간 (초 · 0이면 제한 없음)<input type="number" min="0" max={maximum} step="any" required value={form.min_duration_seconds} {...validation("minimum")} onChange={e=>edit("min_duration_seconds",e.target.value)}/></label>
        {fieldError("minimum")}
        <label>최대 시간 (5~120초)<input type="number" min="5" max="120" step="any" required value={form.duration_seconds} {...validation("maximum")} onChange={e=>edit("duration_seconds",e.target.value)}/></label>
        {fieldError("maximum")}
        <SeedInput value={form.seed} onChange={value=>edit("seed",value)} error={problems.seed} max={4294967295}/>
        <label className="sound-loop"><input type="checkbox" checked={form.loop_request} onChange={e=>edit("loop_request",e.target.checked)}/>반복 구조 요청</label>
        <label>이력 태그 (선택 · 최대 80자)<input maxLength={80} value={form.tag} onChange={e=>edit("tag",e.target.value)}/></label>
        <ActionButton variant="primary" type="submit" reasons={reasons}>생성 요청 검토</ActionButton>
      </fieldset></form>
      {locked && !restoring && <p role="status">{busy?"요청을 처리하고 있습니다.":"입력을 변경하려면 아래에서 입력 수정을 선택하세요."}</p>}
    </GeneratorSectionCard>
    {error && <p role="alert">{error}</p>}
    {review && <section ref={panel} tabIndex={-1} aria-label="요청 확인">
      {review.payload.action==="prepare" ? <><h2>모델 준비 확인</h2><p>모델 파일을 다운로드하거나 갱신하고 GPU에서 로딩을 검증합니다.</p></> :
        <><h2>생성 요청 확인</h2><h3>최종 모델 입력</h3><p>{review.finalPrompt}</p><pre>{review.payload.lyrics || "연주곡 요청"}</pre>
        <p>최소 {minimum}초 · 최대 {maximum}초 · 시드 {form.seed} · 반복 구조 {form.loop_request?"요청":"미요청"} {form.tag}</p></>}
      <GpuQueueSummary/>
      <GenerationReviewActions busy={busy} onCancel={closeReview} onConfirm={submit}
        disabledReason={review.payload.action==="generate" && !ready ? "입력 수정으로 돌아가 모델 준비를 완료하세요." : ""}/>
    </section>}
  </article>;
}
