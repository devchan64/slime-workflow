import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import React,{useEffect,useId,useRef,useState} from "react";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";
import ActionButton from "./ActionButton.jsx";
import {restoreLostFocus,visibleFocusTarget} from "./restoreLostFocus.mjs";

export function validCropPreview(result,texture){
  const dimensions=value=>Array.isArray(value) && value.length===2 && value.every(n=>Number.isInteger(n) && n>0);
  if(!result || result.texture!==texture || typeof result.token!=="string" || !result.token || !Number.isInteger(result.alpha_threshold) || result.alpha_threshold<0 || result.alpha_threshold>254 || typeof result.changed!=="boolean" || !dimensions(result.before) || !dimensions(result.after) || !Array.isArray(result.bounds) || result.bounds.length!==4 || !result.bounds.every(Number.isInteger))return false;
  const [x,y,right,bottom]=result.bounds;
  return x>=0 && y>=0 && right>x && bottom>y && right<=result.before[0] && bottom<=result.before[1] && result.after[0]===right-x && result.after[1]===bottom-y && result.changed===(x!==0 || y!==0 || right!==result.before[0] || bottom!==result.before[1]);
}

export function validCropSave(result,request,preview){
  return Boolean(request && result?.saved===true && validCropPreview(result,request.texture) && result.token===request.token && result.alpha_threshold===preview.alpha_threshold && result.changed && result.bounds.every((n,i)=>n===preview.bounds[i]));
}

export default function BillboardCrop({source,busy,setBusy,onSaved}){
  const [review,setReview]=useState(null),[message,setMessage]=useState(""),[saveWarning,setSaveWarning]=useState("");
  const busyHelpId=useId();
  const requestRef=useRef(null),saveRequest=useRef(null),saving=useRef(false),restoreFocus=useRef(false),messageRef=useRef(null),saveWarningRef=useRef(null),reviewRef=useRef(null),rangeButton=useRef(null);
  useEffect(()=>()=>{requestRef.current?.abort();const current=saveRequest.current;saveRequest.current=null;current?.abort();},[]);
  useEffect(()=>{if(!busy && restoreFocus.current){restoreFocus.current=false;restoreLostFocus(document,visibleFocusTarget(message ? messageRef.current : review ? reviewRef.current : saveWarning ? saveWarningRef.current : rangeButton.current));}},[busy,message,review,saveWarning]);
  async function preview(){
    if(busy || requestRef.current)return;
    const controller=new AbortController();requestRef.current=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setReview(null);setMessage("");setBusy(true);
    try{
      const request={texture:source.texture,revision:source.revision,alphaThreshold:"auto"};
      const result=await untilAborted(managementCommand(managementServiceIds.mapAssets,managementCommandIds.assetCropPreview,request,{signal:controller.signal}),controller.signal);
      if(!validCropPreview(result,source.texture))throw new Error("크롭 범위를 확인할 수 없습니다.");
      setReview({result,request:{...request,token:result.token}});
    }catch(error){if(!controller.signal.aborted || timedOut)setMessage(timedOut ? "크롭 범위 조회 시간이 초과됐습니다. 다시 확인하세요." : "크롭 범위를 확인하지 못했습니다. 다시 시도하세요. · "+requestErrorMessage(error));}
    finally{clearTimeout(timeout);if(requestRef.current===controller)requestRef.current=null;if(!controller.signal.aborted || timedOut)setBusy(false);}
  }
  async function save(){
    if(saving.current || busy || !review?.result.changed)return;
    saving.current=true;
    const controller=new AbortController();saveRequest.current=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setBusy(true);setMessage("");setSaveWarning("");
    try{
      const result=await untilAborted(managementCommand(managementServiceIds.mapAssets,managementCommandIds.assetCrop,review.request,{signal:controller.signal}),controller.signal);
      if(saveRequest.current!==controller)return;
      if(!validCropSave(result,review.request,review.result))throw new Error("원본 크롭 저장 결과의 대상을 확인할 수 없습니다.");
      onSaved({restoreFocus:restoreFocus.current});
    }catch(error){if(saveRequest.current===controller)setSaveWarning("저장 결과를 확인하지 못했습니다. 서버에서 처리가 진행 중일 수 있으므로 다시 요청하기 전에 원본과 이력을 확인하세요. · "+(timedOut ? "응답 시간이 초과됐습니다." : requestErrorMessage(error)));}
    finally{clearTimeout(timeout);if(saveRequest.current===controller){saveRequest.current=null;saving.current=false;setReview(null);setBusy(false);}}
  }
  const result=review?.result;
  const imageUrl="/management/map-assets/billboards/"+encodeURIComponent(source.texture)+".png?r="+encodeURIComponent(source.revision);
  return <GeneratorSectionCard className="billboard-crop" title={<>원본 투명 여백 크롭{message || saveWarning ? " · 확인 필요" : review ? " · 미리보기 완료" : ""}</>}>
    {busy && <p id={busyHelpId} role="status">{saving.current ? "크롭 저장 중…" : requestRef.current ? "미리보기 생성 중…" : "빌보드 요청 처리 중…"}</p>}
    <fieldset disabled={busy} aria-describedby={busy ? busyHelpId : undefined}>
      <ActionButton buttonRef={rangeButton} variant={result ? undefined : "primary"} onClick={event=>{restoreFocus.current=document.activeElement===event.currentTarget;preview();}}>1. 미리보기 생성</ActionButton>
      {message && <p ref={messageRef} tabIndex={-1} role="alert">{message}</p>}
      {saveWarning && <p ref={saveWarningRef} tabIndex={-1} role="alert">{saveWarning}</p>}
      {result && <section ref={reviewRef} tabIndex={-1} aria-label="크롭 미리보기">
        <div className="billboard-crop-comparison">
          {[false,true].map(cropped=>{
            const size=cropped ? result.after : result.before;
            const origin=cropped ? result.bounds.slice(0,2) : [0,0];
            const label=cropped ? "크롭 결과" : "원본";
            return <figure key={label}>
              <figcaption>{label} · {size.join(" × ")} px</figcaption>
              <svg role="img" aria-label={label} viewBox={[...origin,...size].join(" ")} className="billboard-crop-preview" style={{width:"min(100%, "+(24*size[0]/size[1])+"rem)",aspectRatio:size.join(" / ")}}>
                <image href={imageUrl} width={result.before[0]} height={result.before[1]}/>
              </svg>
            </figure>;
          })}
        </div>
        {result.changed && <p>저장하면 원본을 자르고 표시 높이와 앵커를 자동으로 보정합니다.</p>}
        <div className="billboard-crop-controls">
          <ActionButton variant="primary" reasons={[!result.changed && "제거할 여백이 없습니다."]} onClick={event=>{restoreFocus.current=document.activeElement===event.currentTarget;save();}}>2. 크롭 저장</ActionButton>
          <button type="button" onClick={()=>{rangeButton.current?.focus();setReview(null);}}>취소</button>
        </div>
      </section>}
    </fieldset>
  </GeneratorSectionCard>;
}
