import { generationStatus, observationStatus } from './generationIds.mjs';
import { managementCommandIds, managementServiceIds } from './managementIds.mjs';
import {generationSourceStatusCommand} from "./generationSourceStatusCommand.mjs";
import React, {useCallback, useEffect, useId, useRef, useState} from "react";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {canDeleteHistoryJob,formatCleanupResult,validCleanupResult} from "./formatCleanupResult.mjs";
import GeneratorJobControls from "./GeneratorJobControls.jsx";
import {JobPriority} from "./QueuePriority.jsx";
import {useLiveRefresh} from "./LiveRefresh.jsx";
import JobIdentifier from "./JobIdentifier.jsx";
import {requestErrorMessage} from "./requestError.mjs";
import {ReviewLayout,ReviewActions} from "./ReviewLayout.jsx";

function statusCommand(service) {
  if (service === managementServiceIds.promptTranslation) return null;
  return generationSourceStatusCommand(service);
}
async function readState(service,id,signal) {
  const command=statusCommand(service);
  if (!command) {
    const result=await untilAborted(managementCommand(service,managementCommandIds.translationStatus,{id},{signal}),signal);
    if (result.id!==id || typeof result.status?.status!=="string") throw new Error("작업 상태가 선택 대상과 일치하지 않습니다.");
    return result.status.status;
  }
  const result=await untilAborted(managementCommand(managementServiceIds.hermesAgent,command,{service,job_id:id},{signal}),signal);
  if (result.service!==service || result.job_id!==id || typeof result.job?.status!=="string")
    throw new Error("작업 상태가 선택 대상과 일치하지 않습니다.");
  return result.job.status;
}

export default function SelectedHistoryDeletion({service,id,tag,resumeSummary,onDeleted,onJobStatus,onControlRefresh,allowPriority=false}) {
  return <SelectedHistoryDeletionForJob key={JSON.stringify([service,id])} service={service} id={id} tag={tag} resumeSummary={resumeSummary} onDeleted={onDeleted} onJobStatus={onJobStatus} onControlRefresh={onControlRefresh} allowPriority={allowPriority}/>;
}

export function QueueJobControls({service,id,queued}) {
  return <SelectedHistoryDeletionForJob key={service+"/"+id} service={service} id={id} allowPriority={queued} controlsOnly/>;
}

