import {effectScope, WAYPOINT_RENDERER, REPLACEMENT_COMPLETED} from './effectIds.mjs';
import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import RatioField from "./RatioField.jsx";
import SnapshotStatus from "./SnapshotStatus.jsx";
import React,{useEffect,useId,useRef,useState} from "react";
import ConversationLink from "./ConversationLink.jsx";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";
import {validEffectDetail,validWaypointFrames} from "./effectDetailValidation.mjs";
import {restoreLostFocus} from "./restoreLostFocus.mjs";
import {checkAlignmentForSave, rectangleGroup} from "./effectAlignmentBounds.mjs";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import RecoverableImage from "./RecoverableImage.jsx";
import {validEffectList} from "./effectListValidation.mjs";
import {initialMotionPlaying} from "./initialMotionPlaying.mjs";
import {validEffectSaveResponse,effectSaveNotice,effectSaveFailure} from "./effectSaveResponse.mjs";
import {choiceLabels} from "./choiceLabels.mjs";

import {drawAlignment} from "./drawAlignment.js";

export function PreviewError({error,retryButton,onRetry}){
  if(!error)return null;
  return <div><p role="alert">{error} 문제가 계속되면 이펙트 상세를 다시 불러오세요. 편집 중인 내용이 있다면 먼저 저장하거나 취소하세요.</p><button ref={retryButton} type="button" onClick={onRetry}>미리보기 다시 불러오기</button></div>;
}

export function AlignmentPreview({detail,values}){
  const canvas=useRef(null),retryButton=useRef(null),restoreFocus=useRef(false);
  const frameHelpId=useId();
  const [play,setPlay]=useState(initialMotionPlaying),[frame,setFrame]=useState(0),[host,setHost]=useState(true),[guides,setGuides]=useState(true);
  const [status,setStatus]=useState(""),[error,setError]=useState(""),[loading,setLoading]=useState(false),[revision,retry]=useState(0);
  useEffect(()=>{if(!loading && restoreFocus.current){restoreFocus.current=false;restoreLostFocus(document,(error ? retryButton : canvas).current);}},[loading,error]);
  useEffect(()=>{
    const element=canvas.current;
    let active=true,timedOut=false;
    const controller=new AbortController();
    const timeout=setTimeout(()=>{timedOut=true;element.effectPreviewRevision++;controller.abort();},30000);
    setError("");setLoading(true);setStatus("정렬 미리보기를 불러오는 중입니다.");
    untilAborted(drawAlignment(element,detail,values,play,frame,host,guides),controller.signal)
      .then(message=>{if(active)setStatus(message);})
      .catch(problem=>{if(active){setStatus("");setError(timedOut ? "정렬 미리보기 조회 시간이 초과됐습니다." : problem?.message ? requestErrorMessage(problem) : "정렬 미리보기를 불러오지 못했습니다.");}})
      .finally(()=>{clearTimeout(timeout);if(active)setLoading(false);});
    return ()=>{active=false;clearTimeout(timeout);controller.abort();element.effectPreviewRevision++;};
  },[detail,values,play,frame,host,guides,revision]);
  return <fieldset className="effect-preview-controls"><legend>정렬 미리보기</legend>
    <label><input type="checkbox" checked={play} onChange={e=>{if(!e.target.checked)setFrame(canvas.current?.effectDisplayedFrame ?? frame);setPlay(e.target.checked);}}/>애니메이션 재생</label>
    <label>정지 프레임<input type="range" min="0" max={values.frames.length-1} value={frame} disabled={play} aria-valuetext={`${frame+1} / ${values.frames.length} 프레임`} aria-describedby={frameHelpId}
      onChange={e=>setFrame(Number(e.target.value))}/></label>
    <small id={frameHelpId}>{play ? "재생을 멈추면 프레임을 선택할 수 있습니다." : `${frame+1} / ${values.frames.length} 프레임`}</small>
    <div className="ui-control-panel"><div className="ui-option-grid" role="group" aria-label="정렬 표시 옵션">
      {detail.hostImage && <label><input type="checkbox" checked={host} onChange={e=>setHost(e.target.checked)}/>빌보드 표시</label>}
      <label><input type="checkbox" checked={guides} onChange={e=>setGuides(e.target.checked)}/>영역 가이드</label>
    </div></div>
    <canvas ref={canvas} tabIndex={-1} width="640" height="640" style={{width:"100%",maxWidth:640}} aria-label="정렬 미리보기" aria-busy={loading}/>
    <p role="status">{status}</p>
    <PreviewError error={error} retryButton={retryButton} onRetry={()=>{restoreFocus.current=document.activeElement===retryButton.current;retry(value=>value+1);}}/>
  </fieldset>;
}

