import VaceHistoryPage,{vaceHistoryUrl} from "./VaceHistoryPage.jsx";
import {validVideoJobId} from "./videoJobId.mjs";
import {generationReady} from "./generationReady.mjs";
import GenerationReviewActions from "./GenerationReviewActions.jsx";
import ReviewPrompt from "./ReviewPrompt.jsx";
import {restoreLostFocus,visibleFocusTarget} from "./restoreLostFocus.mjs";
import GpuHandoffStatus from "./GpuHandoffStatus.jsx";
import useGpuHandoff from "./useGpuHandoff.js";
import ActionButton from "./ActionButton.jsx";
import {videoFrameLimit} from "./videoFrameLimit.mjs";
import ReferenceImageInput from "./ReferenceImageInput.jsx";
import VaceVideoInput from "./VaceVideoInput.jsx";
import PromptWordCount from "./PromptWordCount.jsx";
import SeedInput from "./SeedInput.jsx";
import {referencePng,videoData} from "./videoInputs.js";
import React,{useEffect,useId,useRef,useState} from "react";
import {managementCommand,untilAborted} from "./managementCommand.js";
import GeneratorHistory from "./GeneratorHistory.jsx";
import DownloadProgress from "./DownloadProgress.jsx";
import GeneratorJobControls from "./GeneratorJobControls.jsx";
import HistoryCleanup from "./HistoryCleanup.jsx";
import GpuQueueSummary from "./GpuQueueSummary.jsx";
import MediaJobResult from "./MediaJobResult.jsx";
import GeneratorPageIdentity from "./GeneratorPageIdentity.jsx";
import GeneratorSectionNavigation,{openGeneratorHistory} from "./GeneratorSectionNavigation.jsx";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import GeneratorUsage from "./GeneratorUsage.jsx";
import ActiveGeneratorProgress from "./ActiveGeneratorProgress.jsx";
import ModelReadiness from "./ModelReadiness.jsx";
import JobIdentifier from "./JobIdentifier.jsx";
import {requestErrorMessage} from "./requestError.mjs";
import {generationProposalScope,readGenerationProposal,vaceProposalInputs} from "./generationProposal.mjs";

const service="wan22-vace";
const videoFields={pose:["pose_video"],video_edit:["edit_video","edit_mask"],video_condition:["edit_video"]};
const supportedModes=new Set(["pose","reference","first_frame","text","video_edit","video_condition"]);
const labels={pose_video:"DWPose MP4",edit_video:"원본 MP4",edit_mask:"마스크 MP4"};
const numericSettings=[["frames","출력 프레임",5,129,4],["steps","스텝",2,100,1],["flow_shift","Flow shift",0.1,20,"any"],["guidance_scale","CFG",1,10,"any"],["reference_strength","조건 강도",0.1,2,"any"]];
function SavedVaceInputs({id}){
  const [state,setState]=useState({id,loading:true}),[revision,retry]=useState(0);
  const resultRef=useRef(null),restoreFocus=useRef(false);
  useEffect(()=>{
    if(!restoreFocus.current || state.id!==id || state.loading)return;
    restoreFocus.current=false;
    requestAnimationFrame(()=>{if(document.activeElement===document.body && resultRef.current?.isConnected)resultRef.current.focus();});
  },[state,id]);
  useEffect(()=>{
    const controller=new AbortController();let active=true,timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setState({id,loading:true});
    (async()=>{try{
      const response=await fetch('/management/assistant/vace-input/'+encodeURIComponent(id)+'/request',{cache:'no-store',signal:controller.signal});
      if(!response.ok)throw new Error('저장 입력을 불러오지 못했습니다.');
      const data=await response.json();if(data.id!==id || !data.request || !Array.isArray(data.attachments))throw new Error('저장 입력이 선택한 작업과 일치하지 않습니다.');
      if(!controller.signal.aborted)setState({id,data});
    }catch(error){if(active && (timedOut || !controller.signal.aborted))setState({id,error:timedOut?'저장 입력 조회 시간이 초과됐습니다.':error.message});}finally{clearTimeout(timeout);}})();
    return ()=>{active=false;clearTimeout(timeout);controller.abort();};
  },[id,revision]);
  if(state.id!==id || state.loading)return <p role="status">저장 입력을 불러오는 중입니다.</p>;
  if(state.error)return <div ref={resultRef} tabIndex={-1} role="alert">{state.error} <button type="button" onClick={()=>{restoreFocus.current=true;retry(value=>value+1);}}>입력 정보 다시 조회</button></div>;
  const {request,attachments}=state.data;
  return <section ref={resultRef} tabIndex={-1} className="history-action-detail" aria-label="저장된 생성 입력"><strong>저장된 생성 입력</strong><p>{request.frames}프레임 · {request.steps}스텝 · 시드 {request.seed} · 첨부 {attachments.length ? attachments.map(key=>labels[key] || (key==='reference'?'참조 이미지':key)).join(', ') : '없음'}</p><details><summary>저장된 입력 상세</summary><pre>{JSON.stringify(request,null,2)}</pre></details></section>;
}
export default function VacePage(props={}){
  if(!props.embedded && new URLSearchParams(location.search).has('job'))return <VaceHistoryPage/>;
  return <VacePageContent {...props}/>;
}

