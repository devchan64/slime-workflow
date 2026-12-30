import VideoMaskEditor from './VideoMaskEditor.jsx';
import {protection} from './videoMasks.mjs';
import Ref2vaSourceInfo from "./Ref2vaSourceInfo.jsx";
import { generationQuery, generationView, proposalKind, videoProposalMode } from './generationProposalIds.mjs';
import { receiptState } from './proposalReceiptStatus.mjs';
import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import RatioField from "./RatioField.jsx";
import HistoryTagInput from "./HistoryTagInput.jsx";
import useMiniMaxSteps from "./useMiniMaxSteps.js";
import MiniMaxVideoHistoryPage,{miniMaxVideoHistoryUrl} from "./MiniMaxVideoHistoryPage.jsx";
import {GeneratorPageNavigation} from "./GeneratorPageNavigation.jsx";
import React,{useEffect,useId,useRef,useState} from "react";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {generationProposalScope,readGenerationProposal} from "./generationProposal.mjs";
import {generationReady} from "./generationReady.mjs";
import {useVideoDelegationReceipt} from "./useVideoDelegationReceipt.js";
import {validVideoJobId} from "./videoJobId.mjs";
import {videoData} from "./videoInputs.js";
import {validRef2vaVideoFile} from "./ref2vaVideoFile.mjs";
import {requestErrorMessage} from "./requestError.mjs";
import GeneratorPageIdentity from "./GeneratorPageIdentity.jsx";
import GeneratorUsage from "./GeneratorUsage.jsx";
import {restoreLostFocus,visibleFocusTarget} from "./restoreLostFocus.mjs";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import GeneratorSectionNavigation,{openGeneratorHistory} from "./GeneratorSectionNavigation.jsx";
import ModelReadiness from "./ModelReadiness.jsx";
import ActiveGeneratorProgress from "./ActiveGeneratorProgress.jsx";
import MiniMaxVideoHistory from "./MiniMaxVideoHistory.jsx";
import GpuQueueSummary from "./GpuQueueSummary.jsx";
import GenerationReviewActions from "./GenerationReviewActions.jsx";
import ReviewPrompt from "./ReviewPrompt.jsx";
import ActionButton from "./ActionButton.jsx";
import SeedInput from "./SeedInput.jsx";
import PromptWordCount from "./PromptWordCount.jsx";
import InputVideoPreview from "./InputVideoPreview.jsx";
import ReferenceImageInput from "./ReferenceImageInput.jsx";
import {REQUIRED_DESCRIPTION_FIELD,ref2vaPromptSections,splitRef2vaPrompt,combineRef2vaPrompt} from "./ref2vaPromptFields.mjs";
import {ref2vaFinalPrompt} from "./ref2vaMotionTrigger.mjs";

function imageBase64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(",")[1]);reader.onerror=()=>reject(new Error("참조 이미지를 읽을 수 없습니다."));reader.readAsDataURL(file);});}

const mode=Object.freeze({standard:'standard',remove:'remove',motion:'motion',inpaint:'inpaint',person:'person'});
const editModes=[[mode.standard,'일반 편집'],[mode.remove,'객체 제거'],[mode.motion,'모션 보정'],[mode.inpaint,'H3 Inpainting'],[mode.person,'Person Remover V1']];
const kitchenBackend='comfy_kitchen_int8';
const stepDefaults={turbo:8,test:13,final:26};
const service=managementServiceIds.minimaxH3Ref2va;
const outputResolutions = ['512x512','768x512','512x768','768x768','1024x1024','1344x768','1920x1088'];

export default function MiniMaxH3Ref2VAPage(props={}){
  const query=new URLSearchParams(location.search);
  if(!props.embedded && (query.has(generationQuery.job) || query.get(generationQuery.view)===generationView.history))return <MiniMaxVideoHistoryPage service={managementServiceIds.minimaxH3Ref2va}/>;
  return <MiniMaxH3Ref2VAPageContent {...props}/>;
}

