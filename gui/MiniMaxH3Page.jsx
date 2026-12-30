import MiniMaxArtReferences from "./MiniMaxArtReferences.jsx";
import {describeArtReference, inspectArtReference} from "./minimaxArtReference.mjs";
import {readLocalImageBase64} from "./readLocalImage.mjs";
import { minimumArtFrames, validVideoReferenceCount, usesFirstFrame, usesLastFrame, generationQuery, generationView, motionAdapter, policyFailure, proposalKind, videoFrameMode, videoProposalMode } from './generationProposalIds.mjs';
import { receiptState } from './proposalReceiptStatus.mjs';
import {managementRequestPaths} from './managementPaths.mjs';
import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import RatioField from "./RatioField.jsx";
import HistoryTagInput from "./HistoryTagInput.jsx";
import useMiniMaxSteps from "./useMiniMaxSteps.js";
import {splitMinimaxPrompt,combineMinimaxPrompt,addMinimaxFrameAlignment} from "./minimaxPromptFields.mjs";
import MiniMaxVideoHistoryPage,{miniMaxVideoHistoryUrl} from "./MiniMaxVideoHistoryPage.jsx";
import {GeneratorPageNavigation} from "./GeneratorPageNavigation.jsx";
import React,{useEffect,useId,useRef,useState} from "react";
import {generationProposalScope,readGenerationProposal} from "./generationProposal.mjs";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {useMinimaxReportReceipt,MinimaxReportStatus} from "./useMinimaxReportReceipt.jsx";
import {validVideoJobId} from "./videoJobId.mjs";
import {referencePng} from "./videoInputs.js";
import {generationReady} from "./generationReady.mjs";
import ReferenceImageInput from "./ReferenceImageInput.jsx";
import GeneratorPageIdentity from "./GeneratorPageIdentity.jsx";
import GeneratorUsage from "./GeneratorUsage.jsx";
import {restoreLostFocus,visibleFocusTarget} from "./restoreLostFocus.mjs";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import ModelReadiness from "./ModelReadiness.jsx";
import ActiveGeneratorProgress from "./ActiveGeneratorProgress.jsx";
import MiniMaxVideoHistory from "./MiniMaxVideoHistory.jsx";
import GpuQueueSummary from "./GpuQueueSummary.jsx";
import GenerationReviewActions from "./GenerationReviewActions.jsx";
import ReviewPrompt from "./ReviewPrompt.jsx";
import ActionButton from "./ActionButton.jsx";
import GeneratorSectionNavigation,{openGeneratorHistory} from "./GeneratorSectionNavigation.jsx";
import SeedInput from "./SeedInput.jsx";
import PromptWordCount from "./PromptWordCount.jsx";

const service=managementServiceIds.minimaxH3I2v;
const motionLoraNames={none:"사용 안 함",combat_base_v2:"Combat Base V2"};
export default function MiniMaxH3Page(props={}){
  const query=new URLSearchParams(location.search);
  if(!props.embedded && (query.has(generationQuery.job) || query.get(generationQuery.view)===generationView.history))return <MiniMaxVideoHistoryPage service={managementServiceIds.minimaxH3I2v}/>;
  return <MiniMaxH3PageContent {...props}/>;
}

