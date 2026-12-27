import { DATABASE_STORAGE } from './billboardCatalogPage.mjs';
import { billboardActionKinds, billboardActionCommand } from './billboardLifecycleActions.mjs';
import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import React,{useEffect,useId,useRef,useState} from "react";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {RecordGallery} from "./GalleryCard.jsx";
import {restoreLostFocus} from "./restoreLostFocus.mjs";
import {requestErrorMessage} from "./requestError.mjs";

const BILLBOARD_IMAGE_ROOT = "/management/map-assets/billboards/";
const BILLBOARD_ASSET_ROOT = "assets/billboards/";

export function validRetirementPreview(result,texture){
  return Boolean(result && result.texture===texture && typeof result.token==="string" && /^[a-f0-9]{64}$/.test(result.token) && Array.isArray(result.maps) && result.maps.every(map=>map && typeof map.map==="string" && Number.isSafeInteger(map.removed) && map.removed>=0));
}
export function validResizeResult(result,plan,texture){
  if(!result || typeof result!=="object")return false;
  const database=Boolean(plan.request.texture),dimensions=database ? result.after : result.size;
  return (database ? result.texture===texture : result.path===plan.request.path) && Array.isArray(dimensions) && dimensions.length===2 && dimensions.every((value,index)=>Number.isSafeInteger(value) && value>0 && value<=plan.before[index]) && Math.max(...dimensions)===plan.request.size;
}

