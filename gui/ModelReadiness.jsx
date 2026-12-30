import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import React, {useEffect,useId,useRef,useState} from "react";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";
import ModelInventory from "./ModelInventory.jsx";
import {startModelReadinessPoller} from "./modelReadinessPoller.mjs";

import {MODEL_LICENSE_SUFFIX, MODEL_VERIFICATION_MISSING, MODEL_VERIFICATION_PENDING, modelPrepareReason, modelReadinessPollDelay, validModelReadiness} from './modelReadinessRules.mjs';
export {modelPrepareReason, modelReadinessPollDelay, validModelReadiness};

function modelDownloadLabel(service, status) {
  if (status?.license_only || service.endsWith(MODEL_LICENSE_SUFFIX)) return "라이선스 문서 다운로드";
  if (service !== managementServiceIds.minimaxH3Int8Encoder) return "모델 다운로드 · 이어받기";
  return status?.verification_status === MODEL_VERIFICATION_MISSING
    ? "Samba 백업에서 복원"
    : "인코더 SHA-256 검증";
}

export function ModelDownloadButton({sending,reason,reasonId,onPrepare,label="모델 다운로드 · 이어받기"}) {
  return <><button type="button" disabled={Boolean(reason)} aria-describedby={reason ? reasonId : undefined} onClick={onPrepare}>
    {sending?"접수 중…":label}
  </button>{reason && <p id={reasonId}>{reason}</p>}</>;
}

export function modelReadinessText(service,status,error,hasStatusSummary=false) {
  let text="모델 상태 확인 중…";
  if(error) text="모델 상태 조회 실패 · "+error;
  else if(status) {
    if(status.license_only) return "라이선스 문서 · "+status.message;
    if(service===managementServiceIds.lightx2vRuntime) return status.message;
    const ready=service === managementServiceIds.minimaxH3Int8Encoder ? status.ready : (status.generation_ready ?? status.ready);
    if(hasStatusSummary) {
      text=status.message.replace(/^(?:모델 파일 준비 완료 · |모델 준비 필요: )/,"");
      if(!ready && status.missing?.length) text="준비가 필요한 파일 · "+status.missing.join(", ");
    } else if(status.verification_status === MODEL_VERIFICATION_PENDING) text="모델 파일 검증 중 · "+status.message;
    else {
      const fileOnly = [
        managementServiceIds.minimaxH3Int8Encoder,
        ...(status.generation_ready==null ? [managementServiceIds.animationGpt] : []),
        managementServiceIds.writerAgent,
      ].includes(service);
      const summary = fileOnly
        ? (ready ? "모델 파일 준비 완료" : "모델 파일 준비 필요")
        : (ready ? "생성 준비 완료" : "모델 준비 필요");
      text = summary + " · " + status.message;
    }
  }
  return text;
}

export function ModelReadinessMessage({service,status,error,hasStatusSummary=false,id}) {
  const text=modelReadinessText(service,status,error,hasStatusSummary);
  return <p id={id} role={error ? "alert" : "status"}>{text}</p>;
}

export default function ModelReadiness(props) {
  return <ModelReadinessForService key={props.service} {...props}/>;
}