const sides=["왼쪽","위쪽","오른쪽","아래쪽"];

export function AlignmentRectangleInputs({row,group,helpId,error,errorId,onChange}){
  const rangeId=useId();
  return sides.map((side,index)=>{
    const outOfRange=String(row[index]).trim()==="" || !Number.isFinite(Number(row[index])) || Number(row[index])<0 || Number(row[index])>1;
    const saveIssue=error?.group===group && (!error.indices || error.indices.includes(index));
    const hint=rangeId+"-"+index;
    return <RatioField key={side} label={side} value={row[index]} invalid={outOfRange || saveIssue}
      description={[helpId,outOfRange && hint,saveIssue && errorId].filter(Boolean).join(" ")}
      onChange={next=>onChange(row.map((value,position)=>index===position ? next : value))}>
      {outOfRange && <small id={hint}>0~1 사이의 수를 입력하세요.</small>}
    </RatioField>;
  });
}

export function WaypointPreview({detail}){
  const canvas=useRef(null),displayedFrame=useRef(0),retryButton=useRef(null),restoreFocus=useRef(false);
  const frameHelpId=useId();
  const [playing,setPlaying]=useState(initialMotionPlaying),[frame,setFrame]=useState(0),[guides,setGuides]=useState(true);
  const [error,setError]=useState(""),[loading,setLoading]=useState(true),[revision,retry]=useState(0);
  const frames=detail.animationMetadata?.frames;
  const validFrames=validWaypointFrames(frames,detail.document.frames);
  useEffect(()=>{if(!loading && restoreFocus.current){restoreFocus.current=false;restoreLostFocus(document,(error ? retryButton : canvas).current);}},[loading,error]);
  useEffect(()=>{
    if(!validFrames)return;
    const sheet=new Image(),ctx=canvas.current.getContext("2d");
    let active=true,request,expired=false;
    setError("");setLoading(true);ctx.clearRect(0,0,640,640);
    const timeout=setTimeout(()=>{expired=true;if(active){setLoading(false);setError("웨이포인트 시트 조회 시간이 초과됐습니다.");}},30000);
    sheet.onload=()=>{
      if(!active || expired)return;
      clearTimeout(timeout);
      setLoading(false);
      const start=performance.now();
      function draw(time){
        if(!active)return;
        const index=playing?Math.floor((time-start)*6/1000)%frames.length:frame;
        displayedFrame.current=index;
        const {rect,anchor}=frames[index];
        const left=320-anchor.x*420/rect.width,top=440-anchor.y*420/rect.height;
        ctx.fillStyle="#182329";ctx.fillRect(0,0,640,640);
        ctx.drawImage(sheet,rect.x,rect.y,rect.width,rect.height,left,top,420,420);
        if(guides){
          ctx.strokeStyle="#ff70be";ctx.strokeRect(left,top,420,420);
          ctx.strokeStyle="#ff4545";ctx.beginPath();ctx.moveTo(310,440);ctx.lineTo(330,440);
          ctx.moveTo(320,430);ctx.lineTo(320,450);ctx.stroke();
        }
        ctx.fillStyle="white";ctx.fillText(`프레임 ${index+1}/${frames.length}`,16,24);
        if(playing)request=requestAnimationFrame(draw);
      }
      draw(start);
    };
    sheet.onerror=()=>{clearTimeout(timeout);if(active && !expired){setLoading(false);setError("웨이포인트 시트를 읽지 못했습니다.");}};
    sheet.src=detail.sheetImage;
    return ()=>{active=false;clearTimeout(timeout);sheet.onload=null;sheet.onerror=null;cancelAnimationFrame(request);};
  },[detail,frames,playing,frame,guides,revision,validFrames]);
  if(!validFrames)return <p role="alert">프레임 정보를 확인할 수 없습니다. 원본을 확인한 뒤 상세를 다시 불러오세요.</p>;
  return <fieldset className="effect-preview-controls"><legend>웨이포인트 미리보기</legend>
    <label><input type="checkbox" checked={playing} onChange={e=>{if(!e.target.checked)setFrame(displayedFrame.current);setPlaying(e.target.checked);}}/>재생</label>
    <label>프레임<input type="range" min="0" max={frames.length-1} value={frame} disabled={playing} aria-valuetext={`${frame+1} / ${frames.length} 프레임`} aria-describedby={frameHelpId}
      onChange={e=>setFrame(Number(e.target.value))}/></label>
    <small id={frameHelpId}>{playing ? "재생을 멈추면 프레임을 선택할 수 있습니다." : `${frame+1} / ${frames.length} 프레임`}</small>
    <label><input type="checkbox" checked={guides} onChange={e=>setGuides(e.target.checked)}/>영역과 앵커 표시</label>
    <canvas ref={canvas} tabIndex={-1} width="640" height="640" style={{width:"100%",maxWidth:640}} aria-label="웨이포인트 애니메이션" aria-busy={loading}/>
    {loading && <p role="status">웨이포인트 시트를 불러오는 중입니다.</p>}
    <PreviewError error={error} retryButton={retryButton} onRetry={()=>{restoreFocus.current=document.activeElement===retryButton.current;retry(value=>value+1);}}/>
  </fieldset>;
}