export default function BillboardLifecycle({texture,onComplete,onInteractionChange}){
  const busyId=useId(),lockId=useId();
  const [active,setActive]=useState(null);
  const [size,setSize]=useState(128),[plan,setPlan]=useState(null),[busy,setBusy]=useState(false),[message,setMessage]=useState("");
  const previewRequest=useRef(null),saving=useRef(null),details=useRef(null),origin=useRef(null),planHeading=useRef(null),status=useRef(null),restoreFocus=useRef(false);
  useEffect(()=>()=>{const preview=previewRequest.current,request=saving.current;previewRequest.current=null;saving.current=null;preview?.abort();request?.abort();},[]);
  useEffect(()=>{onInteractionChange?.(busy || Boolean(plan));return ()=>onInteractionChange?.(false);},[busy,plan,onInteractionChange]);
  useEffect(()=>{
    if(busy || !restoreFocus.current)return;
    restoreFocus.current=false;
    if(details.current?.open)restoreLostFocus(document,(plan ? planHeading : message ? status : origin).current);
  },[busy,plan,message]);
  async function prepare(kind){
    if(previewRequest.current || saving.current || plan)return;
    setActive(kind);
    origin.current=document.activeElement;restoreFocus.current=true;
    const controller=new AbortController();previewRequest.current=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setBusy(true);setPlan(null);setMessage("");
    try{
      const catalog=await untilAborted(managementCommand(managementServiceIds.mapAssets,managementCommandIds.assetList,{},{signal:controller.signal}),controller.signal);
      if(!catalog || !Array.isArray(catalog.assets) || typeof catalog.revision!=="string")throw new Error("에셋 목록 응답을 확인할 수 없습니다.");
      const asset=catalog.assets.find(item=>item.texture===texture);
      if(!asset)throw new Error("등록 목록에서 선택한 에셋을 찾을 수 없습니다.");
      const identity={texture,revision:catalog.revision};
      if(kind===billboardActionKinds.retire){
        const result=await untilAborted(managementCommand(managementServiceIds.mapAssets,managementCommandIds.assetRetirePreview,identity,{signal:controller.signal}),controller.signal);
        if(!validRetirementPreview(result,texture))throw new Error("폐기 영향을 확인할 수 없습니다.");
        setPlan({kind,request:{...identity,token:result.token},maps:result.maps,storage:result.storage});
      }else{
        const needsFile = catalog.storage !== DATABASE_STORAGE;
        if(!Array.isArray(asset.size) || asset.size.length!==2 || asset.size.some(value=>!Number.isSafeInteger(value) || value<=0) || (needsFile && typeof asset.image!=="string"))throw new Error("에셋 원본 크기나 경로를 확인할 수 없습니다.");
        if(asset.metadata?.length)throw new Error("프레임 메타데이터가 있는 시트입니다.");
        if(size>=Math.max(...asset.size))throw new Error("현재 "+asset.size.join(" × ")+"px보다 작은 긴 변을 선택하세요.");
        let request={...identity,size};
        if(needsFile){
          const name=asset.image.split("/").pop();
          const response=await untilAborted(fetch(BILLBOARD_IMAGE_ROOT+encodeURIComponent(name),{cache:"no-store",signal:controller.signal}),controller.signal);
          if(!response.ok)throw new Error("등록 원본을 확인할 수 없습니다.");
          const buffer=await untilAborted(response.arrayBuffer(),controller.signal);
          const digest=await untilAborted(crypto.subtle.digest("SHA-256",buffer),controller.signal);
          const sha256=Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,"0")).join("");
          request={path:BILLBOARD_ASSET_ROOT+name,sha256,size};
        }
        setPlan({kind,request,before:asset.size});
      }
    }catch(error){if(!controller.signal.aborted || timedOut)setMessage(timedOut ? "검토 대상 조회 시간이 초과됐습니다. 다시 확인하세요." : requestErrorMessage(error));}
    finally{clearTimeout(timeout);if(previewRequest.current===controller)previewRequest.current=null;if(!controller.signal.aborted || timedOut)setBusy(false);}
  }
  async function confirm(){
    if(!plan || saving.current || previewRequest.current)return;
    restoreFocus.current=true;
    const controller=new AbortController();saving.current=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setBusy(true);setMessage("");
    const retiring=plan.kind===billboardActionKinds.retire;
    try{
      const result=await untilAborted(managementCommand(managementServiceIds.mapAssets,billboardActionCommand(plan.kind),plan.request,{signal:controller.signal}),controller.signal);
      if(saving.current!==controller)return;
      if(retiring && (result.retired!==true || result.texture!==texture))throw new Error("폐기 결과를 확인할 수 없습니다.");
      if(!retiring && !validResizeResult(result,plan,texture))throw new Error("축소 결과를 확인할 수 없습니다.");
    }catch(error){if(saving.current===controller && (!controller.signal.aborted || timedOut))setMessage((timedOut ? "응답 시간이 초과됐습니다." : requestErrorMessage(error))+" · 처리 결과가 불확실할 수 있습니다. 다시 요청하기 전에 에셋 상태를 확인하세요.");return;}
    finally{clearTimeout(timeout);if(saving.current===controller){saving.current=null;setBusy(false);setPlan(null);}}
    try{onComplete(texture+(retiring?" 폐기 완료":" 원본 축소 완료"),{retired:retiring});}
    catch{setMessage("처리는 완료됐지만 목록 갱신을 확인하지 못했습니다. 에셋 목록을 새로고침하세요.");}
  }
  function renderCard(kind,title){
    const current=active===kind;
    const locked=!current && (busy || Boolean(plan));
    const retiring=kind===billboardActionKinds.retire;
    return <GeneratorSectionCard cardRef={current ? details : undefined} title={title}
      summary={current && (busy ? "처리 중" : plan ? "검토 중" : message ? "확인 필요" : "")}
      onOpenChange={open=>{if(current && !open)restoreFocus.current=false;}}>
      {locked && <p id={lockId}>{retiring ? "원본 해상도" : "에셋 폐기"} 작업을 완료하거나 취소한 뒤 진행하세요.</p>}
      <fieldset className="billboard-lifecycle" disabled={busy || locked} aria-describedby={locked ? lockId : busy ? busyId : undefined}>
        <legend className="generator-visually-hidden">{title}</legend>
        <div className="billboard-lifecycle-row">
          {!retiring && <label>원본 긴 변 (px)<select value={size} onChange={e=>{setSize(Number(e.target.value));setPlan(null);if(current)setMessage("");}}>
            {[128,256,384,512].map(v=><option key={v}>{v}</option>)}</select></label>}
          <button type="button" disabled={current && Boolean(plan)} onClick={()=>prepare(kind)}>{retiring ? "폐기 영향 조회" : "축소 내용 확인"}</button>
        </div>
        {current && busy && <p id={busyId} role="status">{title} 요청을 처리하고 있습니다.</p>}
        {plan?.kind===kind && <section>
          <h3 ref={planHeading} tabIndex={-1}>{texture}</h3>
          {retiring ? <>
            <RecordGallery records={{title:"제거될 맵 배치",summary:plan.maps.reduce((n,m)=>n+m.removed,0)+"개 배치",
              columns:["맵","제거 수"],rows:plan.maps.map(m=>[m.map,m.removed])}}/>
            <p>{plan.storage===DATABASE_STORAGE?"원본 파일을 보존하고 DB에서 폐기합니다.":"원본과 생성 이력을 폐기 경로에 보존합니다."}</p></>:
            <p>{plan.before.join(" × ")} px → 긴 변 {plan.request.size}px</p>}
          <div className="billboard-lifecycle-row">
            <button type="button" onClick={confirm}>{retiring ? "확인한 에셋 폐기" : "원본 축소 저장"}</button>
            <button type="button" onClick={()=>{restoreFocus.current=true;setPlan(null);}}>취소</button>
          </div>
        </section>}
        {current && message && <p ref={status} tabIndex={-1} role="alert">{message}</p>}
      </fieldset>
    </GeneratorSectionCard>;
  }
  return <>{renderCard(billboardActionKinds.resize,"원본 해상도")}{renderCard(billboardActionKinds.retire,"에셋 폐기")}</>;
}