function SelectedHistoryDeletionForJob({service,id,tag,resumeSummary,onDeleted,onJobStatus,onControlRefresh,allowPriority=false,controlsOnly=false}) {
  const mounted=useRef(false),deleteButton=useRef(null),reviewRef=useRef(null);
  const priorityHelp=useId(),deleteHelp=useId(),confirmHelp=useId();
  const [state,setState]=useState(null),[error,setError]=useState("");
  const [revision,setRevision]=useState(0);
  const [controlActive,setControlActive]=useState(false),[priorityActive,setPriorityActive]=useState(false);
  const [review,setReview]=useState(false),[ack,setAck]=useState(false),[busy,setBusy]=useState(false);
  const musicHistory=!controlsOnly && service===managementServiceIds.musicMinimax;
  const showPriority=allowPriority && (!musicHistory || state===generationStatus.queued);
  const showDelete=!controlsOnly && (!musicHistory || canDeleteHistoryJob(state) || review || busy);
  const live=useLiveRefresh(()=>setRevision(value=>value+1),!busy && [generationStatus.queued,generationStatus.running].includes(state));
  const setDeleteButton=useCallback(node=>{deleteButton.current=node;live.ref(node);},[live.ref]);
  useEffect(()=>{
    let active=true,timedOut=false;
    const controller=new AbortController();
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    mounted.current=true;setError("");
    async function read(){
      try {
        const current=await readState(service,id,controller.signal);
        if (!active) return;
        setState(current);setError("");onJobStatus?.(id,current);
      } catch(problem) {if(active){setState(null);setError(timedOut ? "작업 상태 조회 시간이 초과됐습니다. 다시 확인하세요." : problem instanceof TypeError ? "작업 상태를 조회할 수 없습니다. 연결을 확인하고 다시 시도하세요." : problem?.message || "작업 상태를 확인할 수 없습니다. 다시 확인하세요.");}}
      finally{clearTimeout(timeout);}
    }
    read();return ()=>{active=false;mounted.current=false;clearTimeout(timeout);controller.abort();};
  },[service,id,revision,onJobStatus]);
  function cancelReview() {
    if (busy) return;
    setReview(false);
    setAck(false);
    requestAnimationFrame(()=>deleteButton.current?.focus());
  }
  async function remove(){
    if (!review || !ack || !canDeleteHistoryJob(state) || busy) return;
    setBusy(true);setError("");
    let deleteStarted=false;
    try {
      const controller=new AbortController();let timedOut=false;
      const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
      let current;
      try{current=await readState(service,id,controller.signal);}
      catch(problem){if(timedOut)throw new Error("삭제 전 상태 조회 시간이 초과됐습니다. 다시 확인하세요.");throw problem;}
      finally{clearTimeout(timeout);}
      if (!canDeleteHistoryJob(current)) throw new Error("작업이 종료 상태가 아닙니다. 상태를 다시 확인하세요.");
      if (!mounted.current) return;
      deleteStarted=true;
      const result=await managementCommand(service,managementCommandIds.historyDelete,{id});
      if (!validCleanupResult(result,true))
        throw new Error("삭제 응답을 확인할 수 없습니다.");
      onDeleted(id,formatCleanupResult(result,{id,tag}));
    } catch(problem){setState(null);setError((problem?.message ? requestErrorMessage(problem) : "요청 결과를 확인할 수 없습니다.")+(deleteStarted ? " · 삭제 결과가 불확실하면 이력을 다시 조회하세요." : " · 삭제 요청은 전송하지 않았습니다."));setReview(false);setAck(false);}
    finally{setBusy(false);}
  }
  return <section ref={controlsOnly ? live.ref : undefined} className="history-selected-actions" aria-label="선택 작업 관리">
    {controlsOnly && <p className="history-action-detail" role="status">작업 상태 · {({queued:"대기",running:"실행 중",completed:"완료",paused:"일시 정지",cancelled:"취소",failed:"실패"})[state] || state || (error?"확인 실패":"조회 중")}</p>}
    <GeneratorJobControls resumeSummary={resumeSummary} service={service} id={id} state={state} showLog={controlsOnly} showUnavailable={!controlsOnly} resumeEnabled disabled={busy || review || priorityActive} onInteractionChange={setControlActive} onResumeAccepted={status=>{
        setState(status);
        onJobStatus?.(id,status);
      }}
      refresh={()=>{setRevision(value=>value+1);onControlRefresh?.(id);}}
      renderPriority={showPriority ? controlsDisabled=>state === generationStatus.queued ?
        <JobPriority inline disabled={busy || review || controlActive} onInteractionChange={setPriorityActive} key={service+"/"+id} service={service} id={id} call={(command,payload)=>managementCommand(managementServiceIds.hermesAgent,"hermes-"+command,payload)}/> :
        <button className="history-action-priority" type="button" disabled aria-describedby={priorityHelp}>우선 실행 검토</button> : null}/>
    {showPriority && <p className="history-action-detail" id={priorityHelp}>{state===null ? "현재 작업 상태를 확인해야 우선 실행을 검토할 수 있습니다." : state===generationStatus.queued ? "대기 순서는 검토할 때 다시 확인합니다." : "우선 실행은 대기 중인 작업에서 사용할 수 있습니다."}</p>}
    {showDelete && <>
    <button ref={setDeleteButton} className="history-action-delete" type="button" disabled={busy || review || controlActive || priorityActive || !canDeleteHistoryJob(state)} aria-describedby={deleteHelp} onClick={()=>{setReview(true);setAck(false);requestAnimationFrame(()=>reviewRef.current?.focus());}}>선택 이력 삭제 검토</button>
    <p className="history-action-detail" id={deleteHelp}>{busy ? "삭제 요청을 처리하고 있습니다." : review ? "삭제 확인을 마치거나 취소하세요." : controlActive || priorityActive ? "열린 작업 제어를 마치거나 취소하세요." : state===null ? "선택 작업의 상태를 확인할 수 있어야 삭제할 수 있습니다." : canDeleteHistoryJob(state) ? "삭제 전에 대상과 범위를 확인합니다." : state===generationStatus.canceled ? "이 취소 상태는 현재 이력 정리에서 지원하지 않아 삭제할 수 없습니다." : state===observationStatus.unknown ? "기록된 작업 상태를 확인할 수 없어 삭제할 수 없습니다." : "종료된 작업만 삭제할 수 있습니다. 종료 후 다시 확인하세요."}</p>
    </>}
    {error && <div className="history-action-detail"><p role="alert">{error}</p>
      <button type="button" disabled={busy} onClick={event=>{event.currentTarget.closest(".generator-history-item")?.querySelector(".history-item-toggle")?.focus();setRevision(value=>value+1);}}>작업 상태 다시 확인</button></div>}
    {!controlsOnly && review && <ReviewLayout ref={reviewRef} onCancel={cancelReview} label="선택 이력 삭제 확인" className="history-action-detail history-confirmation ui-focus-target">
      <p>{service} · 선택 작업 1건 영구 삭제</p>
      {tag?.trim() && <strong>{tag}</strong>}
      <JobIdentifier id={id} compact/>
      <p>작업 폴더의 입력 사본·중간 산출물·결과·모든 실행 시도의 요청·상태·로그와 이력 기록을 삭제하며 복구할 수 없습니다. 외부 원본과 등록된 에셋은 보존합니다.</p>
      <label><input type="checkbox" checked={ack} disabled={busy} onChange={e=>setAck(e.target.checked)}/>삭제 범위와 복구 불가를 확인했습니다.</label>
      {(busy || !ack || !canDeleteHistoryJob(state)) && <p id={confirmHelp}>{busy ? "삭제 요청을 처리하고 있습니다." : !canDeleteHistoryJob(state) ? "종료된 작업 상태를 다시 확인하세요." : "삭제 범위와 복구 불가를 확인해 주세요."}</p>}
      <ReviewActions><button type="button" disabled={busy} onClick={cancelReview} title="삭제 취소 (Esc)">삭제 취소</button>
      <button type="button" disabled={busy || !ack || !canDeleteHistoryJob(state)} aria-describedby={busy || !ack || !canDeleteHistoryJob(state) ? confirmHelp : undefined} onClick={remove}>{busy ? "삭제 처리 중…" : "확인한 이력 영구 삭제"}</button></ReviewActions>
    </ReviewLayout>}
  </section>;
}