function MiniMaxH3Ref2VAPageContent({embedded=false,session:embeddedSession=""}={}){
  const {steps,turbo,setSteps,changeTurboMode,restoreSteps}=useMiniMaxSteps(stepDefaults.turbo);
  const stepHelpId=useId();
  const inputLockId=useId(),videoHelpId=useId(),videoErrorId=useId();
  const session=embeddedSession || new URLSearchParams(location.search).get("session") || "";
  const [resolution,setResolution]=useState(outputResolutions[0]),[textEncoderOffload,setTextEncoderOffload]=useState(false);
  const [historyTag,setHistoryTag]=useState("");
  const [width,height]=resolution.split("x").map(Number);
  const [frames,setFrames]=useState(124);
  const [useInt8,setUseInt8]=useState(false);
  const [vanish,setVanish]=useState(false);
  const [vanishWeight,setVanishWeight]=useState(1.6);
  const [motionRepair,setMotionRepair]=useState(false),[motionWeight,setMotionWeight]=useState(0.4),[motionTrigger,setMotionTrigger]=useState(false);
  const [promptFields,setPromptFields]=useState(()=>({...splitRef2vaPrompt(""),raw:false})),[seed,setSeed]=useState(45),[file,setFile]=useState(null);
  const [removeText,setRemoveText]=useState("");
  const [maskMethod,setMaskMethod]=useState(null),[mask,setMask]=useState(null);
  const masked=Boolean(maskMethod);
  const currentMode=maskMethod ?? (vanish ? mode.remove : motionRepair ? mode.motion : mode.standard);
  const prompt=vanish ? removeText.trim() : combineRef2vaPrompt(promptFields);
  function setPrompt(value,removing){
    setRemoveText(removing ? value : "");
    setPromptFields(removing ? {...splitRef2vaPrompt(""),raw:false} : splitRef2vaPrompt(value));
  }
  function applyPreset(next){
    editVersion.current++;
    const removing=next===mode.remove;
    const useMask=next===mode.inpaint || next===mode.person;
    setMaskMethod(useMask ? next : null);
    if(next!==mode.person && promptFields.personDefault){
      setPromptFields({...splitRef2vaPrompt(''),raw:false});
    }
    if(next===mode.person && !combineRef2vaPrompt(promptFields)){
      setPromptFields({personDefault:true,...splitRef2vaPrompt('Rebuild the background where the green person appears. Keep all other subjects, framing and timing unchanged.')});
    }
    setVanish(removing);
    setMotionRepair(next===mode.motion);
    setMotionTrigger(false);
    setMotionWeight(0.4);
    setVanishWeight(1.6);
    restoreSteps(removing || useMask ? stepDefaults.test : stepDefaults.turbo,!removing && !useMask);
  }
  function toggleTurbo(enabled){
    editVersion.current++;
    if(vanish)restoreSteps(enabled ? stepDefaults.turbo : stepDefaults.test,enabled);
    else changeTurboMode(enabled);
  }
  const [references,setReferences]=useState(Array(9).fill(null)),[checking,setChecking]=useState(Array(9).fill(false));
  const [model,setModel]=useState(null),[modelError,setModelError]=useState(""),[fileError,setFileError]=useState(""),[error,setError]=useState(""),[notice,setNotice]=useState("");
  const [pending,setPending]=useState(null),[busy,setBusy]=useState(false),[job,setJob]=useState(new URLSearchParams(location.search).get(generationQuery.job) || ""),[revision,setRevision]=useState(0);
  const interactionRef=useRef({busy,pending});interactionRef.current={busy,pending};
  const [proposalScope,setProposalScope]=useState(null);
  const receipt=useVideoDelegationReceipt(proposalScope,service);
  const formRef=useRef(null),inputRef=useRef(null),videoInputRef=useRef(null),historyRef=useRef(null),resultRef=useRef(null),reviewRef=useRef(null),reviewOrigin=useRef(null),sending=useRef(false),editVersion=useRef(0),promptEdited=useRef(false),activeRead=useRef(null);
  useEffect(()=>{if(embedded)return;const id=new URLSearchParams(location.search).get(generationQuery.restore);if(!id)return;const cleanUrl=new URL(location.href);cleanUrl.searchParams.delete(generationQuery.restore);history.replaceState(history.state,'',cleanUrl);if(!validVideoJobId(id)){setError('저장 입력의 작업 ID를 확인할 수 없습니다.');return;}const controller=new AbortController();(async()=>{try{const record=await readSavedInput(id,{signal:controller.signal});if(!controller.signal.aborted)restoreSavedInput(record.request,record);}catch(problem){if(!controller.signal.aborted)setError(problem.message || '저장 입력을 복원할 수 없습니다.');}})();return ()=>controller.abort();},[embedded]);
  useEffect(()=>()=>{const controller=activeRead.current;activeRead.current=null;controller?.abort();},[]);
  useEffect(()=>{let active=true;(async()=>{try{
    const scope=generationProposalScope(location.search,session,proposalKind.video);if(!scope)return;
    const proposal=await readGenerationProposal(managementCommand,scope);
    if(proposal.service!==service || proposal.mode!==videoProposalMode.videoEdit || !proposal.prompt.trim())throw new Error('영상 편집 제안을 확인할 수 없습니다.');
    if(active){setProposalScope(scope);if(!promptEdited.current)setPromptFields(old=>old.detailed_description ? old : splitRef2vaPrompt(proposal.prompt));setNotice('대화 제안을 불러왔습니다. 원본 MP4를 선택하고 요청을 검토하세요.');}
  }catch(problem){if(active)setError('대화 제안을 확인할 수 없습니다. '+requestErrorMessage(problem));}})();return()=>{active=false;};},[session]);
  useEffect(()=>{if(receipt.state===receiptState.accepted && receipt.job)setJob(receipt.job);},[receipt.state,receipt.job]);
  useEffect(()=>{if(pending){if(document.activeElement===document.body || document.activeElement===reviewOrigin.current)reviewRef.current?.focus();reviewOrigin.current=null;}},[pending]);
  useEffect(()=>{if(busy || pending || !error || !reviewOrigin.current)return;const origin=reviewOrigin.current;reviewOrigin.current=null;const frame=requestAnimationFrame(()=>restoreLostFocus(document,visibleFocusTarget(origin)));return ()=>cancelAnimationFrame(frame);},[busy,pending,error]);
  const invalidSeed=!Number.isInteger(seed) || seed<0 || seed>2147483647;
  const needsProposal=new URLSearchParams(location.search).has('proposal_job');
  const invalidSteps=!Number.isInteger(steps) || steps<2 || steps>51 || (turbo && ![4,5,7,8,9].includes(steps));
  const finalPrompt=ref2vaFinalPrompt(prompt,motionRepair && motionTrigger);
  const invalidMotion=motionRepair && (typeof motionWeight!=='number' || !Number.isFinite(motionWeight) || motionWeight<=0 || motionWeight>1);
  const invalidVanish=vanish && !(vanishWeight>0 && vanishWeight<=2);
  const hasTarget=frame=>Object.keys(frame).some(key=>key!==protection);
  const maskReasons=masked ? [
    !model?.mask_ready?.[maskMethod] && '선택한 마스크 처리기 설치와 게이트웨이 상태를 확인하세요.',
    !mask?.layers.some(hasTarget) && '편집할 영역을 하나 이상 그리세요.',
    mask && hasTarget(mask.layers[0]) && !references.some(Boolean) && '첫 프레임을 편집하려면 깨끗한 참조 PNG를 첨부하세요.',
    maskMethod===mode.person && references.filter(Boolean).length>1 && '깨끗한 첫 프레임 한 장만 남겨 주세요.'
  ] : [];
  const reasons=[...maskReasons,useInt8 && !model?.ck_int8_installed && "Comfy Kitchen 설치와 게이트웨이 상태를 확인하세요.",vanish && model?.vanish_ready!==true && "Vanish 파일과 게이트웨이 준비 상태를 확인하세요.",invalidVanish && 'Vanish 강도는 0 초과 2 이하로 입력하세요.', finalPrompt.length>8000 && '최종 프롬프트는 8000자 이하여야 합니다.',invalidSteps && (turbo ? 'Turbo 사용 시 4, 5, 7, 8 또는 9스텝을 선택하세요.' : '스텝은 2~51의 정수여야 합니다.'),turbo && model?.turbo_ready===false && 'Turbo LoRA 파일을 준비하세요.',invalidMotion && 'Motion Repair 강도는 0 초과 1 이하로 입력하세요.',checking.some(Boolean) && '참조 이미지 확인이 끝날 때까지 기다리세요.',!generationReady(model) && '모델 준비 상태를 확인하세요.',needsProposal && (!proposalScope || receipt.state!==receiptState.editing) && '대화 제안의 접수 상태를 확인하세요.',!file && '원본 MP4를 선택하세요.',vanish ? !prompt && '제거 지시를 입력하세요.' : !promptFields.detailed_description.trim() && '상세 장면·편집 지시를 입력하세요.',invalidSeed && '시드는 0~2147483647의 정수여야 합니다.'];
  function choose(event){
    const chosen=event.target.files?.[0];event.target.value="";if(!chosen)return;
    setNotice('');
    if(!validRef2vaVideoFile(chosen)){setFileError('비어 있지 않은 27MiB 이하 MP4를 선택하세요.'+(file ? ' 이전에 선택한 영상은 유지됩니다.' : ''));return;}
    editVersion.current++;setMask(null);setFile(chosen);setFileError("");setError("");
  }
  function removeVideo(event){
    const focused=document.activeElement===event.currentTarget;
    editVersion.current++;setMask(null);setFile(null);setFileError('');setError('');setNotice('원본 영상을 제거했습니다.');
    if(focused)requestAnimationFrame(()=>restoreLostFocus(document,visibleFocusTarget(videoInputRef.current)));
  }
  async function review(event){
    event.preventDefault();if(busy || pending || activeRead.current || reasons.some(Boolean))return;
    reviewOrigin.current=document.activeElement;
    const version=editVersion.current,controller=new AbortController();activeRead.current=controller;setBusy(true);setError("");
    const timer=setTimeout(()=>controller.abort(),30000);
    try{
      const [video,images]=await untilAborted(Promise.all([videoData(file),Promise.all(references.filter(Boolean).map(imageBase64))]),controller.signal);
      if(version!==editVersion.current)throw new Error('입력이 바뀌었습니다. 다시 검토하세요.');
      setPending({...(masked ? {mask_edit:{...mask,method:maskMethod}} : {}),action:managementCommandIds.generate,prompt:finalPrompt,images,edit_video:video,width,height,frames,steps,turbo,seed,history_tag:historyTag.trim(),text_encoder_offload:textEncoderOffload,...(useInt8 ? {attention_backend:kitchenBackend} : {}),...(vanish ? {vanish_weight:vanishWeight} : {}),...(motionRepair ? {motion_repair_weight:motionWeight} : {})});
    }catch(problem){if(activeRead.current===controller)setError(controller.signal.aborted ? '영상 읽기 시간이 초과됐습니다. 다시 시도하세요.' : problem.message || '영상을 읽을 수 없습니다.');}
    finally{clearTimeout(timer);if(activeRead.current===controller){activeRead.current=null;setBusy(false);}}
  }
  useEffect(()=>{if(embedded)return;const syncJob=()=>{const id=new URLSearchParams(location.search).get(generationQuery.job);setJob(id || "");};window.addEventListener("popstate",syncJob);return ()=>window.removeEventListener("popstate",syncJob);},[embedded]);
  async function submit(){
    if(!pending || sending.current || !generationReady(model) || (proposalScope && receipt.state!==receiptState.editing))return;
    sending.current=true;setBusy(true);setError("");setNotice("");
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),120000);
    try{
      if(proposalScope)await readGenerationProposal(managementCommand,proposalScope,{signal:controller.signal});
      const result=await untilAborted(proposalScope ? managementCommand(managementServiceIds.hermesAgent,managementCommandIds.hermesDelegateVideo,{request_id:receipt.id,service,request:pending},{signal:controller.signal}) : managementCommand(service,managementCommandIds.generate,pending,{signal:controller.signal}),controller.signal);
      const resultId=proposalScope ? (result?.state===receiptState.accepted ? result.job_id : null) : result?.id;
      if(!validVideoJobId(resultId))throw new Error('접수 ID를 확인할 수 없습니다.');
      if(proposalScope)receipt.refresh();
      setJob(resultId);setRevision(value=>value+1);setNotice('편집 요청을 접수했습니다. 이력에서 진행 상태를 확인하세요.');
    }catch(problem){if(proposalScope)receipt.unknown();setError((controller.signal.aborted ? '접수 응답 시간이 초과됐습니다.' : requestErrorMessage(problem))+' · 재접수 전에 이력과 접수 상태를 확인하세요.');}
    finally{const restore=reviewRef.current?.contains(document.activeElement);clearTimeout(timer);sending.current=false;setBusy(false);setPending(null);if(restore)requestAnimationFrame(()=>restoreLostFocus(document,visibleFocusTarget(formRef.current)));}
  }
  function cancelReview(){
    const restore=reviewRef.current?.contains(document.activeElement);setPending(null);
    if(restore)requestAnimationFrame(()=>restoreLostFocus(document,visibleFocusTarget(formRef.current)));
  }
  async function readSavedInput(id,{signal}={}){
    const version=editVersion.current,focusAtStart=document.activeElement;
    const response=await untilAborted(fetch('/management/assistant/minimax-h3-ref2va-input/'+encodeURIComponent(id),{cache:'no-store',signal}),signal);
    if(!response.ok)throw new Error('저장된 입력 또는 원본 영상 사본을 확인할 수 없습니다.');
    let record;try{record=await untilAborted(response.json(),signal);}catch(problem){signal?.throwIfAborted();throw new Error('저장 입력 형식을 확인할 수 없습니다. 다시 조회하세요.');}const request=record?.request;
    if(record?.id!==id || !request || !Array.isArray(request.images) || request.images.length>9 || request.images.some(image=>typeof image!=='string') || request.action!==managementCommandIds.generate || typeof request.prompt!=='string' || !request.prompt.trim() || typeof request.edit_video!=='string' || !outputResolutions.includes(request.width+'x'+request.height) || (!Number.isInteger(request.frames) || request.frames<39 || request.frames>345 || (request.frames-39)%17!==0) || (request.turbo!==undefined && typeof request.turbo!=='boolean') || (request.text_encoder_offload!==undefined && typeof request.text_encoder_offload!=='boolean') || (!Number.isInteger(request.steps) || request.steps<2 || request.steps>51 || ((request.turbo ?? true) && ![4,5,7,8,9].includes(request.steps))) || !Number.isInteger(request.seed) || request.seed<0 || request.seed>2147483647)throw new Error('저장 입력 형식을 확인할 수 없습니다.');
    return {...record,version,focusAtStart};
  }
  function restoreSavedInput(request,record){
    if(busy || pending || activeRead.current || editVersion.current!==record.version)throw new Error('조회 중 입력이 바뀌어 적용하지 않았습니다. 다시 시도하세요.');
    const images=request.images.map((image,index)=>{const bytes=Uint8Array.from(atob(image),c=>c.charCodeAt(0));if(!bytes.length)throw new Error('저장된 참조 이미지를 확인할 수 없습니다.');return new File([bytes],`reference-${index+1}.png`,{type:'image/png'});});
    const decoded=atob(request.edit_video),bytes=new Uint8Array(decoded.length);
    for(let index=0;index<decoded.length;index++)bytes[index]=decoded.charCodeAt(index);
    setMask(request.mask_edit ?? null);
    setMaskMethod(request.mask_edit?.method ?? null);
    editVersion.current++;promptEdited.current=true;setHistoryTag(request.history_tag ?? '');setReferences([...images,...Array(9-images.length).fill(null)]);setPrompt(request.prompt,request.vanish_weight!==undefined);setSeed(request.seed);setResolution(request.width+'x'+request.height);setUseInt8(request.attention_backend===kitchenBackend);setTextEncoderOffload(request.text_encoder_offload ?? false);setFrames(request.frames);restoreSteps(request.steps,request.turbo ?? true);setVanish(request.vanish_weight!==undefined);setVanishWeight(request.vanish_weight ?? 1.6);setMotionRepair(Boolean(request.motion_repair_weight));setMotionTrigger(false);setMotionWeight(request.motion_repair_weight || 0.4);setFile(new File([bytes],'edit-video.mp4',{type:'video/mp4'}));setFileError('');setError('');setNotice(record.id+'의 입력을 적용했습니다.');
    if(inputRef.current)inputRef.current.open=true;
    const appliedVersion=editVersion.current;requestAnimationFrame(()=>{if(editVersion.current===appliedVersion && !activeRead.current && !interactionRef.current.busy && !interactionRef.current.pending && (document.activeElement===document.body || document.activeElement===record.focusAtStart) && formRef.current?.isConnected)formRef.current.focus();});
  }
  return <article className={'media-generator-page generator-page-common'+(embedded ? '' : ' media-generator-standalone')}>
    <GeneratorPageIdentity service={service} embedded={embedded} session={session} changelogCard/>
    <GeneratorUsage generator={service}/>
    {needsProposal && <div><p role="status">{receipt.state===receiptState.accepted ? '접수된 작업 '+receipt.job+' · 결과는 생성기 이력에서 확인하세요.' : receipt.state===receiptState.editing ? '대화 제안을 확인했습니다.' : receipt.state===receiptState.checking ? '접수 상태를 확인하고 있습니다.' : '접수 여부를 확인하세요.'}</p><button type="button" onClick={receipt.refresh}>접수 상태 새로고침</button></div>}
    {!embedded ? <GeneratorPageNavigation historyHref={miniMaxVideoHistoryUrl(service,undefined,session)} locked={busy || !!pending}/> : <GeneratorSectionNavigation inputRef={formRef} historyRef={historyRef} resultRef={resultRef} resultReady={Boolean(job)} openOnNavigate/>}
    <GeneratorSectionCard title="모델 준비" summary={modelError ? '상태 조회 실패' : !model ? '상태 확인 중' : generationReady(model) ? '준비 완료' : '준비 필요'}><ModelReadiness service={service} session={session} onStatus={setModel} onError={setModelError}/></GeneratorSectionCard>
    <ActiveGeneratorProgress service={service} revision={revision+':'+job} onOpenResult={id=>{if(!embedded)window.open(miniMaxVideoHistoryUrl(service,id,session),"_blank","noopener");else openGeneratorHistory(historyRef,id,setJob);}}/>
    {error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}{!embedded && <p>생성이력은 새 탭에서 열려 현재 입력을 유지합니다. {validVideoJobId(job) && <a href={miniMaxVideoHistoryUrl(service,job,session)} target="_blank" rel="noopener">작업 이력 보기</a>}</p>}
    <div><GeneratorSectionCard title="편집 입력" summary={fileError ? "원본 영상 확인 실패" : "원본 영상과 편집 지시"} defaultOpen cardRef={inputRef} className="media-generator-input-card"><form ref={formRef} tabIndex={-1} onSubmit={review}><fieldset disabled={busy || !!pending} aria-describedby={busy || pending ? inputLockId : undefined}>
      <legend className="generator-visually-hidden">영상 편집 입력</legend>
      <section className="generator-input-group" aria-label="편집 유형">
        <h2>편집 유형</h2>
        <div className="ref2va-modes">{editModes.map(([key,title])=>
          <button key={key} type="button" aria-pressed={currentMode===key} onClick={()=>{if(currentMode!==key)applyPreset(key);}}>{title}</button>)}</div>
        <p>{masked ? '마스크 실험 · Turbo와 추가 LoRA 끔 · 13스텝 · 원본 크기와 길이 고정' : vanish ? 'H3-Vanish-Anything · 강도 1.6 · Turbo와 Motion Repair 끔 · 시험 13스텝' :
          motionRepair ? 'Motion Repair V2 · 강도 0.4 · Turbo 8스텝' : '일반 편집 · Turbo 8스텝'}</p>
        <button type="button" onClick={()=>applyPreset(currentMode)}>권장 설정 일괄 적용</button>
        <small>유형 변경 시 위 권장값을 적용합니다. 원본과 작성한 지시는 유지합니다.</small>
      </section>
      <label>원본 MP4<input ref={videoInputRef} type="file" accept="video/mp4" aria-invalid={Boolean(fileError)} aria-describedby={[videoHelpId,fileError && videoErrorId].filter(Boolean).join(" ")} onChange={choose}/></label>
      <p id={videoHelpId}>{'512×512, 768×512, 512×768, 768×768, 1024×1024 또는 1344×768 · 원본 12fps 또는 24fps · 22~345프레임 · 최대 27MiB'+(file ? ' · 선택: '+file.name : '')+'. 입력 조건은 접수 시 검증합니다.'}</p>
      {fileError && <p id={videoErrorId} role="alert">{fileError}</p>}
      {file && <button type="button" onClick={removeVideo}>원본 영상 제거</button>}
      <Ref2vaSourceInfo file={file}/>
      <InputVideoPreview file={file} label="원본 영상"/>
      {masked && <>
        <p>24fps 원본에서 바꿀 영역만 그리세요. {maskMethod===mode.person ? '녹색 가이드와 깨끗한 첫 프레임을 사용하는 단일 추론입니다. 인물 제거 강도는 1.0입니다.' : '원본은 별도 입력입니다. 프롬프트에서 참조 PNG는 <Picture 1>부터 지정하세요.'} 참조를 생략하면 편집하지 않는 첫 프레임을 사용합니다.</p>
        {file && <VideoMaskEditor file={file} edit={mask} method={maskMethod} onChange={value=>{editVersion.current++;setMask(value);}}
          onGeometry={info=>{setFrames(info.frames);setResolution(info.width+'x'+info.height);}}/>}
      </>}
      <section aria-label="참조 이미지"><p>{maskMethod===mode.person ? '원본 크기의 깨끗한 첫 프레임 PNG 1장' : '선택 사항 · 불투명 PNG 최대 9장'} · 파일당 3MB 이하</p><div className="reference-image-slots">{references.map((reference,index)=>(index===0 || reference || references.slice(0,index).every(Boolean)) && <ReferenceImageInput key={index} label={"참조 이미지 "+(index+1)} accept="image/png" maxBytes={3000000} source={reference} disabled={busy || !!pending} onSelectionStart={()=>{editVersion.current++;}} onCheckingChange={value=>setChecking(previous=>{const next=[...previous];next[index]=value;return next;})} onChange={value=>{editVersion.current++;setReferences(previous=>{const next=[...previous];next[index]=value;return value ? next : [...next.filter(Boolean),...Array(9-next.filter(Boolean).length).fill(null)];});}}/>)}</div></section>
      <section className="generator-input-group" aria-label="편집 프롬프트">{vanish ? <>
        <h2>객체 제거 지시</h2>
        <p>제거할 대상과 위치를 영어 한 문장으로 적으세요. 강도 2.0에서는 유지할 물체도 지워질 수 있습니다.</p>
        <label>제거 지시<textarea required rows={3} maxLength={8000} value={removeText} placeholder="Remove the man in blue on the left, his sword and the sparks." onChange={event=>{editVersion.current++;promptEdited.current=true;setRemoveText(event.target.value);}}/></label>
        <label>제거 강도<input type="number" min="0" max="2" step="any" required value={vanishWeight} aria-invalid={invalidVanish} onChange={event=>{editVersion.current++;setVanishWeight(event.target.value==="" ? "" : Number(event.target.value));}}/></label>
      </> : <><h2>편집 프롬프트</h2><p className="generator-group-help">{maskMethod===mode.inpaint ? '마스크 안에 그릴 장면과 <Picture 1>의 역할을 설명하세요.' : '참조 대상의 역할과 유지할 내용을 직접 작성하세요. 원본 영상은 <Video 1>, 참조 이미지는 선택한 순서대로 <Picture 1>부터 표시할 수 있습니다.'} 원본 오디오는 참조하지 않습니다. 선택 항목은 비워 두면 제외됩니다.</p>
      {ref2vaPromptSections.map(([key,label])=><label key={key}>{label}<span className="auto-grow-textarea" data-value={promptFields[key]}><textarea required={key===REQUIRED_DESCRIPTION_FIELD} maxLength={8000} value={promptFields[key]} onChange={event=>{editVersion.current++;promptEdited.current=true;setPromptFields(old=>({...old,personDefault:false,[key]:event.target.value}));}}/></span></label>)}</>}<PromptWordCount text={finalPrompt} label="최종"/></section>
      <label>출력 영상 길이<select disabled={masked} value={frames} onChange={event=>{editVersion.current++;setFrames(Number(event.target.value));}}>{Array.from({length:19},(_,i)=>39+17*i).map(n=><option key={n} value={n}>{n}프레임{n<124?" (실험)":""} · 약 {(n/24).toFixed(2)}초</option>)}</select></label>
      <label><input type="checkbox" disabled={masked} checked={turbo} onChange={event=>toggleTurbo(event.target.checked)}/> Turbo LoRA 사용</label>
      <label>스텝{turbo ? <select value={steps} onChange={event=>{editVersion.current++;setSteps(Number(event.target.value));}}><option value={4}>4</option><option value={5}>5</option><option value={7}>7</option><option value={8}>8 · 권장</option><option value={9}>9</option></select> : <input type="number" min="2" max="51" step="1" value={steps} aria-invalid={invalidSteps} aria-describedby={stepHelpId} onChange={event=>{editVersion.current++;setSteps(event.target.value==="" ? "" : Number(event.target.value));}}/>}</label><p id={stepHelpId}>{turbo ? "스텝은 Diffusers 인자값이며 실제 모델 평가는 1회 적습니다. 5·7·9는 기존 이력 복원용입니다. 설치된 Turbo LoRA의 권장값은 8스텝입니다." : "Turbo 미사용은 2~51의 정수를 입력합니다. GPU 실행과 품질은 검증 전입니다."}</p>
      {vanish && <div className="ref2va-steps">
        <p>Vanish 권장값은 Turbo를 끄고 시험 13스텝, 최종 26스텝입니다. 실제 모델 평가는 각각 12회, 25회입니다.</p>
        {[stepDefaults.test,stepDefaults.final].map(n=><button type="button" key={n} onClick={()=>{editVersion.current++;restoreSteps(n,false);}}>{n===stepDefaults.test?'시험':'최종'} {n}스텝 적용</button>)}
      </div>}
      <label><input type="checkbox" checked={useInt8} onChange={event=>{editVersion.current++;setUseInt8(event.target.checked);}}/> Comfy Kitchen INT8 Attention · 실험</label>
      <p>기본값은 PyTorch SDPA입니다. INT8은 어텐션 계산을 양자화해 결과가 달라질 수 있습니다. HIP 커널을 실행할 수 없으면 작업이 중단됩니다.</p>
      <label><input type="checkbox" checked={textEncoderOffload} onChange={event=>{editVersion.current++;setTextEncoderOffload(event.target.checked);}}/> 인코딩 후 텍스트 인코더 해제 · 실험</label><p>텍스트 인코딩 후 인코더를 메모리에서 해제합니다. GPU 여유 확보 및 전체 생성은 검증이 필요합니다.</p>
      {vanish && <label><input type="checkbox" checked={motionRepair} onChange={event=>{editVersion.current++;setMotionRepair(event.target.checked);}}/> Motion Repair V2 함께 사용 · 실험</label>}
      {motionRepair && <><RatioField label="Motion Repair 강도" positive value={motionWeight} invalid={invalidMotion}
        onChange={value=>{editVersion.current++;setMotionWeight(value==="" ? "" : Number(value));}}/><label><input type="checkbox" checked={motionTrigger} onChange={event=>{editVersion.current++;setMotionTrigger(event.target.checked);}}/> 트리거 bunny_crisp_motion 추가</label><p>트리거는 선택 사항이며 최종 프롬프트에 한 번 추가됩니다. 참조 영상 동작의 연결을 보정하는 실험 설정입니다. 선택한 Turbo 설정과 함께 적용하며 결과와 원본 동작의 일치 여부는 직접 확인해야 합니다.</p></>}
      <HistoryTagInput value={historyTag} onChange={value=>{editVersion.current++;setHistoryTag(value);}}/>
      <SeedInput value={seed} max={2147483647} error={invalidSeed ? '0~2147483647의 정수를 입력하세요.' : ''} onChange={value=>{editVersion.current++;setSeed(value===''?'':Number(value));}}/>
      <label>출력 해상도<select disabled={masked} value={resolution} onChange={event=>{editVersion.current++;setResolution(event.target.value);}}>{outputResolutions.map(size=><option key={size} value={size}>{size.replace('x',' × ')}{['512x512','1024x1024'].includes(size) ? '' : ' · 실험'}</option>)}</select></label>
      <p>출력 {width}×{height} · 24fps · 39~345프레임(17n+5, 107 이하 실험). 원본 영상이 출력보다 길면 잘리며, 짧으면 그 이후는 참조 영상이 없습니다. 원본 오디오는 유지되지 않습니다.</p>
      <ActionButton variant="primary" type="submit" reasons={reasons}>편집 요청 검토</ActionButton>
    </fieldset>{(busy || pending) && <p id={inputLockId} role="status">{busy ? "요청을 처리하고 있습니다. 잠시 기다려 주세요." : "입력을 수정하려면 편집 요청 검토에서 입력 수정을 선택하세요."}</p>}</form></GeneratorSectionCard>
    {pending && <section ref={reviewRef} tabIndex={-1} className="generator-request-review" aria-label="편집 요청 확인"><h2>편집 요청 확인</h2><GpuQueueSummary/>{pending.mask_edit && <p>{editModes.find(([key])=>key===pending.mask_edit.method)?.[1]} · 대상 {pending.mask_edit.layers.filter(hasTarget).length}프레임 · 모델 확장 {pending.mask_edit.expand}px · 안쪽 경계 {pending.mask_edit.feather}px · 보호 우선 합성</p>}<p>영상 태그 · {pending.history_tag || '없음'}</p><p>참조 이미지 {pending.mask_edit && !pending.images.length ? '원본 첫 프레임 1장 자동 사용' : pending.images.length+'장'}{references.filter(Boolean).length>0 ? " · "+references.filter(Boolean).map(item=>item.name).join(", ") : ""}</p><p>{file?.name} · 출력 {pending.width}×{pending.height} · {pending.frames}프레임 · 24fps · {pending.steps}스텝 · Turbo {pending.turbo ? "사용" : "미사용"} · 어텐션 {pending.attention_backend===kitchenBackend ? "Comfy Kitchen INT8" : "PyTorch SDPA"} · 인코더 해제 {pending.text_encoder_offload ? "사용" : "사용 안 함"} · Vanish {pending.vanish_weight ?? "사용 안 함"} · Motion Repair {pending.motion_repair_weight ? `사용 (${pending.motion_repair_weight})` : "사용 안 함"} · 시드 {pending.seed}</p><ReviewPrompt label="최종 프롬프트" text={pending.prompt}/><GenerationReviewActions busy={busy} disabledReason={!generationReady(model) ? '모델 준비 상태를 확인하세요.' : ''} onCancel={cancelReview} onConfirm={submit}/></section>}
    </div>
    {embedded && <MiniMaxVideoHistory allowPriority service={service} job={job} setJob={setJob} revision={revision} setRevision={setRevision} readJob={readSavedInput} restore={restoreSavedInput} historyRef={historyRef} resultRef={resultRef} onNotice={setNotice} resultLabel="선택한 영상 편집 결과"/>}
  </article>;
}