export function WaypointReplacement({detail,onSaved,onDirtyChange,onBusyChange,onUncertain}){
  const [source,setSource]=useState(JSON.stringify(detail.document,null,2));
  const [pending,setPending]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState("");
  const [jsonError,setJsonError]=useState(false),helpId=useId(),errorId=useId();
  const previewRequest=useRef(null),sourceRevision=useRef(0),submitting=useRef(null),details=useRef(null),reviewButton=useRef(null),confirmButton=useRef(null),reviewHeading=useRef(null),errorRef=useRef(null),restoreFocus=useRef(false);
  useEffect(()=>()=>{const request=previewRequest.current,submission=submitting.current;previewRequest.current=null;submitting.current=null;request?.abort();submission?.abort();},[]);
  useEffect(()=>{onDirtyChange(source!==JSON.stringify(detail.document,null,2));},[source,detail,onDirtyChange]);
  useEffect(()=>{onBusyChange(busy);},[busy,onBusyChange]);
  useEffect(()=>{
    if(busy || !restoreFocus.current)return;
    restoreFocus.current=false;
    if(details.current?.open)restoreLostFocus(document,(error ? errorRef : pending ? reviewHeading : reviewButton).current);
  },[busy,pending,error]);
  async function review(){
    if(busy || previewRequest.current)return;
    restoreFocus.current=document.activeElement===reviewButton.current;
    const controller=new AbortController(),revisionAtStart=sourceRevision.current;previewRequest.current=controller;let timedOut=false,parsed=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setError("");setJsonError(false);setBusy(true);setPending(null);
    try{
      const draft={id:detail.document.id,revision:detail.revision,effect:JSON.parse(source)};
      parsed=true;
      const result=await untilAborted(managementCommand(managementServiceIds.hermesAgent,managementCommandIds.hermesWaypointPreview,{draft},{signal:controller.signal}),controller.signal);
      if(previewRequest.current!==controller)return;
      if(sourceRevision.current!==revisionAtStart)throw new Error("검토 중 입력이 변경되었습니다. 다시 확인하세요.");
      if(!/^[a-f0-9]{64}$/.test(result?.review_sha256 || "") || result.after?.id!==draft.effect.id || [result.after?.image,result.after?.animation,result.note].some(value=>typeof value!=="string"))throw new Error("교체 검토 결과를 확인할 수 없습니다.");
      setPending({draft,result,requestId:crypto.randomUUID()});
    }catch(problem){if(previewRequest.current===controller && (!controller.signal.aborted || timedOut)){const invalidJson=!timedOut && !parsed && problem instanceof SyntaxError;setJsonError(invalidJson);setError(timedOut ? "교체 검토 시간이 초과됐습니다. 다시 시도하세요." : invalidJson?"새 이펙트 JSON 형식을 확인하세요.":requestErrorMessage(problem));}}
    finally{clearTimeout(timeout);if(previewRequest.current===controller){previewRequest.current=null;setBusy(false);}}
  }
  async function confirm(){
    if(submitting.current || busy || !pending)return;
    restoreFocus.current=document.activeElement===confirmButton.current;
    const controller=new AbortController();submitting.current=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setError("");setBusy(true);
    try{
      const result=await untilAborted(managementCommand(managementServiceIds.hermesAgent,managementCommandIds.hermesWaypointReplace,{
        request_id:pending.requestId,draft:pending.draft,review_sha256:pending.result.review_sha256
      },{signal:controller.signal}),controller.signal);
      if(submitting.current!==controller)return;
      if(result.state!==REPLACEMENT_COMPLETED || result.id!==pending.draft.effect.id)throw new Error("교체 결과 확인 필요 · 접수 "+pending.requestId);
      onSaved(result.id);
    }catch(problem){if(submitting.current===controller && (!controller.signal.aborted || timedOut)){onUncertain?.(pending.draft.effect.id,pending.requestId);setError("교체 결과를 확인하지 못했습니다. 원본과 접수 기록을 확인하세요 · 접수 "+pending.requestId+" · "+(timedOut ? "응답 시간이 초과됐습니다." : requestErrorMessage(problem)));}}
    finally{clearTimeout(timeout);if(submitting.current===controller){submitting.current=null;setBusy(false);}}
  }
  return <details ref={details} className="effect-waypoint-replacement" onToggle={event=>{if(!event.currentTarget.open)restoreFocus.current=false;}}><summary>웨이포인트 이펙트 교체{error ? " · 확인 필요" : busy ? " · 처리 중" : ""}</summary><fieldset disabled={busy}>
    <label>새 이펙트 JSON<textarea rows={10} value={source} aria-invalid={jsonError || undefined} aria-describedby={[helpId,jsonError ? errorId : null].filter(Boolean).join(" ")} onChange={e=>{sourceRevision.current++;setSource(e.target.value);setPending(null);setError("");setJsonError(false);}}/></label>
    <p id={helpId}>현재 이펙트의 JSON을 불러왔습니다. 교체할 이펙트에는 현재 ID와 다른 새 ID를 입력한 뒤 교체 내용을 확인하세요.</p>
    <button ref={reviewButton} type="button" onClick={review}>교체 내용 확인</button>
    {pending && <section><h3 ref={reviewHeading} tabIndex={-1}>{detail.document.id} → {pending.result.after.id}</h3>
      <p>이미지 · {pending.result.after.image}</p><p>애니메이션 · {pending.result.after.animation}</p>
      <p>{pending.result.note}</p><button ref={confirmButton} type="button" onClick={confirm}>확인 후 교체</button>
      <button type="button" onClick={event=>{const restore=document.activeElement===event.currentTarget;setPending(null);if(restore)requestAnimationFrame(()=>{if(details.current?.open)restoreLostFocus(document,reviewButton.current);});}}>취소</button></section>}
    {error && <p ref={errorRef} tabIndex={-1} id={jsonError ? errorId : undefined} role="alert">{error}</p>}
  </fieldset>{busy && <p role="status">웨이포인트 요청을 처리하고 있습니다.</p>}</details>;
}