function VacePageContent({embedded=false,session:embeddedSession=""}={}){
  const frameErrorId=useId();
  const inputLockId=useId();
  const historyLockId=useId();
  const frameLimitErrorId=useId();
  const settingErrorId=useId();
  const session=embeddedSession || new URLSearchParams(location.search).get("session") || "";
  const [template,setTemplate]=useState(null),[values,setValues]=useState(null),[templateRevision,retryTemplate]=useState(0);
  const templateRetryRef=useRef(null),templateRetryFocus=useRef(false);
  const [files,setFiles]=useState({}),[model,setModel]=useState(null),[fileErrors,setFileErrors]=useState({});
  const inputRef=useRef({values,files});inputRef.current={values,files};
  const imageSelectionRevision=useRef(0),imageChecking=useRef(false);
  const [imageCheckPending,setImageCheckPending]=useState(false);
  const [videoInfo,setVideoInfo]=useState({}),[checking,setChecking]=useState({}),[imageError,setImageError]=useState(false),[previewError,setPreviewError]=useState(false),[imageReset,setImageReset]=useState(0);
  const videoSequences=useRef({}),formRef=useRef(null),reviewRef=useRef(null),resultRef=useRef(null),historyRef=useRef(null),sending=useRef(false),nonLoraSettings=useRef(null);
  const videoControllers=useRef({});
  const reviewRequest=useRef(null),reviewOrigin=useRef(null);
  useEffect(()=>()=>{Object.values(videoControllers.current).forEach(controller=>controller.abort());for(const key of Object.keys(videoSequences.current))videoSequences.current[key]++;const request=reviewRequest.current;reviewRequest.current=null;request?.abort();},[]);
  const [busy,setBusy]=useState(false),[pending,setPending]=useState(null),[modelError,setModelError]=useState("");
  const reviewEpoch=useRef(0),interactionRef=useRef({busy,pending});interactionRef.current={busy,pending};
  useEffect(()=>{if(!pending)return;const origin=reviewOrigin.current;reviewOrigin.current=null;if(document.activeElement===document.body || document.activeElement===origin)reviewRef.current?.focus();},[pending]);
  const [error,setError]=useState("");
  useEffect(()=>{if(busy || pending || !error || !reviewOrigin.current)return;const origin=reviewOrigin.current;reviewOrigin.current=null;const frame=requestAnimationFrame(()=>restoreLostFocus(document,visibleFocusTarget(origin)));return ()=>cancelAnimationFrame(frame);},[busy,pending,error]);
  const [templateError,setTemplateError]=useState("");
  const [job,setJob]=useState(embedded ? "" : new URLSearchParams(location.search).get("job") || "");
  const [sourceJob,setSourceJob]=useState("");
  useEffect(()=>{
    let active=true,timedOut=false;
    const controller=new AbortController();
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    async function load(){
      setTemplateError("");
      try{
        const response=await fetch("/management/assistant/vace-template",{signal:controller.signal});
        if(!response.ok)throw new Error("생성 입력 템플릿 조회 실패");
        const spec=await response.json();
        if(!spec || !spec.defaults || typeof spec.defaults!=="object" || Array.isArray(spec.defaults) ||
          !Array.isArray(spec.modes) || !spec.modes.length || spec.modes.some(mode=>!mode || typeof mode.id!=="string" || typeof mode.label!=="string" || typeof mode.help!=="string") ||
          !spec.modes.some(mode=>mode.id===spec.defaults.mode) || !Number.isFinite(spec.maximum_seed) ||
          ![spec.defaults.frames,spec.defaults.steps,spec.defaults.seed,spec.defaults.flow_shift,spec.defaults.guidance_scale,spec.defaults.reference_strength].every(Number.isFinite))
          throw new Error("생성 입력 설정 형식을 확인할 수 없습니다.");
        clearTimeout(timeout);
        let initial={...spec.defaults,prompt:"",negative_prompt:""};
        if(!embedded){
          try{
            const scope=generationProposalScope(location.search,session,'video');
            if(scope){initial=vaceProposalInputs(initial,await readGenerationProposal(managementCommand,scope,{signal:controller.signal}));if(active)setNotice('대화 제안 입력을 불러왔습니다. 필요한 첨부와 설정을 확인하세요.');}
          }catch(problem){if(active)setError('대화 제안을 불러오지 못했습니다 · '+requestErrorMessage(problem));}
        }
        if(active){setTemplate(spec);setValues(old=>old ?? initial);}
      }catch(problem){if(active)setTemplateError(timedOut ? "생성 입력 조회 시간이 초과됐습니다." : requestErrorMessage(problem));}
      finally{clearTimeout(timeout);}
    }
    load();return ()=>{active=false;clearTimeout(timeout);controller.abort();};
  },[templateRevision]);
  useEffect(()=>{
    if(!templateRetryFocus.current || (!template && !templateError))return;
    templateRetryFocus.current=false;
    requestAnimationFrame(()=>{if(document.activeElement===document.body)(template ? formRef.current : templateRetryRef.current)?.focus();});
  },[template,templateError]);
  const [historyRevision,refreshHistory]=useState(0);
  const [notice,setNotice]=useState("");
  const handoff=useGpuHandoff(session,service,setJob,setError);
  async function readHistoryInput(id,options){const record=await readJob(id,options);const prefix="/management/assistant/vace-input/"+encodeURIComponent(id)+"/",preview={...record.request};for(const key of record.attachments){if(key==="reference")preview.images=[prefix+key];else preview[key]=prefix+key;}return {...record,request:preview};}
  const restoreStarted=useRef(false);
  useEffect(()=>{if(embedded || !template || !values || restoreStarted.current)return;const id=new URLSearchParams(location.search).get('restore');if(!id)return;restoreStarted.current=true;const url=new URL(location.href);url.searchParams.delete('restore');history.replaceState(history.state,'',url);if(!validVideoJobId(id)){setError('저장 입력의 작업 ID를 확인할 수 없습니다.');return;}const controller=new AbortController();readJob(id,{signal:controller.signal}).then(record=>{if(!controller.signal.aborted)restore(record.request,record);}).catch(problem=>{if(!controller.signal.aborted)setError(problem.message || '저장 입력을 복원할 수 없습니다.');});return ()=>controller.abort();},[embedded,Boolean(template && values)]);
  async function readJob(id,{signal}={}){
    const inputAtStart=inputRef.current,selectionAtStart=JSON.stringify(videoSequences.current),imageAtStart=imageSelectionRevision.current,checkingAtStart=imageChecking.current || Object.keys(videoControllers.current).length>0,reviewAtStart=reviewEpoch.current,focusAtStart=document.activeElement;
    const prefix="/management/assistant/vace-input/"+encodeURIComponent(id)+"/";
    const controller=new AbortController();let timedOut=false;
    const cancel=()=>controller.abort();if(signal?.aborted)controller.abort();else signal?.addEventListener('abort',cancel,{once:true});
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    try{
    const response=await untilAborted(fetch(prefix+"request",{cache:"no-store",signal:controller.signal}),controller.signal);
    if(!response.ok)throw new Error("저장된 입력 사본을 확인할 수 없습니다.");
    const record=await untilAborted(response.json(),controller.signal);
    const saved=record?.request;
    if(record?.id!==id || !saved || typeof saved.prompt!=="string" || typeof saved.negative_prompt!=="string" ||
      !supportedModes.has(saved.mode) || (template && !template.modes.some(mode=>mode.id===saved.mode)) ||
      ![saved.frames,saved.steps,saved.seed,saved.flow_shift,saved.guidance_scale,saved.reference_strength].every(Number.isFinite) ||
      !Array.isArray(record.attachments) || record.attachments.some(key=>!["reference","pose_video","edit_video","edit_mask"].includes(key)) || new Set(record.attachments).size!==record.attachments.length)
      throw new Error("저장된 VACE 입력 형식을 확인할 수 없습니다.");
    const restored={};
    for(const key of record.attachments){
      const attachment=await untilAborted(fetch(prefix+key,{cache:"no-store",signal:controller.signal}),controller.signal);
      if(!attachment.ok)throw new Error("첨부 사본을 읽을 수 없습니다.");
      const blob=await untilAborted(attachment.blob(),controller.signal);
      restored[key]=new File([blob],key+(key==="reference"?".png":".mp4"),{type:blob.type});
    }
    const entries=await untilAborted(Promise.all(Object.entries(restored).filter(([key])=>key!=="reference").map(async ([key,file])=>[key,await inspectVideo(file,controller.signal)])),controller.signal);
    return {...record,files:restored,videoInfo:Object.fromEntries(entries),inputAtStart,selectionAtStart,imageAtStart,checkingAtStart,reviewAtStart,focusAtStart};
    }catch(problem){if(timedOut)throw new Error("저장 입력 조회 시간이 초과됐습니다. 다시 확인하세요.");throw problem;}
    finally{clearTimeout(timeout);signal?.removeEventListener('abort',cancel);controller.abort();}
  }
  function restore(input,record){
    const {images,pose_video,edit_video,edit_mask,...request}=input;
    if(record.reviewAtStart!==reviewEpoch.current || interactionRef.current.busy || interactionRef.current.pending)throw new Error("조회 중 생성 폼에서 다른 작업이 진행되어 이력 입력을 적용하지 않았습니다.");
    if(record.checkingAtStart || imageChecking.current || Object.keys(videoControllers.current).length || record.inputAtStart.values!==inputRef.current.values || record.inputAtStart.files!==inputRef.current.files || record.selectionAtStart!==JSON.stringify(videoSequences.current) || record.imageAtStart!==imageSelectionRevision.current)throw new Error("첨부 확인 중이거나 조회 중 입력이 변경되어 적용하지 않았습니다. 확인 후 다시 시도하세요.");
    for(const key of Object.keys(videoSequences.current))videoSequences.current[key]++;
    Object.values(videoControllers.current).forEach(controller=>controller.abort());videoControllers.current={};
    nonLoraSettings.current=null;
    setChecking({});setValues({...request});setFiles(record.files);setImageReset(value=>value+1);setVideoInfo(record.videoInfo);setFileErrors({});setJob(record.id);setSourceJob(record.id);setPending(null);
    setNotice(record.id+" 입력을 복원했습니다.");
    const card=formRef.current?.closest('details');if(card)card.open=true;
    requestAnimationFrame(()=>{const form=formRef.current;if(record.reviewAtStart===reviewEpoch.current && !interactionRef.current.busy && !interactionRef.current.pending && (document.activeElement===document.body || document.activeElement===record.focusAtStart) && form?.isConnected){form.focus();form.scrollIntoView({block:'start'});}});
  }
  function cleaned(message){setJob("");setNotice(message);refreshHistory(n=>n+1);}
  function field(key,value){setValues(old=>({...old,[key]:value}));}
  const lightningActive=["lightning","fighting_lightning"].includes(values?.lora_mode);
  function selectLora(mode){
    const nextLightning=["lightning","fighting_lightning"].includes(mode);
    let overrides={};
    if(nextLightning && !lightningActive){
      nonLoraSettings.current={steps:values.steps,flow_shift:values.flow_shift,guidance_scale:values.guidance_scale};
      overrides={steps:4,flow_shift:5,guidance_scale:1};
    }else if(lightningActive && !nextLightning){
      overrides=nonLoraSettings.current ?? {};
      nonLoraSettings.current=null;
    }
    setValues(old=>({...old,lora_mode:mode,...overrides}));
  }
  async function inspectVideo(file,signal){
    const response=await untilAborted(fetch("/management/assistant/fun-video-info",{method:"POST",body:file,signal}),signal);
    const info=await untilAborted(response.json(),signal);
    if(!response.ok || !info || !Number.isInteger(info.maximum_frames) || info.maximum_frames<5 || typeof info.summary!=="string")throw new Error(typeof info?.summary==="string" && info.summary ? info.summary : "영상을 확인할 수 없습니다.");
    return info;
  }
  async function selectVideo(key,file){
    if(!file)return;
    const sequence=(videoSequences.current[key] || 0)+1;videoSequences.current[key]=sequence;
    videoControllers.current[key]?.abort();delete videoControllers.current[key];
    const problem=file.type!=="video/mp4" ? "MP4 파일을 선택하세요." : file.size>32*1024*1024 ? "MP4당 최대 크기는 32MiB입니다." : "";
    if(problem){setFileErrors(current=>({...current,[key]:problem}));setChecking(current=>({...current,[key]:false}));return;}
    setFileErrors(current=>({...current,[key]:""}));setChecking(current=>({...current,[key]:true}));
    const controller=new AbortController();videoControllers.current[key]=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    try{
      const info=await inspectVideo(file,controller.signal);
      if(videoSequences.current[key]===sequence){setFiles(current=>({...current,[key]:file}));setVideoInfo(current=>({...current,[key]:info}));}
    }catch(error){if(videoSequences.current[key]===sequence)setFileErrors(current=>({...current,[key]:timedOut ? "영상 정보 조회 시간이 초과됐습니다. 다시 선택하세요." : requestErrorMessage(error)}));}
    finally{clearTimeout(timeout);if(videoSequences.current[key]===sequence){delete videoControllers.current[key];setChecking(current=>({...current,[key]:false}));}}
  }
  const attachments=videoFields[values?.mode] || [];
  const checkingVideo=attachments.some(key=>checking[key]);
  const videoFailure=attachments.some(key=>fileErrors[key]);
  const inputSummary=[template?.modes.find(mode=>mode.id===values?.mode)?.label || "설정 확인",values?.mode!=="text" && imageCheckPending && "이미지 확인 중",values?.mode!=="text" && imageError && "이미지 확인 실패",values?.mode!=="text" && previewError && "이미지 미리보기 실패",checkingVideo && "영상 확인 중",videoFailure && "영상 확인 실패"].filter(Boolean).join(" · ");
  const missingVideoInfo=attachments.some(key=>files[key] && !videoInfo[key]);
  const frameLimit=videoFrameLimit(attachments,videoInfo);
  const frameValue=values?.frames;
  const invalidFrameValue=frameValue==="" || !Number.isInteger(Number(frameValue)) || Number(frameValue)<5 || Number(frameValue)>129 || (Number(frameValue)-5)%4!==0;
  const invalidFrames=frameLimit!==null && Number(values.frames)>frameLimit;
  const seedValue=values?.seed;
  const invalidSeed=seedValue==="" || seedValue==null || !Number.isInteger(Number(seedValue)) || Number(seedValue)<0 || Number(seedValue)>template?.maximum_seed;
  const fightingStrength=values?.fighting_strength ?? 1;
  const invalidFightingStrength=["fighting","fighting_lightning"].includes(values?.lora_mode) && (fightingStrength==="" || !Number.isFinite(Number(fightingStrength)) || Number(fightingStrength)<=0 || Number(fightingStrength)>2);
  const invalidSettings=Object.fromEntries(numericSettings.slice(1).map(([key,,min,max,step])=>{
    const value=values?.[key],number=Number(value);
    return [key,value==="" || value==null || !Number.isFinite(number) || number<min || number>max || (step===1 && !Number.isInteger(number))];
  }));
  async function review(event){
    event.preventDefault();
    if(reviewRequest.current || interactionRef.current.busy || interactionRef.current.pending)return;
    if(values.mode!=="text" && imageChecking.current){event.preventDefault();setError("이미지 확인이 끝난 뒤 생성 요청을 검토하세요.");return;}
    if(attachments.some(key=>videoControllers.current[key])){event.preventDefault();setError("영상 정보 확인이 끝난 뒤 생성 요청을 검토하세요.");return;}
    reviewEpoch.current++;
    const controller=new AbortController();let timedOut=false;reviewRequest.current=controller;reviewOrigin.current=document.activeElement;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setBusy(true);setError("");
    try{
      const request={...values,action:"generate",width:832,height:480,images:[]};
      if (["fighting","fighting_lightning"].includes(values.lora_mode)) request.fighting_strength=values.fighting_strength ?? 1; else delete request.fighting_strength;
      if(values.mode!=="text")request.images.push(await untilAborted(referencePng(files.reference),controller.signal));
      for(const key of attachments)request[key]=await untilAborted(videoData(files[key]),controller.signal);
      await untilAborted(handoff.preview(request,{signal:controller.signal}),controller.signal);
      if(reviewRequest.current===controller && !controller.signal.aborted)setPending(request);
    }catch(problem){if(reviewRequest.current===controller && (!controller.signal.aborted || timedOut)){handoff.clearReview();setError(timedOut ? "생성 요청 검토 시간이 초과됐습니다. 다시 시도하세요." : requestErrorMessage(problem));}}
    finally{clearTimeout(timeout);if(reviewRequest.current===controller){reviewRequest.current=null;setBusy(false);}}
  }
  async function submit(){
    if(!pending || sending.current || !generationReady(model))return;
    sending.current=true;
    setBusy(true);setError("");setPending(null);
    try{
      if(handoff.review){await handoff.approve(pending);setNotice("확인한 GPU 양도 요청을 접수했습니다.");return;}
      const result=await managementCommand(service,"generate",pending);
      if(!result.id)throw new Error("접수 ID를 확인할 수 없습니다.");
      setJob(result.id);
    }catch(problem){setError(requestErrorMessage(problem)+" · 재접수 전에 생성 이력을 확인하세요.");}
    finally{handoff.clearReview();sending.current=false;setBusy(false);}
  }
  const modelService=values?.model_profile === "q8-gguf-resident-v1" ? "wan22-vace-q8" : service;
  return <article className={"vace-page generator-page-common"+(embedded ? "" : " vace-standalone")}><GeneratorPageIdentity service={service} embedded={embedded} session={session} changelogCard/>
    <GeneratorUsage generator="wan22-vace"/>{embedded ? <GeneratorSectionNavigation inputRef={formRef} historyRef={historyRef} resultRef={resultRef} inputReady={Boolean(values)} resultReady={Boolean(job)} openOnNavigate/> : <nav className="generator-section-navigation" aria-label="생성기 페이지 이동"><span aria-current="page">생성기 입력폼</span><a href={vaceHistoryUrl(session)} target="_blank" rel="noopener">생성기 생성이력 (새 탭)</a>{validVideoJobId(job) && <a href={vaceHistoryUrl(session,job)} target="_blank" rel="noopener">작업 이력 보기</a>}</nav>}
    <GeneratorSectionCard title="모델 준비" summary={modelError ? "상태 조회 실패" : !model ? "상태 확인 중" : (model.generation_ready ?? model.ready) ? "준비 완료" : "준비 필요"}>
      <ModelReadiness session={session} service={modelService} onStatus={setModel} onError={setModelError}/>
      {embedded && (model?.generation_ready ?? model?.ready) && !["queued","running","failed","cancelled","unknown"].includes(model?.preparation_status) ? <details><summary>모델 다운로드 이력</summary><DownloadProgress service={modelService}/></details> : <DownloadProgress service={modelService}/>}
    </GeneratorSectionCard>
    <ActiveGeneratorProgress service={service} revision={historyRevision+":"+job} onOpenResult={id=>embedded ? openGeneratorHistory(historyRef,id,setJob) : window.open(vaceHistoryUrl(session,id),"_blank","noopener")}/>
    {error && <p role="alert">{error}</p>}
    {templateError && <p role="alert">{templateError}</p>}
    {!template && !templateError && <p role="status">생성 입력을 불러오는 중입니다.</p>}
    {!template && templateError && <button ref={templateRetryRef} type="button" onClick={()=>{templateRetryFocus.current=true;retryTemplate(value=>value+1);}}>생성 입력 다시 불러오기</button>}
    {handoff.id && <GpuHandoffStatus session={session} id={handoff.id} service={service} status={handoff.status} onUpdate={handoff.update} onClose={handoff.close}/>}
    {template && values && <GeneratorSectionCard title="생성 입력" summary={inputSummary} defaultOpen className="vace-input-card"><form ref={formRef} tabIndex={-1} aria-label="생성 입력" onSubmit={review}><fieldset disabled={busy || !!pending || Boolean(handoff.id)} aria-describedby={busy || pending || handoff.id ? inputLockId : undefined}><legend className="generator-visually-hidden">생성 입력</legend>
      {sourceJob && <div><p>불러온 원본 작업</p><JobIdentifier id={sourceJob} compact/></div>}
      <div className="vace-input-group"><h2>입력 자료</h2><p className="vace-group-help">생성 방식과 필요한 참조 자료를 선택하세요.</p>
      <label>생성 모드<select value={values.mode} onChange={e=>field("mode",e.target.value)}>{template.modes.map(m=><option key={m.id} value={m.id}>{m.label}</option>)}</select></label>
      {embedded ? <details><summary>선택한 생성 모드 안내</summary><p style={{whiteSpace:"pre-line"}}>{template.modes.find(m=>m.id===values.mode)?.help.replaceAll("**","")}</p></details> : <p style={{whiteSpace:"pre-line"}}>{template.modes.find(m=>m.id===values.mode)?.help.replaceAll("**","")}</p>}
      {Object.entries({reference:values.mode==="first_frame"?"첫 프레임 이미지":"참조 이미지",...labels}).map(([key,label])=>{
        const visible=key==="reference"?values.mode!=="text":attachments.includes(key);
        return <div key={key} hidden={!visible}>{key==="reference" ? <ReferenceImageInput resetErrorKey={imageReset} onPreviewErrorChange={setPreviewError} onErrorChange={setImageError} disabled={busy || !!pending || Boolean(handoff.id) || !visible} label={label} source={files[key]} onSelectionStart={()=>{imageSelectionRevision.current++;}} onCheckingChange={value=>{imageChecking.current=value;setImageCheckPending(value);}} onChange={file=>setFiles(current=>({...current,[key]:file}))}/> : <VaceVideoInput label={label} visible={visible} file={files[key]} checking={checking[key]} info={videoInfo[key]} error={fileErrors[key]} historyRevision={historyRevision} onSelect={file=>selectVideo(key,file)}/>}</div>;
      })}
      </div><div className="vace-input-group"><h2>장면 지시</h2><p className="vace-group-help">인물·동작·카메라를 설명하세요.</p>
      {["prompt","negative_prompt"].map(key=>{
        return <React.Fragment key={key}><label>{key==="prompt"?"장면·동작 프롬프트":"부정 프롬프트 (선택)"}<textarea maxLength={8000} required={key==="prompt"} value={values[key]} onChange={e=>field(key,e.target.value)}/></label><PromptWordCount text={values[key]} final/></React.Fragment>;
      })}
      </div><div className="vace-input-group"><h2>생성 설정</h2><p className="vace-group-help">출력 길이와 생성 값을 확인하세요.</p><div className="vace-settings-grid">
      <label>모델<select value={values.model_profile || "official-bf16-resident-v1"} onChange={e=>{setModel(null);field("model_profile",e.target.value);}}><option value="official-bf16-resident-v1">공식 BF16</option><option value="q8-gguf-resident-v1">Q8_0 GGUF · 실험</option></select></label>
      {values.model_profile==="q8-gguf-resident-v1" && <p>Q8 전문가 파일 준비 및 실제 ROCm 실행 검증이 필요합니다. <a href={"/management/frame/model-management/?"+new URLSearchParams({model:"wan22-vace-q8",...(session?{session}:{})})}>Q8 모델 준비</a></p>}
      <label>LoRA<select value={values.lora_mode || "none"} onChange={e=>selectLora(e.target.value)}><option value="none">사용 안 함</option><option value="fighting">격투만 · 실험</option><option value="lightning">Lightning만 · 실험</option><option value="fighting_lightning">격투 + Lightning · 실험</option></select></label>
      {["fighting","fighting_lightning"].includes(values.lora_mode) && <div><label>격투 LoRA 강도<input type="number" min="0" max="2" step="any" required aria-invalid={invalidFightingStrength || undefined} aria-describedby={invalidFightingStrength ? `${settingErrorId}-fighting` : undefined} value={fightingStrength} onChange={e=>field("fighting_strength",e.target.value===""?"":Number(e.target.value))}/></label>{invalidFightingStrength && <small className="vace-field-error" id={`${settingErrorId}-fighting`}>0보다 크고 2 이하로 입력하세요.</small>}</div>}
      {numericSettings.map(([key,label,min,max,step])=>
        <div key={key}><label>{label}<input type="number" required min={min} max={key==="frames" && frameLimit!==null ? Math.min(max,frameLimit) : max} step={step} readOnly={lightningActive && ((key==="steps" && values.steps===4) || (key==="flow_shift" && values.flow_shift===5))} aria-invalid={(key==="frames" ? invalidFrameValue || invalidFrames : invalidSettings[key]) || undefined} aria-describedby={key==="frames" ? [invalidFrameValue && frameErrorId,invalidFrames && frameLimitErrorId].filter(Boolean).join(" ") || undefined : invalidSettings[key] ? `${settingErrorId}-${key}` : undefined} value={values[key]} onChange={e=>field(key,e.target.value===""?"":Number(e.target.value))}/></label>{key==="frames" && invalidFrameValue && <small className="vace-field-error" id={frameErrorId}>5~129 사이에서 4프레임 간격으로 입력하세요. 예: 5, 9, 13.</small>}{invalidSettings[key] && <small className="vace-field-error" id={`${settingErrorId}-${key}`}>{min}~{max}{step===1 ? "의 정수" : " 사이"}로 입력하세요.</small>}</div>)}
      </div>{frameLimit!==null && <p>입력에 사용할 수 있는 최대 출력 길이 {frameLimit}프레임 <button type="button" onClick={()=>field("frames",frameLimit)}>최대 프레임 적용</button></p>}
      {invalidFrames && <p id={frameLimitErrorId} role="alert">출력 프레임이 입력 영상보다 깁니다. {frameLimit}프레임 이하로 줄이세요.</p>}
      {values.lora_mode==="fighting" && <p>격투 LoRA는 High 전문가에 적용합니다. Lightning 없이 일반 스텝·CFG·shift를 사용하며 동작 품질은 검수해야 합니다. <a href={"/management/frame/model-management/?"+new URLSearchParams({model:"wan22-fighting-lora",...(session?{session}:{})})}>격투 LoRA 준비</a></p>}
      {lightningActive && <p>Lightning은 High·Low 전문가에 적용합니다. {values.lora_mode==="fighting_lightning" && "격투 LoRA는 High 전문가에 적용합니다. "}4스텝·shift 5를 사용합니다. CFG 1이 기본이며 더 높은 CFG는 실험 설정입니다. 동작 품질은 검수해야 합니다. {values.lora_mode==="fighting_lightning" && <><a href={"/management/frame/model-management/?"+new URLSearchParams({model:"wan22-fighting-lora",...(session?{session}:{})})}>격투 LoRA 준비</a> · </>}<a href={"/management/frame/model-management/?"+new URLSearchParams({model:"wan22-vace-lightning",...(session?{session}:{})})}>Lightning 준비</a></p>}
      <p>832×480 · 16fps · {invalidFrameValue || invalidFrames ? "예상 길이 계산 불가" : `${(Number(values.frames)/16).toFixed(2)}초`} · VACE-Fun A14B BF16 · Euler/FlowMatch</p>
      <SeedInput value={values.seed} max={template.maximum_seed} error={invalidSeed ? `0~${template.maximum_seed}의 정수로 입력하세요.` : ""} onChange={value=>field("seed",value===""?"":Number(value))}/>
      </div><ActionButton variant="primary" type="submit" reasons={[
        !generationReady(model) && "모델 준비 상태를 확인하세요.",
        invalidFrameValue && "출력 프레임의 입력 범위를 확인하세요.",
        Object.values(invalidSettings).some(Boolean) && "생성 설정의 입력 범위를 확인하세요.",
        invalidSeed && "시드의 입력 범위를 확인하세요.",
        invalidFightingStrength && "격투 LoRA 강도는 0보다 크고 2 이하여야 합니다.",
        lightningActive && (values.steps!==4 || values.flow_shift!==5) && "Lightning에는 4스텝·shift 5가 필요합니다.",
        !values.prompt.trim() && "프롬프트를 입력하세요.",
        values.mode!=="text" && imageCheckPending && "선택한 이미지 확인이 끝날 때까지 기다리세요.",
        values.mode!=="text" && !files.reference && (values.mode==="first_frame" ? "첫 프레임 이미지를 선택하세요." : "참조 이미지를 선택하세요."),
        attachments.some(key=>!files[key]) && "필수 영상을 선택하세요.",
        checkingVideo && "영상 정보를 확인하고 있습니다.",
        missingVideoInfo && "영상 정보를 확인하세요.",
        invalidFrames && "출력 프레임 수를 입력 영상에 맞게 조정하세요."
      ]}>생성 요청 검토</ActionButton>
    </fieldset>{(busy || pending || handoff.id) && <p id={inputLockId} role="status">{busy ? "요청을 처리하고 있습니다. 잠시 기다려 주세요." : pending ? "입력을 수정하려면 생성 요청 검토에서 입력 수정을 선택하세요." : "GPU 양도 요청 상태를 확인하거나 닫은 뒤 입력할 수 있습니다."}</p>}</form></GeneratorSectionCard>}
    {pending && <section ref={reviewRef} tabIndex={-1} className="fun-request-review" aria-label="생성 요청 확인"><h2>생성 요청 확인</h2><GpuQueueSummary/>
      <p>{template.modes.find(mode=>mode.id===pending.mode)?.label || pending.mode} · {pending.frames}프레임 · 16fps · {(pending.frames/16).toFixed(2)}초 · {pending.steps}스텝 · 시드 {pending.seed}</p>
      <p>Flow shift {pending.flow_shift} · CFG {pending.guidance_scale} · 조건 강도 {pending.reference_strength}</p>
      <p>모델 · {pending.model_profile === "q8-gguf-resident-v1" ? "Q8_0 GGUF · 실험" : "공식 BF16"}{["fighting","fighting_lightning"].includes(pending.lora_mode) ? ` · 격투 LoRA 강도 ${pending.fighting_strength ?? 1}` : ""}</p>
      <p>LoRA · {pending.lora_mode === "fighting_lightning" ? "격투 + Lightning" : pending.lora_mode === "lightning" ? "Lightning만" : pending.lora_mode === "fighting" ? "격투만" : "사용 안 함"}</p>
      {pending.mode!=="text" && <p>{pending.mode==="first_frame" ? "첫 프레임 이미지" : "참조 이미지"} · {files.reference?.name || "선택됨"}</p>}
      {attachments.map(key=><p key={key}>{labels[key]} · {files[key]?.name || "선택됨"} · {videoInfo[key]?.summary || "영상 정보 확인 불가"}</p>)}{pending.mode==="video_edit" && <p>마스크의 편집·보존 영역은 접수 시 추가 검증합니다.</p>}
      <ReviewPrompt label="장면·동작 프롬프트" text={pending.prompt}/><ReviewPrompt label="부정 프롬프트" text={pending.negative_prompt}/>
      {handoff.review && <p>동의하면 진행 중인 헤르메스 대화가 끝난 뒤 Qwen 3.8을 해제하고 영상을 생성합니다. 작업이 끝나면 Qwen 3.8을 다시 GPU에 적재합니다.</p>}
      <GenerationReviewActions busy={busy} onCancel={()=>{const restore=reviewRef.current?.contains(document.activeElement);setPending(null);handoff.clearReview();if(restore)requestAnimationFrame(()=>restoreLostFocus(document,visibleFocusTarget(formRef.current?.querySelector("textarea"))));}} onConfirm={submit} confirmLabel={handoff.review ? "해제·생성·재적재에 동의" : undefined} disabledReason={!generationReady(model) ? "모델 준비 상태를 확인하고 필요한 준비를 완료하세요." : ""}/></section>}
    {(embedded) && <><fieldset className="vace-history-card" ref={historyRef} disabled={busy || !!pending} aria-label="생성 이력" aria-describedby={busy || pending ? historyLockId : undefined}><GeneratorHistory card allowPriority toggleResult onSelectedDeleted={(id,message)=>{if(sourceJob===id)setSourceJob("");if(job===id) cleaned(message); else setNotice(message);}} key={historyRevision} service={service} readJobWithSignal={readHistoryInput} openResult={setJob} resultId={job} onCloseResult={()=>setJob("")} restore={restore} footer={<HistoryCleanup allowSelected={false} service={service} onDeleted={cleaned}/>} renderResult={id=><section ref={resultRef} tabIndex={-1} aria-label="선택한 VACE 작업 결과"><SavedVaceInputs key={id} id={id}/><MediaJobResult key={id} service={service} id={id} hideProgress>
      {(record,reload)=>record && <GeneratorJobControls showActions={false} service={service} id={id} state={record.status} refresh={reload}/>}
    </MediaJobResult></section>}/></fieldset>
    {(busy || pending) && <p id={historyLockId} role="status">{busy ? "요청 처리 후 이력을 사용할 수 있습니다." : "생성 요청 검토를 마치거나 취소하면 이력을 사용할 수 있습니다."}</p>}
    </>}
    {notice && <p role="status">{notice}</p>}
  </article>;
}