function MiniMaxH3PageContent({embedded=false,session:embeddedSession=""}={}) {
  const {steps,turbo,setSteps,changeTurboMode,restoreSteps}=useMiniMaxSteps(4);
  const stepHelpId=useId();
  const inputLockId=useId();
  const session=embeddedSession || new URLSearchParams(location.search).get("session") || "";
  const [proposalScope,setProposalScope]=useState(null);
  const hasProposal=new URLSearchParams(location.search).has("proposal_job");
  const receipt=useMinimaxReportReceipt(proposalScope,service);
  const [policy,setPolicy]=useState(null);
  const [policyRevision,setPolicyRevision]=useState(0);
  useEffect(()=>{
    let active=true,timedOut=false;const controller=new AbortController();
    const timer=setTimeout(()=>{timedOut=true;controller.abort();},30000);setPolicy(null);
    (async()=>{try{
      const response=await untilAborted(fetch(managementRequestPaths.minimaxPolicy,{cache:"no-store",signal:controller.signal}),controller.signal);
      if(!response.ok)throw new Error("정책 조회 실패");
      const value=await untilAborted(response.json(),controller.signal);
      if(active)setPolicy(typeof value?.minimax_preferred==="boolean" ? value.minimax_preferred : "unknown");
    }catch{if(active)setPolicy(timedOut ? policyFailure.timeout : "unknown");}finally{clearTimeout(timer);}})();
    return ()=>{active=false;clearTimeout(timer);controller.abort();};
  },[policyRevision]);
  const [resolution,setResolution]=useState("1344x768");
  const [historyTag,setHistoryTag]=useState("");
  const [width,height]=resolution.split("x").map(Number);
  const [mode,setMode]=useState(videoFrameMode.first),[frames,setFrames]=useState(124),[lastFile,setLastFile]=useState(null),[lastChecking,setLastChecking]=useState(false),[lastError,setLastError]=useState(false);
  const [motionLora,setMotionLora]=useState(motionAdapter.none),[motionWeight,setMotionWeight]=useState(0.45);
  const [promptFields,setPromptFields]=useState({scene:"",sound:"",music:"",trigger:false,raw:false}),[seed,setSeed]=useState(42),[file,setFile]=useState(null),[model,setModel]=useState(null),[modelError,setModelError]=useState("");
  const [artFiles,setArtFiles]=useState([]);
  const [artChecks,setArtChecks]=useState({});
  const artChecking=Object.values(artChecks).some(Boolean);
  const usingArt=mode===videoFrameMode.artReference;
  const modelService=usingArt ? managementServiceIds.minimaxH3Ref2va : service;
  const prompt=usingArt ? promptFields.scene.trim() : combineMinimaxPrompt(promptFields);
  function changeVideoMode(nextMode){
    if((nextMode===videoFrameMode.artReference)!==usingArt){
      setModel(null);
      setModelError("");
    }
    if(nextMode===videoFrameMode.artReference && frames<minimumArtFrames)setFrames(minimumArtFrames);
    setMode(nextMode);
  }
  const setPrompt=value=>setPromptFields(splitMinimaxPrompt(value));
  const [pending,setPending]=useState(null),[busy,setBusy]=useState(false),[checking,setChecking]=useState(false),[imageError,setImageError]=useState(false),[previewError,setPreviewError]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState(""),[job,setJob]=useState(new URLSearchParams(location.search).get(generationQuery.job) || ""),[revision,setRevision]=useState(0);
  const formRef=useRef(null),inputRef=useRef(null),historyRef=useRef(null),resultRef=useRef(null),reviewRef=useRef(null),reviewOrigin=useRef(null),sending=useRef(false),reviewRequest=useRef(null),imageVersion=useRef(0),promptEdited=useRef(false),current=useRef(null);
  current.current={artChecking,artFiles,prompt,seed,file,lastFile,mode,frames,steps,turbo,motionLora,motionWeight,pending,busy,checking,lastChecking,resolution,historyTag};
  useEffect(()=>()=>{reviewRequest.current?.abort();reviewRequest.current=null;},[]);
  useEffect(()=>{if(!pending)return;const origin=reviewOrigin.current;reviewOrigin.current=null;if(document.activeElement===document.body || document.activeElement===origin)reviewRef.current?.focus();},[pending]);
  useEffect(()=>{if(busy || pending || !error || !reviewOrigin.current)return;const origin=reviewOrigin.current;reviewOrigin.current=null;const frame=requestAnimationFrame(()=>restoreLostFocus(document,visibleFocusTarget(origin)));return ()=>cancelAnimationFrame(frame);},[busy,pending,error]);
  useEffect(()=>{let active=true;(async()=>{try{const scope=generationProposalScope(location.search,session,proposalKind.video);if(!scope)return;const proposal=await readGenerationProposal(managementCommand,scope);if(proposal.service!==service || proposal.mode!==videoProposalMode.firstFrame || !proposal.prompt.trim())throw new Error('MiniMax 영상 제안을 확인할 수 없습니다.');if(active){setProposalScope(scope);if(!promptEdited.current)setPromptFields(old=>old.scene ? old : splitMinimaxPrompt(proposal.prompt));}}catch(e){if(active)setError(e.message || '대화 제안을 확인할 수 없습니다.');}})();return ()=>{active=false;};},[session]);
  useEffect(()=>{if(receipt.state===receiptState.accepted && receipt.job)setJob(receipt.job);},[receipt.state,receipt.job]);
  const finalPrompt=usingArt ? prompt : addMinimaxFrameAlignment(prompt,mode,frames);
  const invalidSeed=!Number.isInteger(seed) || seed<0 || seed>2147483647;
  const invalidSteps=!Number.isInteger(steps) || steps<2 || steps>51 || (turbo && ![4,5,7,8,9].includes(steps));
  const invalidMotion=!usingArt && motionLora!==motionAdapter.none && (typeof motionWeight!=="number" || !Number.isFinite(motionWeight) || motionWeight<=0 || motionWeight>1);
  const reasons=[
    usingArt && hasProposal && "대화 제안은 첫 프레임 모드에서만 접수할 수 있습니다.",
    usingArt && !artFiles.length && "참조 원화를 한 장 이상 선택하세요.",
    usingArt && turbo && model?.turbo_ready===false && "Ref2VA Turbo 파일을 준비하거나 Turbo를 해제하세요.",
    artChecking && "원화 확인이 끝날 때까지 기다리세요.",
    finalPrompt.length>8000 && "최종 프롬프트는 8000자 이하여야 합니다.",invalidMotion && "동작 LoRA 강도는 0 초과 1 이하로 입력하세요.",invalidSteps && (turbo ? "Turbo 사용 시 4, 5, 7, 8 또는 9스텝을 선택하세요." : "스텝은 2~51의 정수를 입력하세요."),hasProposal && (!proposalScope || receipt.state!==receiptState.editing) && "대화 접수 상태를 확인하세요.",!generationReady(model) && "모델 준비 상태를 확인하세요.",(checking || lastChecking) && "이미지 확인이 끝날 때까지 기다리세요.",(usesFirstFrame(mode) && !file) && "첫 프레임 이미지를 선택하세요.",(usesLastFrame(mode) && !lastFile) && "마지막 프레임 이미지를 선택하세요.",(usesLastFrame(mode) && lastError) && "마지막 이미지를 확인하세요.",!promptFields.scene.trim() && "동작 프롬프트를 입력하세요.",invalidSeed && "시드는 0~2147483647의 정수여야 합니다."];
  useEffect(()=>{if(embedded)return;const id=new URLSearchParams(location.search).get(generationQuery.restore);if(!id)return;const cleanUrl=new URL(location.href);cleanUrl.searchParams.delete(generationQuery.restore);history.replaceState(history.state,'',cleanUrl);if(!validVideoJobId(id)){setError('저장 입력의 작업 ID를 확인할 수 없습니다.');return;}const controller=new AbortController();(async()=>{try{const record=await readSavedInput(id,true,{signal:controller.signal});if(!controller.signal.aborted)restoreSavedInput(record.request,record);}catch(problem){if(!controller.signal.aborted)setError(problem.message || '저장 입력을 복원할 수 없습니다.');}})();return ()=>controller.abort();},[embedded]);
  async function review(event){
    event.preventDefault();if(busy || pending || reviewRequest.current || reasons.some(Boolean))return;
    const controller=new AbortController(),version=imageVersion.current;reviewOrigin.current=document.activeElement;reviewRequest.current=controller;let timedOut=false;
    const timer=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setBusy(true);setError("");
    try{
      const images=[];
      if(mode===videoFrameMode.artReference){
        for(const original of artFiles){
          images.push(await readLocalImageBase64(original,{signal:controller.signal}));
        }
      }
      if(usesFirstFrame(mode))images.push(await untilAborted(referencePng(file,width,height),controller.signal));
      if(usesLastFrame(mode))images.push(await untilAborted(referencePng(lastFile,width,height),controller.signal));
      if(reviewRequest.current!==controller || controller.signal.aborted)return;
      const now=current.current;
      if(now.artChecking || (mode===videoFrameMode.artReference && now.artFiles!==artFiles) || now.historyTag!==historyTag || now.resolution!==resolution || now.prompt!==prompt || now.seed!==seed || now.file!==file || now.lastFile!==lastFile || now.mode!==mode || now.frames!==frames || now.steps!==steps || now.turbo!==turbo || now.motionLora!==motionLora || now.motionWeight!==motionWeight || now.checking || now.lastChecking || imageVersion.current!==version)throw new Error("이미지 확인 중 입력이 바뀌었습니다. 다시 검토하세요.");
      setPending({action:managementCommandIds.generate,prompt:finalPrompt,images,width,height,frames,steps,turbo,seed,mode,history_tag:historyTag.trim(),...(mode!==videoFrameMode.artReference && motionLora!==motionAdapter.none ? {motion_lora:motionLora,motion_lora_weight:motionWeight} : {})});
    }catch(problem){if(reviewRequest.current===controller)setError(timedOut ? "이미지 확인 시간이 초과됐습니다. 다시 시도하세요." : problem.message || "이미지를 읽을 수 없습니다.");}
    finally{clearTimeout(timer);if(reviewRequest.current===controller){reviewRequest.current=null;setBusy(false);}}
  }
  useEffect(()=>{if(embedded)return;const syncJob=()=>{const id=new URLSearchParams(location.search).get(generationQuery.job);setJob(id || "");};window.addEventListener("popstate",syncJob);return ()=>window.removeEventListener("popstate",syncJob);},[embedded]);
  async function submit(){
    if(pending?.mode===videoFrameMode.artReference && pending.turbo && model?.turbo_ready===false)return;
    if(!pending || sending.current || !generationReady(model) || (hasProposal && (!proposalScope || receipt.state!==receiptState.editing)))return;
    sending.current=true;setBusy(true);setError("");setNotice("");const request=pending;
    const controller=new AbortController();let timedOut=false;
    const timer=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    try{if(proposalScope)await untilAborted(readGenerationProposal(managementCommand,proposalScope),controller.signal);const result=await untilAborted(proposalScope ? managementCommand(managementServiceIds.hermesAgent,managementCommandIds.hermesMinimaxSubmit,{session_id:proposalScope.session,proposal_job_id:proposalScope.job,request_id:receipt.id,service,request},{signal:controller.signal}) : managementCommand(service,managementCommandIds.generate,request,{signal:controller.signal}),controller.signal);const resultId=proposalScope ? (result?.state===receiptState.accepted ? result.job_id : null) : result?.id;if(!validVideoJobId(resultId))throw new Error("접수 ID를 확인할 수 없습니다.");if(proposalScope)receipt.refresh();setJob(resultId);setRevision(n=>n+1);setNotice("생성 요청을 접수했습니다. 작업 이력에서 진행 상태를 확인하세요.");}
    catch(problem){if(proposalScope)receipt.unknown();setError((timedOut ? "접수 응답 시간이 초과됐습니다." : problem.message || "접수 여부를 확인할 수 없습니다.")+" · 접수 여부가 불확실합니다. 재접수하기 전에 이력을 확인하세요.");}
    finally{const restore=reviewRef.current?.contains(document.activeElement);clearTimeout(timer);sending.current=false;setBusy(false);setPending(null);if(restore)requestAnimationFrame(()=>restoreLostFocus(document,visibleFocusTarget(formRef.current)));}
  }
  async function readSavedInput(id,forRestore=true,{signal}={}){
    const start=current.current,version=imageVersion.current,focusAtStart=document.activeElement;
    if(forRestore && (start.artChecking || start.busy || start.pending || start.checking || start.lastChecking || reviewRequest.current))throw new Error("현재 입력 확인이 끝난 뒤 다시 시도하세요.");
    const controller=new AbortController();let timedOut=false;
    const cancel=()=>controller.abort();if(signal?.aborted)controller.abort();else signal?.addEventListener('abort',cancel,{once:true});
    const timer=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    try{
      const response=await untilAborted(fetch('/management/assistant/minimax-h3-i2v-input/'+encodeURIComponent(id),{cache:'no-store',signal:controller.signal}),controller.signal);
      if(!response.ok)throw new Error('저장된 입력을 읽을 수 없습니다.');
      let record;try{record=await untilAborted(response.json(),controller.signal);}catch(problem){controller.signal.throwIfAborted();throw new Error('저장 입력 형식을 확인할 수 없습니다. 다시 조회하세요.');}
      if(record?.id!==id || !Array.isArray(record.request?.images) || record.request.images.some(image=>typeof image!=="string"))throw new Error('저장 입력이 선택한 작업과 일치하지 않습니다.');
      const request=record.request;
      if(forRestore && (request.action!==managementCommandIds.generate || typeof request.prompt!=="string" || !request.prompt.trim() || request.prompt.length>8000 || !Number.isInteger(request.seed) || request.seed<0 || request.seed>2147483647 || !((request.width===1920 && request.height===1088) || (request.width===1280 && [1024,1280].includes(request.height)) || (request.width===1024 && [768,1024].includes(request.height)) || (request.width===1344 && request.height===768) || (request.width===512 && request.height===768) || (request.width===768 && [1024,1344].includes(request.height)) || (request.width===768 && request.height===768)) || (!Number.isInteger(request.frames) || (![22,39,56,73,90,107].includes(request.frames) && (request.frames<124 || request.frames>345 || (request.frames-124)%17!==0))) || (!Number.isInteger(request.steps) || request.steps<2 || request.steps>51) || (request.turbo!==undefined && typeof request.turbo!=="boolean") || ((request.turbo ?? true) && ![4,5,7,8,9].includes(request.steps))))throw new Error('현재 화면에서 지원하지 않는 저장 설정이 있어 입력을 적용하지 않았습니다. 저장 입력 상세를 확인하세요.');
      const savedMode=request.mode ?? videoFrameMode.first;
      if(forRestore && (!validVideoReferenceCount(savedMode,request.images.length) || (savedMode===videoFrameMode.artReference && request.frames<minimumArtFrames)))throw new Error('현재 화면에서 지원하지 않는 저장 설정이 있어 입력을 적용하지 않았습니다. 저장 입력 상세를 확인하세요.');
      const restoredFiles=record.request.images.map((image,index)=>{const bytes=Uint8Array.from(atob(image),c=>c.charCodeAt(0));if(!bytes.length)throw new Error('저장된 참조 이미지를 확인할 수 없습니다.');return new File([bytes],`reference-${index+1}.png`,{type:'image/png'});});
      if(forRestore && savedMode===videoFrameMode.artReference){
        await untilAborted(Promise.all(restoredFiles.map(inspectArtReference)),controller.signal);
      }
      return {...record,restoredFiles,inputAtStart:start,version,focusAtStart};
    } catch(problem){if(timedOut)throw new Error('저장 입력 조회 시간이 초과됐습니다. 다시 시도하세요.');throw problem;} finally{clearTimeout(timer);signal?.removeEventListener('abort',cancel);}
  }
  function restoreSavedInput(request,record){
    if(request.motion_lora===motionAdapter.weaponCombat || request.weapon_combat_weight)throw new Error('Weapon Combat은 폐기되어 입력에 적용할 수 없습니다. 저장된 입력은 이력에서 확인하세요.');
    if(request.motion_lora===motionAdapter.motionRepairV2)throw new Error('이 과거 입력의 Motion Repair는 Ref2VA에서 사용합니다. 저장 입력은 이력에서 확인하세요.');
    const now=current.current,start=record.inputAtStart;
    if(now.artChecking || now.artFiles!==start.artFiles || now.historyTag!==start.historyTag || now.busy || now.pending || now.checking || now.lastChecking || reviewRequest.current || now.resolution!==start.resolution || now.prompt!==start.prompt || now.seed!==start.seed || now.file!==start.file || now.lastFile!==start.lastFile || now.mode!==start.mode || now.frames!==start.frames || now.steps!==start.steps || now.turbo!==start.turbo || now.motionLora!==start.motionLora || now.motionWeight!==start.motionWeight || imageVersion.current!==record.version)throw new Error('조회 중 입력이 바뀌어 적용하지 않았습니다. 다시 시도하세요.');
    promptEdited.current=true;setHistoryTag(request.history_tag ?? "");setResolution(request.width+"x"+request.height);
    if(request.mode===videoFrameMode.artReference){
      setArtFiles(record.restoredFiles);
      setPromptFields({scene:request.prompt,sound:"",music:"",trigger:false,raw:false});
    }else{
      setPrompt(request.prompt);
    }
    setSeed(request.seed);changeVideoMode(request.mode || videoFrameMode.first);setFrames(request.frames);restoreSteps(request.steps,request.turbo ?? true);setMotionLora(request.motion_lora || (request.weapon_combat_weight ? motionAdapter.weaponCombat : motionAdapter.none));setMotionWeight(request.motion_lora_weight ?? request.weapon_combat_weight ?? 0.45);setFile(usesFirstFrame(request.mode || videoFrameMode.first) ? record.restoredFiles[0] : null);setLastFile(request.mode===videoFrameMode.firstLast ? record.restoredFiles[1] : request.mode===videoFrameMode.last ? record.restoredFiles[0] : null);setNotice(record.id+'의 입력을 적용했습니다.');setError('');
    if(inputRef.current)inputRef.current.open=true;requestAnimationFrame(()=>{if(document.activeElement===document.body || document.activeElement===record.focusAtStart)formRef.current?.focus();});
  }
  function cancelReview(){
    const restore=reviewRef.current?.contains(document.activeElement);setPending(null);
    if(restore)requestAnimationFrame(()=>restoreLostFocus(document,visibleFocusTarget(formRef.current)));
  }
  return <article className={"media-generator-page generator-page-common"+(embedded ? "" : " media-generator-standalone")}>
    <GeneratorPageIdentity service={service} embedded={embedded} session={session} changelogCard/>
    <GeneratorUsage generator={service}/>
    {hasProposal && (proposalScope ? <MinimaxReportStatus receipt={receipt}/> : <p role="status">대화 제안을 확인하고 있습니다.</p>)}
    <button type="button" onClick={()=>setPolicyRevision(n=>n+1)}>정책 상태 새로고침</button>
    <p role="status">헤르메스 MiniMax 우선 정책: {policy===null ? "조회 중" : policy===true ? "적용 중" : policy===false ? "적용 안 함" : policy===policyFailure.timeout ? "조회 시간 초과 · 새로고침하여 다시 확인하세요" : "게이트웨이 상태 확인 불가 · 새로고침하여 다시 확인하세요"}</p>
    {!embedded ? <GeneratorPageNavigation historyHref={miniMaxVideoHistoryUrl(service,undefined,session)} locked={busy || !!pending}/> : <GeneratorSectionNavigation inputRef={formRef} historyRef={historyRef} resultRef={resultRef} resultReady={Boolean(job)} openOnNavigate/>}
    <GeneratorSectionCard title="모델 준비" summary={modelError ? "상태 조회 실패" : !model ? "상태 확인 중" : generationReady(model) ? "준비 완료" : "준비 필요"}><ModelReadiness key={modelService} session={session} service={modelService} onStatus={setModel} onError={setModelError}/></GeneratorSectionCard>
    <ActiveGeneratorProgress service={service} revision={revision+":"+job} onOpenResult={id=>{if(!embedded)window.open(miniMaxVideoHistoryUrl(service,id,session),"_blank","noopener");else openGeneratorHistory(historyRef,id,setJob);}}/>
    {error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}{!embedded && <p>생성이력은 새 탭에서 열려 현재 입력을 유지합니다. {validVideoJobId(job) && <a href={miniMaxVideoHistoryUrl(service,job,session)} target="_blank" rel="noopener">작업 이력 보기</a>}</p>}
    <div><GeneratorSectionCard title="생성 입력" summary={[checking && "이미지 확인 중",imageError && "이미지 확인 실패",previewError && "이미지 미리보기 실패"].filter(Boolean).join(" · ") || "생성 모드와 장면 지시"} defaultOpen cardRef={inputRef} className="media-generator-input-card"><form ref={formRef} tabIndex={-1} aria-label="생성 입력" onSubmit={review}><fieldset disabled={busy || !!pending} aria-describedby={busy || pending ? inputLockId : undefined}><legend className="generator-visually-hidden">생성 입력</legend>
      <section className="generator-input-group" aria-label="참조 입력"><h2>참조 입력</h2>
      <label>생성 모드<select value={mode} disabled={artChecking} onChange={e=>changeVideoMode(e.target.value)}><option value={videoFrameMode.text}>텍스트만</option><option value={videoFrameMode.first}>첫 프레임</option><option value={videoFrameMode.last}>마지막 프레임</option><option value={videoFrameMode.firstLast}>첫·마지막 프레임</option><option value={videoFrameMode.artReference} disabled={hasProposal}>고해상도 원화 참조 · Ref2VA</option></select></label>
      {usingArt && <MiniMaxArtReferences files={artFiles} setFiles={setArtFiles} setChecking={setArtChecks}
        onSelectionStart={()=>imageVersion.current++} disabled={busy || !!pending}/>}
      {usesFirstFrame(mode) && <ReferenceImageInput onPreviewErrorChange={setPreviewError} onErrorChange={setImageError} label="첫 프레임 이미지" source={file} onSelectionStart={()=>imageVersion.current++} onCheckingChange={setChecking} onChange={setFile} disabled={busy || !!pending}/>}
      {usesLastFrame(mode) && <ReferenceImageInput onErrorChange={setLastError} label="마지막 프레임 이미지" source={lastFile} onSelectionStart={()=>imageVersion.current++} onCheckingChange={setLastChecking} onChange={setLastFile} disabled={busy || !!pending}/> }
      {!usingArt && mode!==videoFrameMode.text && <p className="generator-group-help">이미지에 흰 여백을 넣어 선택한 영상 해상도에 맞춥니다.</p>}
      </section>
      <section className="generator-input-group" aria-label="장면과 동작"><h2>장면과 동작</h2>
      {[["scene","장면·동작 프롬프트",true],["sound","장면의 소리 (선택)",false],["music","배경음악 (선택)",false]].filter(([, ,required])=>!usingArt || required).map(([key,label,required])=><label key={key}>{label}<span className="auto-grow-textarea" data-value={promptFields[key]}><textarea required={required} maxLength={8000} value={promptFields[key]} onChange={e=>{promptEdited.current=true;setPromptFields(old=>({...old,[key]:e.target.value}));}}/></span></label>)}
      {usingArt ? <p className="generator-group-help">그림 번호와 역할을 적으세요. 예시 · &lt;Picture 1&gt;의 복장과 장비를 유지한 인물이 천천히 걷는다.</p> :
      <p className="generator-group-help">각 항목을 하나의 프롬프트로 결합하고, 선택한 모드에 따라 시작·종료 프레임의 시점 안내를 추가합니다. 소리 또는 음악을 제외하려면 해당 항목에 N/A를 입력하세요. 비워 둔 항목은 제외합니다.</p>}<PromptWordCount text={finalPrompt} final/>
      </section>
      <section className="generator-input-group" aria-label="생성 설정"><h2>생성 설정</h2>
      <label>출력 해상도<select value={resolution} onChange={event=>setResolution(event.target.value)}><option value="1024x1024">1024 × 1024 · 정식 지원</option><option value="1024x768">1024 × 768 · 정식 지원</option><option value="1344x768">1344 × 768 · 실험</option><option value="1280x1024">1280 × 1024 · 정식 지원</option><option value="1280x1280">1280 × 1280 · 정식 지원</option><option value="1920x1088">1920 × 1088 · 실험</option><option value="512x768">512 × 768 · 정식 지원</option><option value="768x1024">768 × 1024 · 실험</option><option value="768x1344">768 × 1344 · 실험</option><option value="768x768">768 × 768 · 정식 지원</option></select></label>
      <div className="generator-settings-grid minimax-settings-grid"><label>영상 길이<select value={frames} onChange={e=>setFrames(Number(e.target.value))}>{[22,39,56,73,90,107,...Array.from({length:14},(_,i)=>124+17*i)].filter(n=>!usingArt || n>=minimumArtFrames).map(n=><option key={n} value={n}>{n}프레임 · 약 {(n/24).toFixed(2)}초{n===22 ? " · 실험" : ""}</option>)}</select></label>
      <div className="minimax-turbo-setting"><label><input type="checkbox" checked={turbo} onChange={event=>{changeTurboMode(event.target.checked);}}/> Turbo LoRA 사용</label></div>
      <label>스텝{turbo ? <select value={steps} onChange={event=>setSteps(Number(event.target.value))}><option value={4}>4</option><option value={5}>5</option><option value={7}>7</option><option value={8}>8</option><option value={9}>9</option></select> : <input type="number" min="2" max="51" step="1" value={steps} onChange={event=>setSteps(event.target.value==="" ? "" : Number(event.target.value))} aria-invalid={invalidSteps} aria-describedby={stepHelpId}/>}</label></div><p id={stepHelpId} className="generator-group-help">{turbo ? "스텝은 Diffusers 인자값입니다. 실제 모델 평가는 이 값보다 1회 적습니다. 5·7·9는 기존 4·6·8회 평가 이력 복원용입니다." : "Turbo 미사용은 2~51의 정수를 입력합니다. 실제 성능과 품질은 검증이 필요합니다."}</p>
      {!usingArt && <><div className="generator-settings-grid minimax-motion-grid"><label>동작 LoRA<select value={motionLora} onChange={event=>setMotionLora(event.target.value)}>{Object.entries(motionLoraNames).map(([value,label])=><option value={value} key={value}>{label}</option>)}</select></label>
      {motionLora!==motionAdapter.none && <RatioField label="동작 LoRA 강도" positive value={motionWeight} invalid={invalidMotion}
        onChange={value=>{setMotionWeight(value==="" ? "" : Number(value));}}/>}</div>
      {motionLora!==motionAdapter.none && <p className="generator-group-help">동작 LoRA 적용은 실험 기능입니다. Turbo와 조합한 품질과 GPU 실행은 별도 검증이 필요합니다.</p>}
      </>}
      <HistoryTagInput value={historyTag} onChange={setHistoryTag}/>
      <SeedInput value={seed} max={2147483647} error={invalidSeed ? "0~2147483647의 정수를 입력하세요." : ""} onChange={value=>setSeed(value===""?"":Number(value))}/>
      {usingArt ? <p>원화 참조는 39~345프레임을 지원합니다. 124프레임 미만은 실험 설정입니다.</p> : <p>모델 카드의 출력 범위는 4~15초이며, 현재 Diffusers 파이프라인은 5~15초와 프레임 정렬을 적용합니다. 39·56·73·90·107프레임은 간단한 동작에 대해 자체 검증을 거쳐 승인했습니다. 22프레임은 실험 옵션입니다.</p>}<p>{width}×{height} · 24fps. 124~345프레임은 길이에 따라 GPU 메모리와 실행 시간이 더 필요합니다. 480p 생성과 동작 품질은 별도 확인이 필요합니다.</p>
      </section>
      <ActionButton variant="primary" type="submit" reasons={reasons}>생성 요청 검토</ActionButton>
    </fieldset>{(busy || pending) && <p id={inputLockId} role="status">{busy ? "요청을 처리하고 있습니다. 잠시 기다려 주세요." : "입력을 수정하려면 생성 요청 검토에서 입력 수정을 선택하세요."}</p>}</form></GeneratorSectionCard>
    {pending && <section ref={reviewRef} tabIndex={-1} className="generator-request-review" aria-label="생성 요청 확인"><h2>생성 요청 확인</h2><GpuQueueSummary/><p>영상 태그 · {pending.history_tag || "없음"}</p><p>{pending.mode===videoFrameMode.artReference
      ? <>Ref2VA · 무음{artFiles.map((file,index)=><span key={index}><br/>{describeArtReference(file,index)}</span>)}<br/></>
      : <>{pending.mode} · {[file?.name,lastFile?.name].filter(Boolean).join(" / ")} · </>}출력 {pending.width}×{pending.height} · {pending.frames}프레임 · 24fps · {pending.steps}스텝 · Turbo {pending.turbo ? "사용" : "미사용"} · 동작 LoRA {motionLoraNames[pending.motion_lora || motionAdapter.none]}{pending.motion_lora && ` (${pending.motion_lora_weight})`} · 시드 {pending.seed}</p><ReviewPrompt label="최종 프롬프트" text={pending.prompt}/><GenerationReviewActions busy={busy} disabledReason={!generationReady(model) || (usingArt && pending.turbo && model?.turbo_ready===false) ? "모델 준비 상태를 확인하세요." : ""} onCancel={cancelReview} onConfirm={submit}/></section>}
    </div>
    {embedded && <MiniMaxVideoHistory service={service} job={job} setJob={setJob} revision={revision} setRevision={setRevision} readJob={(id,options)=>readSavedInput(id,true,options)} readResultInput={(id,options)=>readSavedInput(id,false,options)} restore={restoreSavedInput} historyRef={historyRef} resultRef={resultRef} onNotice={setNotice} allowPriority resultLabel="선택한 영상 작업 결과"/>}
  </article>;
}