function ModelReadinessForService({service, modelManagementService=service, manage=false, hasStatusSummary=false, onStatus, onError, session:sessionOverride}) {
  const session=sessionOverride ?? new URLSearchParams(location.search).get("session");
  const modelQuery=new URLSearchParams({model:modelManagementService,...(session?{session}:{})});
  const [revision,setRevision]=useState(0);
  const [status,setStatus]=useState(null);
  const [checkedAt,setCheckedAt]=useState(null);
  const [error,setError]=useState("");
  const [sending,setSending]=useState(false);
  const [checking,setChecking]=useState(true);
  const [notice,setNotice]=useState(""),[noticeError,setNoticeError]=useState(false);
  const preparing=useRef(false),readiness=useRef({status:null,error:"",checking:true}),poller=useRef(null);
  const sectionRef=useRef(null);
  const reasonId=useId(),pendingId=useId();
  useEffect(()=>{
    if(preparing.current)return;
    readiness.current={status:null,error:"",checking:true};setError("");onError?.("");
    const stop=startModelReadinessPoller({
      initialRetryDelay:manage ? 30000 : null,
      validate:validModelReadiness,
      delayForStatus:next=>modelReadinessPollDelay(next,manage),
      onStart:()=>{readiness.current.checking=true;readiness.current.status=null;setChecking(true);onStatus?.(null);},
      read:async signal=>{
        if (manage) {
          const response=await fetch("/management/assistant/model-readiness/"+encodeURIComponent(service), {cache:"no-store",signal});
          if (!response.ok) throw new Error("모델 준비 상태를 조회할 수 없습니다.");
          try{return await response.json();}
          catch(problem){signal.throwIfAborted();throw new Error("모델 준비 상태 응답을 확인할 수 없습니다. 다시 확인하세요.");}
        }
        return managementCommand(service,managementCommandIds.modelStatus,{},{signal});
      },
      onSuccess:next=>{
        readiness.current.status=next;readiness.current.error="";setStatus(next);setCheckedAt(new Date());setError("");onStatus?.(next);onError?.("");
      },
      onFailure:(problem,timedOut)=>{const message=timedOut ? "모델 상태 조회 시간이 초과됐습니다. 다시 확인하세요." : requestErrorMessage(problem);readiness.current.status=null;readiness.current.error=message;onStatus?.(null);setError(message);onError?.(message);},
      onFinish:()=>{readiness.current.checking=false;setChecking(false);},
    });
    poller.current=stop;
    return ()=>{stop();if(poller.current===stop)poller.current=null;};
  },[service,revision,manage,onStatus,onError]);
  async function prepare() {
    const current=readiness.current;
    if(preparing.current || modelPrepareReason(current.status,current.error,false,current.checking))return;
    const restoreFocus=sectionRef.current?.contains(document.activeElement);
    preparing.current=true;setSending(true);
    poller.current?.();poller.current=null;
    setNotice("");setNoticeError(false);
    const controller=new AbortController();let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    try {
      const target=current.status.prepare_request;
      await untilAborted(managementCommand(target.service,target.command,target.payload,{signal:controller.signal}),controller.signal);
      setNotice("모델 준비 요청을 보냈습니다. 현재 준비 상태를 확인하세요.");
    } catch(problem) {
      setNoticeError(true);
      setNotice("모델 준비 요청의 접수 결과를 확인하지 못했습니다. 다시 요청하기 전에 준비 상태와 다운로드 이력을 확인하세요. · "+(timedOut ? "응답 시간이 초과됐습니다." : requestErrorMessage(problem)));
    } finally {
      clearTimeout(timeout);
      readiness.current.status=null;readiness.current.checking=true;setStatus(null);setChecking(true);
      preparing.current=false;setSending(false);
      setRevision(value=>value+1);
      if(restoreFocus)requestAnimationFrame(()=>{if(document.activeElement===document.body)sectionRef.current?.focus({preventScroll:true});});
    }
  }
  function refreshReadiness(){
    if(readiness.current.checking || preparing.current)return;
    readiness.current.checking=true;setChecking(true);setRevision(value=>value+1);
  }
  const prepareReason=modelPrepareReason(status,error,sending,checking);
  return <section ref={sectionRef} className="model-readiness" tabIndex={-1} aria-label="모델 준비 상태">
    <ModelReadinessMessage service={service} status={status} error={error} hasStatusSummary={hasStatusSummary} id={checking && !status && !sending ? pendingId : undefined}/>
    {checkedAt && <p>마지막 조회 성공 · {checkedAt.toLocaleString("ko-KR")}</p>}
    {error && status && <><p>아래는 마지막 조회 결과입니다. 준비 상태를 다시 확인하기 전에는 작업에 사용할 수 없습니다.</p><ModelReadinessMessage service={service} status={status} hasStatusSummary={hasStatusSummary}/></>}
    {sending ? <p id={pendingId} role="status">모델 준비 요청을 접수하고 있습니다.</p> : checking && status && <p id={pendingId} role="status">모델 준비 상태를 다시 확인하고 있습니다. 위 상태는 마지막 조회 결과입니다.</p>}
    <button type="button" aria-disabled={checking || sending} aria-describedby={checking || sending ? pendingId : undefined} onClick={refreshReadiness}>{sending ? "준비 요청 접수 중…" : checking ? "모델 준비 상태 확인 중…" : "모델 준비 상태 확인"}</button>
    {manage && <>
      <ModelDownloadButton sending={sending} reason={prepareReason} reasonId={reasonId} onPrepare={prepare} label={modelDownloadLabel(service, status)}/>
      {notice && <p role={noticeError ? "alert" : "status"}>{notice}</p>}
    </>}
    <ModelInventory service={modelManagementService}/>
    {!manage && <a href={"/management/frame/model-management/?"+modelQuery}>모델 관리로 이동</a>}
  </section>;
}
