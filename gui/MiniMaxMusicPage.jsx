import {MUSIC_GENERATION_ACTION, MUSIC_PREPARATION_ACTION, buildMusicReviewPayload, readSavedMusicInput} from "./minimaxMusicReview.mjs";
import React,{useEffect,useRef,useState} from "react";
import SegmentedControl from "./SegmentedControl.jsx";
import PromptWordCount from "./PromptWordCount.jsx";
import {captionMode,captionFields,formatCaption,parseCaption,sectionTags,insertSection,tagError} from "./minimaxMusicCaption.mjs";
import ActionButton from "./ActionButton.jsx";
import ActiveGeneratorProgress from "./ActiveGeneratorProgress.jsx";
import AudioHistoryPage,{audioHistoryUrl} from "./AudioHistoryPage.jsx";
import GeneratorPageIdentity from "./GeneratorPageIdentity.jsx";
import GeneratorUsage from "./GeneratorUsage.jsx";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import ModelReadiness from "./ModelReadiness.jsx";
import MusicExamples from "./MusicExamples.jsx";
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
const defaults={prompt:"",lyrics:"",seed:42,min_duration_seconds:0,duration_seconds:360,loop_request:false,separate_mr:false,tag:""};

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
  const [mode,setMode]=useState(captionMode.structured);
  const [parts,setParts]=useState({global:"",vocal:"",arrangement:""});
  const lyricsRef=useRef(null);
  const structured=mode===captionMode.structured;
  const caption=structured ? formatCaption(parts) : form.prompt;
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
        if (!response.ok) throw Error("저장된 생성 입력을 확인할 수 없습니다.");
        const savedMusicInput = readSavedMusicInput(record, restore);
        if (!active) return;
        const restoredCaptionParts = parseCaption(savedMusicInput.prompt);
        if (restoredCaptionParts) setParts(restoredCaptionParts);
        setMode(restoredCaptionParts ? captionMode.structured : captionMode.free);
        setForm({...defaults, ...savedMusicInput, prompt: restoredCaptionParts ? "" : savedMusicInput.prompt});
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
    ...(structured ? Object.fromEntries(captionFields.map(({key,label})=>[key,parts[key].trim()?"":label+" 항목을 작성하세요."])) :
      {prompt:caption.trim()?"":"음악 설명을 입력하세요."}),
    length:caption.length>4000?"제목을 포함한 음악 설명을 4,000자 이내로 줄이세요.":"",
    lyrics:tagError(form.lyrics),
    minimum:form.min_duration_seconds!=="" && minimum>=0 && minimum<=maximum?"":"최소 시간은 0초 이상, 최대 시간 이하로 입력하세요.",
    maximum:maximum>=5 && maximum<=360?"":"최대 시간은 5~360초로 입력하세요.",
    seed:audioSeedValid(form.seed)?"":"시드는 0~4,294,967,295 사이의 정수로 입력하세요."
  };
  const reasons=[...Object.values(problems),!ready && "모델 준비 상태를 확인하고 준비를 완료하세요."].filter(Boolean);
  function addSection(tag){
    const field=lyricsRef.current;
    const next=insertSection(form.lyrics,field.selectionEnd,tag);
    if(next.text.length>20000){setError("구간 태그를 추가하려면 가사를 20,000자 이내로 줄이세요.");return;}
    edit("lyrics",next.text);
    field.focus();
    requestAnimationFrame(()=>field.setSelectionRange(next.cursor,next.cursor));
  }
  function closeReview(){
    setReview(null);
    requestAnimationFrame(()=>{const target=origin.current; (target?.isConnected && !target.disabled ? target : prompt.current)?.focus();});
  }
  async function preview(event){
    event.preventDefault();
    if(locked || pending.current || reasons.length)return;
    origin.current=event.nativeEvent.submitter || prompt.current;
    pending.current=true;setBusy(true);setError("");setNotice("");
    try{
      const payload = buildMusicReviewPayload(form, caption);
      const response=await fetch(inputPath,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload),signal:AbortSignal.timeout(30000)});
      const result=await response.json();
      if(!response.ok || !result.final_prompt)throw Error(result.detail || "입력 설정을 확인하세요.");
      setReview({payload,finalPrompt:result.final_prompt});
    }catch(problem){setError(requestErrorMessage(problem));}
    finally{pending.current=false;setBusy(false);}
  }
  async function submit(){
    if(!review || pending.current || (review.payload.action===MUSIC_GENERATION_ACTION && !ready))return;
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
        origin.current=event.currentTarget;setError("");setReview({payload:{action:MUSIC_PREPARATION_ACTION}});
      }}>모델 준비 요청 검토</ActionButton>}
    </GeneratorSectionCard>
    <ActiveGeneratorProgress service={service} revision={job} resultHref={historyUrl}/>
    {job && <p role="status">접수 완료 · <a href={historyUrl(job)} target="_blank" rel="noopener">{job} 작업 상세 및 로그 (새 탭)</a></p>}
    {restoring && <p role="status">저장 입력을 불러오는 중입니다.</p>}
    {notice && <p role="status">{notice}</p>}
    <GeneratorSectionCard title="생성 입력" summary="음악 설명과 길이" defaultOpen>
      <fieldset className="audio-examples-controls" disabled={locked}>
        <legend className="generator-visually-hidden">필드·도시 기본곡</legend>
        <MusicExamples minimax apply={request=>{
          const restored=parseCaption(request.prompt);
          if(restored)setParts(restored);
          setMode(restored?captionMode.structured:captionMode.free);
          setForm(current=>({...current,...request,prompt:restored?current.prompt:request.prompt}));
          setError("");setNotice("");
        }}/>
      </fieldset>
      <form onSubmit={preview}><fieldset disabled={locked}>
        <SegmentedControl label="음악 설명 방식" value={mode} options={[
          {value:captionMode.structured,label:"구조화 입력"},{value:captionMode.free,label:"자유 입력"}
        ]} onChange={value=>{setMode(value);setNotice("");setError("");}}/>
        <p>선택한 방식의 설명만 전송합니다. 전환해도 두 초안은 이 화면에 남습니다.</p>
        {structured ? <>
          <p>세 항목을 모두 작성하세요. 연주곡이라면 보컬과 주선율에 무보컬임을 명시하세요.</p>
          {captionFields.map(({key,heading,label,hint,rows=3},index)=><React.Fragment key={key}>
            <label>{label} · {heading}
              <small>{hint}</small>
              <textarea ref={index===0?prompt:undefined} rows={rows} required
                value={parts[key]} {...validation(key)} onChange={event=>{
                  setParts({...parts,[key]:event.target.value});setError("");setNotice("");
                }}/>
            </label>
            {fieldError(key)}
          </React.Fragment>)}
        </> : <>
          <label>음악 설명 (필수)<textarea ref={prompt} rows={7} required maxLength={4000} value={form.prompt} {...validation("prompt")} onChange={e=>edit("prompt",e.target.value)}/></label>
          {fieldError("prompt")}
        </>}
        <p>{structured?"제목 포함 ":""}{caption.length.toLocaleString("ko-KR")} / 4,000자 · <PromptWordCount text={caption} label="설명"/></p>
        {fieldError("length")}
        <label>가사와 구간 태그 (선택 · 최대 20,000자)
          <small>태그는 한 줄에 하나씩, 가사는 다음 줄에 입력하세요. 비워 두면 연주곡을 요청합니다.</small>
          <textarea ref={lyricsRef} rows={7} maxLength={20000} value={form.lyrics} {...validation("lyrics")} onChange={e=>edit("lyrics",e.target.value)}/>
        </label>
        {fieldError("lyrics")}
        <div className="choice-buttons" role="group" aria-label="커서 위치에 구간 태그 삽입">
          {sectionTags.map(tag=><button key={tag} type="button" onClick={()=>addSection(tag)}>[{tag}]</button>)}
        </div>
        <p>버튼으로 커서 위치에 태그를 삽입합니다. 태그만 넣어도 연주곡 안내 문구는 자동으로 붙지 않습니다.</p>
        <p>기본값은 모델 상한인 360초입니다. 모델이 종료 신호를 보내면 그 전에 끝납니다. 최소 시간을 길게 강제하면 무음 구간이 생길 수 있습니다.</p>
        <label>최소 시간 (초 · 0이면 제한 없음)<input type="number" min="0" max={maximum} step="any" required value={form.min_duration_seconds} {...validation("minimum")} onChange={e=>edit("min_duration_seconds",e.target.value)}/></label>
        {fieldError("minimum")}
        <label>최대 시간 (5~360초)<input type="number" min="5" max="360" step="any" required value={form.duration_seconds} {...validation("maximum")} onChange={e=>edit("duration_seconds",e.target.value)}/></label>
        {fieldError("maximum")}
        <SeedInput value={form.seed} onChange={value=>edit("seed",value)} error={problems.seed} max={4294967295}/>
        <label className="sound-loop"><input type="checkbox" checked={form.loop_request} onChange={e=>edit("loop_request",e.target.checked)}/>반복 구조 요청</label>
        <label className="sound-loop"><input type="checkbox" checked={form.separate_mr} onChange={e=>edit("separate_mr",e.target.checked)}/>원곡 보존 및 MR·보컬 분리</label>
        <small>가사가 있는 곡에 권장합니다. Demucs로 분리한 뒤 원곡, MR, 보컬을 WAV와 320kbps MP3로 저장합니다.</small>
        <label>이력 태그 (선택 · 최대 80자)<input maxLength={80} value={form.tag} onChange={e=>edit("tag",e.target.value)}/></label>
        <ActionButton variant="primary" type="submit" reasons={reasons}>생성 요청 검토</ActionButton>
      </fieldset></form>
      {locked && !restoring && <p role="status">{busy?"요청을 처리하고 있습니다.":"입력을 변경하려면 아래에서 입력 수정을 선택하세요."}</p>}
    </GeneratorSectionCard>
    {error && <p role="alert">{error}</p>}
    {review && <section ref={panel} tabIndex={-1} aria-label="요청 확인">
      {review.payload.action===MUSIC_PREPARATION_ACTION ? <><h2>모델 준비 확인</h2><p>모델 파일을 다운로드하거나 갱신하고 GPU에서 로딩을 검증합니다.</p></> :
        <><h2>생성 요청 확인</h2><h3>최종 모델 입력</h3><pre className="music-caption-review">{review.finalPrompt}</pre><h3>가사와 구간 태그</h3><pre className="music-caption-review">{review.payload.lyrics || "[Instrumental]"}</pre>
        <p>{review.payload.separate_mr?"원곡·MR·분리 보컬 저장 (WAV와 MP3)":"원곡만 저장 (WAV)"}</p>
        <p>최소 {minimum}초 · 최대 {maximum}초 · 시드 {form.seed} · 반복 구조 {form.loop_request?"요청":"미요청"} {form.tag}</p></>}
      <GpuQueueSummary/>
      <GenerationReviewActions busy={busy} onCancel={closeReview} onConfirm={submit}
        disabledReason={review.payload.action===MUSIC_GENERATION_ACTION && !ready ? "입력 수정으로 돌아가 모델 준비를 완료하세요." : ""}/>
    </section>}
  </article>;
}