export function Alignment({detail,onDirtyChange,onBusyChange,onUncertain,onSaved}){
  const [values,setValues]=useState(detail.document.alignment);
  const [savedValues,setSavedValues]=useState(detail.document.alignment);
  const [revision,setRevision]=useState(detail.revision),[busy,setBusy]=useState(false),[message,setMessage]=useState(""),[saveError,setSaveError]=useState(false);
  const [inputError,setInputError]=useState(null);
  const submitting=useRef(null),saveButton=useRef(null),messageRef=useRef(null),inputErrorRef=useRef(null),restoreSaveFocus=useRef(false),restoreInputFocus=useRef(false);
  const coordinatesHelpId=useId(),inputErrorId=useId(),alphaErrorId=useId(),busyHelpId=useId();
  useEffect(()=>{onDirtyChange(JSON.stringify(values)!==JSON.stringify(savedValues));},[values,savedValues,onDirtyChange]);
  useEffect(()=>{onBusyChange(busy);},[busy,onBusyChange]);
  useEffect(()=>()=>{const request=submitting.current;submitting.current=null;request?.abort();},[]);
  useEffect(()=>{if(!busy && message && restoreSaveFocus.current){restoreSaveFocus.current=false;restoreLostFocus(document,messageRef.current);}},[busy,message]);
  useEffect(()=>{if(inputError && restoreInputFocus.current){restoreInputFocus.current=false;if(document.activeElement===saveButton.current || document.activeElement===document.body)inputErrorRef.current?.focus();}},[inputError]);
  function rectangle(index){
    const isTarget = index === undefined;
    const row = isTarget ? values.target : values.frames[index];
    const group = rectangleGroup(index);
    return <AlignmentRectangleInputs row={row} group={group} helpId={coordinatesHelpId} error={inputError} errorId={inputErrorId} onChange={next=>{
      const updated = isTarget
        ? {...values, target:next}
        : {...values, frames:values.frames.map((frame, i) => i === index ? next : frame)};
      if(!saveError)setMessage("");
      if(inputError)setInputError(checkAlignmentForSave(updated).issue);
      setValues(updated);
    }}/>;
  }
  async function save(event){
    event.preventDefault();if(submitting.current)return;
    const {alignment,issue}=checkAlignmentForSave(values);
    if(issue){
      if(!saveError)setMessage("");
      restoreInputFocus.current=document.activeElement===saveButton.current;
      setInputError(issue);
      return;
    }
    restoreSaveFocus.current=document.activeElement===saveButton.current;
    const controller=new AbortController();submitting.current=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setBusy(true);setMessage("");setSaveError(false);setInputError(null);
    let dispatched=false,requestId="";
    try{
      requestId=crypto.randomUUID();dispatched=true;
      const result=await untilAborted(managementCommand(managementServiceIds.mapAssets,managementCommandIds.effectSave,{id:detail.document.id,expectedRevision:revision,requestId,alignment},{signal:controller.signal}),controller.signal);
      if(submitting.current!==controller)return;
      if(!validEffectSaveResponse(result))throw new Error("저장 응답의 상태·리비전·세대를 확인할 수 없습니다.");
      setRevision(result.revision);setValues(alignment);setSavedValues(alignment);
      onSaved?.(alignment,result.revision);setMessage(effectSaveNotice(result));
    }catch(problem){if(submitting.current===controller && (!controller.signal.aborted || timedOut)){if(dispatched)onUncertain?.(detail.document.id,requestId);setSaveError(true);setMessage(effectSaveFailure(timedOut ? new Error("응답 시간이 초과됐습니다.") : problem,dispatched)+(requestId ? " · 요청 ID "+requestId : ""));}}
    finally{clearTimeout(timeout);if(submitting.current===controller){submitting.current=null;setBusy(false);}}
  }
  const alphaInvalid=String(values.alpha).trim()==="" || !Number.isFinite(Number(values.alpha)) || Number(values.alpha)<0 || Number(values.alpha)>1;
  function changeAlpha(value){
    if(!saveError)setMessage("");
    setValues(previous=>({...previous,alpha:value}));
  }
  return <form className="effect-alignment-form" onSubmit={save}><fieldset disabled={busy} aria-busy={busy} aria-describedby={[inputError && inputErrorId,busy && busyHelpId].filter(Boolean).join(" ") || undefined}><legend>공용 이펙트 정렬</legend>
    <p id={coordinatesHelpId}>좌표는 비율로 입력합니다. 왼쪽은 오른쪽보다, 위쪽은 아래쪽보다 작아야 합니다.</p>
    {inputError && <p ref={inputErrorRef} tabIndex={-1} id={inputErrorId} role="alert">{inputError.message}</p>}
    <fieldset className="effect-rectangle"><legend>대상 영역</legend>{rectangle()}</fieldset>
    <RatioField label="불투명도" value={values.alpha} onChange={changeAlpha} invalid={alphaInvalid} description={alphaInvalid ? alphaErrorId : undefined}>
      {alphaInvalid && <small id={alphaErrorId}>0~1 사이로 입력하세요.</small>}
    </RatioField>
    {values.frames.map((_,index)=><fieldset className="effect-rectangle" key={index}><legend>{index+1}번 프레임</legend>{rectangle(index)}</fieldset>)}
    <AlignmentPreview detail={detail} values={values}/><button ref={saveButton} type="submit">정렬 저장</button></fieldset>{busy && <p id={busyHelpId} role="status">이펙트 정렬을 저장 중입니다. 완료될 때까지 기다리세요.</p>}{message && <p ref={messageRef} tabIndex={-1} role={saveError ? "alert" : "status"}>{message}</p>}</form>;
}

