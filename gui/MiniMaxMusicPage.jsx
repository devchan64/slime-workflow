import GeneratorJobControls from "./GeneratorJobControls.jsx";
import {validGenerationJobId} from "./generationJobId.mjs";
import React,{useEffect,useRef,useState} from "react";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import ModelReadiness from "./ModelReadiness.jsx";
import SeedInput from "./SeedInput.jsx";
import GenerationReviewActions from "./GenerationReviewActions.jsx";
import GpuQueueSummary from "./GpuQueueSummary.jsx";
import GeneratorHistory from "./GeneratorHistory.jsx";
import MediaJobResult from "./MediaJobResult.jsx";
import {generationReady} from "./generationReady.mjs";
import {managementCommand} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";

const service="music-minimax";
export default function MiniMaxMusicPage(){
  const [model,setModel]=useState(null),[seed,setSeed]=useState(42);
  const [duration,setDuration]=useState("30"),[review,setReview]=useState(null);
  const initialJob=new URLSearchParams(location.search).get("job");
  const [job,setJob]=useState(validGenerationJobId(initialJob) ? initialJob : ""),[revision,setRevision]=useState(0);
  const [error,setError]=useState(""),[busy,setBusy]=useState(false);
  const submitting=useRef(false),panel=useRef(null);
  useEffect(()=>{document.title="MiniMax Music 3 음악 생성";},[]);
  useEffect(()=>{if(review)panel.current?.focus();},[review]);
  const ready=generationReady(model);
  function preview(event){
    event.preventDefault();
    const data=new FormData(event.currentTarget);
    const prompt=data.get("prompt").trim(),lyrics=data.get("lyrics").trim();
    if(!prompt){setError("음악 설명을 입력하세요.");return;}
    setError("");
    setReview({action:"generate",prompt,...(lyrics ? {lyrics} : {}),
      duration_seconds:Number(duration),min_duration_seconds:Number(data.get("minimum")),
      seed:Number(seed),loop_request:data.has("loop"),tag:data.get("tag").trim()});
  }
  async function submit(){
    if(!review || submitting.current || (review.action==="generate" && !ready))return;
    submitting.current=true;setBusy(true);setError("");
    try{
      const result=await managementCommand(service,review.action,review);
      if(!result?.id)throw Error("작업 ID를 받지 못했습니다.");
      setJob(result.id);setRevision(n=>n+1);
    }catch(problem){setError(requestErrorMessage(problem)+" · 재시도 전에 이력을 확인하세요.");}
    finally{submitting.current=false;setBusy(false);setReview(null);}
  }
  return <article className="audio-generator-page generator-page-common audio-standalone minimax-music-page">
    <nav><a href="/management/assistant/">헤르메스 대화</a></nav>
    <h1>MiniMax Music 3 음악 생성</h1>
    <GeneratorSectionCard title="사용설명" summary="연주곡과 보컬곡 입력 방법">
      <p>악기와 분위기를 설명하세요. 가사를 비우면 연주곡을 요청합니다. 최소 시간은 조기 종료를 제한하며 0이면 제한하지 않습니다. 반복 구조는 자연스러운 연결을 보장하지 않습니다.</p>
      <p>모델 준비 작업이 끝나면 상태를 다시 확인하세요. 생성 요청을 검토한 뒤 확인하면 GPU 대기열에 추가됩니다.</p>
    </GeneratorSectionCard>
    <GeneratorSectionCard title="모델 준비" summary={ready?"준비 완료":model?"준비 필요":"상태 확인"} defaultOpen>
      <ModelReadiness service={service} onStatus={setModel}/>
      {model?.can_prepare && !ready && <button disabled={!!review || busy} onClick={()=>{setError("");setReview({action:"prepare"});}}>모델 준비 요청 검토</button>}
    </GeneratorSectionCard>
    <GeneratorSectionCard title="생성 입력" summary="음악 설명과 길이" defaultOpen>
      <form onSubmit={preview}><fieldset disabled={!!review || busy}>
        <label>음악 설명<textarea name="prompt" required maxLength={4000} placeholder="예시 · 잔잔한 피아노와 플루트가 어우러지는 마을 배경음악"/></label>
        <label>가사와 구간 태그 (선택)<textarea name="lyrics" maxLength={20000} placeholder="연주곡을 요청하려면 비워 두세요."/></label>
        <label>최소 시간 (초)<input type="number" name="minimum" min="0" max={duration} step="any" required defaultValue="0"/></label>
        <label>최대 시간 (5~120초)<input type="number" min="5" max="120" step="any" required value={duration} onChange={e=>setDuration(e.target.value)}/></label>
        <SeedInput value={seed} onChange={setSeed} max={4294967295}/>
        <label className="sound-loop"><input type="checkbox" name="loop"/>반복 구조 요청</label>
        <label>이력 태그 (선택)<input name="tag" maxLength={80}/></label>
        <button data-variant="primary" type="submit">생성 요청 검토</button>
      </fieldset></form>
    </GeneratorSectionCard>
    {review && <section ref={panel} tabIndex={-1} aria-label="요청 확인">
      {review.action==="prepare" ? <><h2>모델 준비 확인</h2><p>모델 파일을 다운로드하거나 갱신하고 GPU에서 로딩을 검증합니다.</p></> :
        <><h2>생성 요청 확인</h2><p>{review.prompt}</p><pre>{review.lyrics || "연주곡 요청"}</pre>
        <p>최소 {review.min_duration_seconds}초 · 최대 {review.duration_seconds}초 · 시드 {review.seed} · 반복 구조 {review.loop_request?"요청":"미요청"} {review.tag}</p></>}
      <GpuQueueSummary/>
      <GenerationReviewActions busy={busy} onCancel={()=>setReview(null)} onConfirm={submit}
        disabledReason={review.action==="generate" && !ready ? "입력 수정으로 돌아가 모델 준비를 완료하세요." : ""}/>
    </section>}
    {error && <p role="alert">{error}</p>}
    {job && <p role="status">선택한 작업 · {job}</p>}
    <GeneratorHistory key={revision} service={service} card allowPriority toggleResult resultFirst resultId={job}
      openResult={setJob} onCloseResult={()=>setJob("")} onSelectedDeleted={()=>setJob("")}
      renderResult={id=><React.Fragment key={id}>
        <MediaJobResult service={service} kind="audio" id={id} inGenerator/>
        <GeneratorJobControls service={service} id={id} showActions={false}/>
      </React.Fragment>}/>
  </article>;
}