export default function EffectEditor(){
  const dirtyHelpId=useId(),selectionHelpId=useId(),pickerBusyId=useId(),staleDetailId=useId();
  const [notice,setNotice]=useState("");
  const [uncertainReplacements,setUncertainReplacements]=useState([]);
  const [uncertainAlignments,setUncertainAlignments]=useState([]);
  const [effects,setEffects]=useState([]),[selected,select]=useState(""),[detail,setDetail]=useState(null);
  const [listCheckedAt,setListCheckedAt]=useState(null);
  const [busy,setBusy]=useState(false),[error,setError]=useState(""),[revision,reload]=useState(0);
  const [errorScope,setErrorScope]=useState("");
  const [detailLoading,setDetailLoading]=useState(false);
  const [detailStale,setDetailStale]=useState(false);
  const [dirty,setDirty]=useState(false),[editorBusy,setEditorBusy]=useState(false),[editorVersion,setEditorVersion]=useState(0);
  const detailRequest=useRef(null),listPending=useRef(true),selectRef=useRef(null),reloadRef=useRef(null),loadRef=useRef(null),pageHeading=useRef(null),detailHeading=useRef(null),detailFields=useRef(null),staleDetailRef=useRef(null),restoreStaleFocus=useRef(false),errorRef=useRef(null),restorePickerFocus=useRef("");
  useEffect(()=>{document.title="이펙트 좌표 검수";},[]);
  useEffect(()=>{
    if(busy || !restorePickerFocus.current)return;
    const target=restorePickerFocus.current;restorePickerFocus.current="";
    const element=error ? errorRef.current : target===effectScope.detail && detail ? detailHeading.current : selectRef.current?.disabled ? reloadRef.current : selectRef.current;
    restoreLostFocus(document,element);
  },[busy,error,detail,dirty,editorBusy]);
  useEffect(()=>()=>{const request=detailRequest.current;detailRequest.current=null;request?.abort();},[]);
  useEffect(()=>{
    let active=true;const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),30000);
    listPending.current=true;setBusy(true);setError("");setErrorScope("");
    untilAborted(managementCommand(managementServiceIds.mapAssets,managementCommandIds.effectList,{},{signal:controller.signal}),controller.signal).then(result=>{
      if(!validEffectList(result))throw new Error("이펙트 목록 응답을 확인할 수 없습니다.");
      if(active){if(detail && !result.effects.some(item=>item.id===detail.document.id)){restoreStaleFocus.current=Boolean(detailFields.current?.contains(document.activeElement));setDetailStale(true);}setEffects(result.effects);setListCheckedAt(new Date());select(old=>old || result.effects[0]?.id || "");}
    }).catch(problem=>{if(active){setErrorScope(effectScope.list);setError(problem?.name==="AbortError" ? "이펙트 목록 조회 시간이 초과됐습니다. 목록을 새로고침하세요." : problem instanceof TypeError ? "이펙트 목록 서버에 연결하지 못했습니다. 목록을 새로고침하세요." : problem?.message ? requestErrorMessage(problem) : "이펙트 목록을 불러오지 못했습니다. 목록을 새로고침하세요.");}}).finally(()=>{clearTimeout(timeout);if(active){listPending.current=false;setBusy(false);}});
    return ()=>{active=false;clearTimeout(timeout);controller.abort();};
  },[revision]);
  async function load(){
    if(busy || listPending.current || editorBusy || dirty || detailRequest.current || !effects.some(item=>item.id===selected))return;
    if(document.activeElement===loadRef.current)restorePickerFocus.current=effectScope.detail;
    setBusy(true);setDetailLoading(true);setError("");setErrorScope("");
    const controller=new AbortController();detailRequest.current=controller;
    const timeout=setTimeout(()=>controller.abort(),30000);
    try{
      const result=await untilAborted(managementCommand(managementServiceIds.mapAssets,managementCommandIds.effectLoad,{id:selected},{signal:controller.signal}),controller.signal);
      if(!validEffectDetail(result,selected))throw new Error("선택한 이펙트의 상세 응답을 확인할 수 없습니다.");
      if(detailRequest.current===controller){setDetail(result);setDetailStale(false);setEditorVersion(value=>value+1);}
    }catch(problem){if(detailRequest.current===controller){if(detail)setDetailStale(true);setErrorScope(effectScope.detail);setError(problem?.name==="AbortError" ? "이펙트 조회 시간이 초과됐습니다. 다시 불러오세요." : problem instanceof TypeError ? "이펙트 서버에 연결하지 못했습니다. 다시 불러오세요." : problem?.message ? requestErrorMessage(problem) : "이펙트 상세를 불러오지 못했습니다. 다시 불러오세요.");}}
    finally{clearTimeout(timeout);if(detailRequest.current===controller){detailRequest.current=null;setDetailLoading(false);setBusy(false);}}
  }
  const choices=choiceLabels(effects.map(item=>[item.name,item.id]));
  const detailMissing=Boolean(detail && listCheckedAt && !effects.some(item=>item.id===detail.document.id));
  useEffect(()=>{if((detailStale || detailMissing) && restoreStaleFocus.current){restoreStaleFocus.current=false;restoreLostFocus(document,staleDetailRef.current);}},[detailStale,detailMissing]);
  return <article className="effect-editor-page"><ConversationLink/><h1 ref={pageHeading} tabIndex={-1}>이펙트 좌표 검수</h1><fieldset className="effect-editor-picker" disabled={busy || editorBusy} aria-describedby={busy || editorBusy ? pickerBusyId : undefined}><legend>이펙트 선택</legend>
    <select ref={selectRef} aria-label="이펙트" aria-describedby={dirty ? dirtyHelpId : !effects.length ? selectionHelpId : undefined} disabled={dirty || !effects.length} value={selected} onChange={e=>{select(e.target.value);setDetail(null);setDetailStale(false);}}>
      {selected && !effects.some(item=>item.id===selected) && <option value={selected}>{selected} · 현재 목록에 없음</option>}
      {!effects.length && <option value="">{busy ? "목록 조회 중…" : error ? "이펙트 목록 조회 실패" : "선택할 이펙트가 없습니다"}</option>}
      {choices.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select>
    <button ref={reloadRef} type="button" onClick={()=>{if(listPending.current || detailRequest.current || busy || editorBusy)return;listPending.current=true;setBusy(true);if(document.activeElement===reloadRef.current)restorePickerFocus.current=effectScope.list;reload(n=>n+1);}}>목록 새로고침</button><button ref={loadRef} type="button" disabled={dirty || !effects.some(item=>item.id===selected)} aria-describedby={dirty ? dirtyHelpId : !effects.some(item=>item.id===selected) ? selectionHelpId : undefined} onClick={load}>선택 이펙트 불러오기</button>{!dirty && !effects.some(item=>item.id===selected) && <p id={selectionHelpId}>{!busy && !error && listCheckedAt && !effects.length ? "선택할 이펙트가 없습니다. 이펙트가 추가되면 목록을 새로고침하세요." : "목록을 불러온 뒤 이펙트를 선택하세요."}</p>}</fieldset>
    {(busy || editorBusy) && <p id={pickerBusyId} role="status">{busy ? detailLoading ? "이펙트 상세를 불러오는 중입니다." : "이펙트 목록을 불러오는 중입니다." : "이펙트 편집 요청을 처리하고 있습니다. 완료 후 선택할 수 있습니다."}</p>}
    {listCheckedAt && <p>목록 마지막 조회 성공 · {listCheckedAt.toLocaleString("ko-KR")}</p>}
    {busy && !detailLoading && listCheckedAt && <p role="status">이전 조회의 {effects.length ? "목록" : "빈 목록"}{detail ? "과 열려 있는 상세를 표시합니다." : "을 유지합니다."}</p>}
    {error && <p ref={errorRef} tabIndex={-1} role="alert">{error}</p>}
    {errorScope===effectScope.list && error && listCheckedAt && <p role="status">이전 조회의 {effects.length ? "목록" : "빈 목록"}{detail ? "과 열려 있는 상세를" : "을"} 유지합니다.</p>}
    {(detailStale || detailMissing) && detail && <p ref={staleDetailRef} tabIndex={-1} id={staleDetailId} role="status">{detail.document.name}의 이전 상세를 유지합니다. {detailMissing ? "현재 목록에 없는 이펙트는 편집할 수 없습니다. 다른 이펙트를 선택하거나 목록을 다시 확인하세요." : "최신 상세를 다시 불러온 뒤 편집할 수 있습니다."}{dirty && " 편집 내용을 확인하고 취소한 뒤 다시 불러오거나 다른 이펙트를 선택하세요."}</p>}
    {selected && !busy && !error && !effects.some(item=>item.id===selected) && <p role="status">선택한 이펙트가 현재 목록에 없습니다. 다른 이펙트를 선택할 수 있습니다.</p>}
    {notice && <p role="status">{notice}</p>}
    {uncertainReplacements.map(item=><div key={item.requestId}><p role="status">{item.id} 교체 결과를 확인하지 못했습니다. 원본과 접수 기록을 확인하세요 · 접수 {item.requestId}</p><button type="button" onClick={event=>{if(document.activeElement===event.currentTarget)pageHeading.current?.focus();setUncertainReplacements(items=>items.filter(entry=>entry.requestId!==item.requestId));}}>확인 안내 닫기 · {item.requestId}</button></div>)}
    {uncertainAlignments.map(item=><div key={item.requestId}><p role="status">{item.id} 정렬 저장 결과를 확인하지 못했습니다. 원본과 이력을 확인하세요 · 요청 ID {item.requestId}</p><button type="button" onClick={event=>{if(document.activeElement===event.currentTarget)pageHeading.current?.focus();setUncertainAlignments(items=>items.filter(entry=>entry.requestId!==item.requestId));}}>저장 확인 안내 닫기 · {item.requestId}</button></div>)}
    {detailLoading && detail && <p role="status">상세를 다시 읽는 중입니다. 아래는 마지막 조회 결과입니다.</p>}
    {dirty && <p id={dirtyHelpId} role="status">저장하지 않은 편집이 있습니다. 다른 이펙트를 선택하려면 저장하거나 편집을 취소하세요. <button type="button" disabled={editorBusy} onClick={event=>{if(document.activeElement===event.currentTarget)restorePickerFocus.current=effectScope.list;setDirty(false);setEditorVersion(n=>n+1);}}>편집 취소</button></p>}
    {detail && <section><h2 ref={detailHeading} tabIndex={-1}>{detail.document.name}</h2><p>{detail.document.renderer} · {detail.document.frames}프레임</p><fieldset ref={detailFields} disabled={detailLoading || detailStale || detailMissing} aria-describedby={detailStale || detailMissing ? staleDetailId : undefined} style={{border:0,padding:0,margin:0}} aria-label="이펙트 상세와 편집">
      <GeneratorSectionCard key={detail.document.id} title="원본 이미지" summary={detail.hostImage ? "이펙트 시트 · 빌보드" : "이펙트 시트"}>
      <RecoverableImage src={detail.sheetImage} name="이펙트 시트" maxHeight="none"/>
      {detail.hostImage && <RecoverableImage src={detail.hostImage} name="빌보드" maxHeight="none"/>}
      </GeneratorSectionCard>
      {detail.document.renderer===WAYPOINT_RENDERER?<><WaypointPreview detail={detail}/><WaypointReplacement key={editorVersion} detail={detail} onDirtyChange={setDirty} onBusyChange={setEditorBusy} onUncertain={(id,requestId)=>setUncertainReplacements(items=>items.some(item=>item.requestId===requestId) ? items : [...items,{id,requestId}])} onSaved={id=>{if(document.activeElement===document.body)restorePickerFocus.current=effectScope.list;setDirty(false);setEditorBusy(false);setBusy(true);setNotice("웨이포인트 교체 완료 · "+id);select(id);setDetail(null);reload(n=>n+1);}}/></>:<Alignment key={editorVersion} detail={detail}
        onSaved={(alignment,revision)=>setDetail(current=>({...current,revision,document:{...current.document,alignment}}))}
        onDirtyChange={setDirty} onBusyChange={setEditorBusy} onUncertain={(id,requestId)=>setUncertainAlignments(items=>items.some(item=>item.requestId===requestId) ? items : [...items,{id,requestId}])}/>}
    </fieldset></section>}
    <SnapshotStatus/>
  </article>;
}
