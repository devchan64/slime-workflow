import { generationStatus, observationStatus, statusSource } from './generationIds.mjs';
import { managementCommandIds, managementServiceIds } from './managementIds.mjs';
import {GalleryList, GalleryListItem} from "./GalleryCard.jsx";
import React,{useEffect,useId,useRef,useState} from "react";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {useLiveRefresh,LiveRefreshControl} from "./LiveRefresh.jsx";
import GenerationProgress from "./GenerationProgress.jsx";
import JobStatus from "./JobStatus.jsx";
import JobIdentifier from "./JobIdentifier.jsx";
import {validGenerationEstimate} from "./generationEstimate.mjs";
import {observedGenerationProgress,generationProgressSummary} from "./generationProgressModel.mjs";
import {validGeneratorHistoryPage} from "./generatorHistoryPage.mjs";
import {generationSourceStatusCommand} from "./generationSourceStatusCommand.mjs";
import {historyObserveRetry} from "./historyObserveRetry.mjs";

/** 저장된 이력과 읽기 전용 원본 상태로 현재 작업을 관측한다. */
// 순번을 조회하지 못해도 이미 확인한 작업 상태는 표시한다.
async function readQueueTicket(service,id,signal){
  try{
    const ticket=await untilAborted(managementCommand(managementServiceIds.hermesAgent,
      managementCommandIds.hermesPriorityPreview,{service,id},{signal}),signal);
    if(ticket?.service===service && ticket.job_id===id &&
      Number.isSafeInteger(ticket.queue_position) && Number.isSafeInteger(ticket.queue_count) &&
      ticket.queue_position>0 && ticket.queue_position<=ticket.queue_count)return ticket;
  }catch{
    // 작업이 실행으로 넘어간 경우 다음 갱신에서 다시 확인한다.
  }
  return null;
}

function QueueDetails({ticket}){
  const reason=typeof ticket?.wait_reason==='string' && ticket.wait_reason.trim();
  return <p><strong>{ticket ? `대기 순번 ${ticket.queue_position} / ${ticket.queue_count}` : '대기 순번 확인 중'}</strong> · 대기 사유 {reason || '확인 중'}</p>;
}

export default function ActiveGeneratorProgress(props){
  return <ActiveGeneratorProgressForService key={props.service} {...props}/>;
}

function ActiveGeneratorProgressForService({service,revision=0,onOpenResult,resultHref,children}){
  const loadingId=useId();
  const [records,setRecords]=useState(null),[error,setError]=useState(''),[refreshKey,refresh]=useState(0),[truncated,setTruncated]=useState(false),[checkedAt,setCheckedAt]=useState(null);
  const [loading,setLoading]=useState(true),refreshRef=useRef(null),restoreFocus=useRef(false),jobRefs=useRef(new Map()),refreshLock=useRef(true);
  useEffect(()=>{if(!loading && restoreFocus.current){restoreFocus.current=false;if(document.activeElement===document.body && refreshRef.current?.isConnected)refreshRef.current.focus();}},[loading]);
  function queueRefresh(manual=false){
    if(refreshLock.current)return;
    refreshLock.current=true;if(manual)restoreFocus.current=document.activeElement===refreshRef.current;
    setLoading(true);refresh(n=>n+1);
  }
  const live=useLiveRefresh(()=>queueRefresh(),true);
  useEffect(()=>{
    let active=true,deadline;const controller=new AbortController();
    async function read(){
      if(document.activeElement===refreshRef.current)restoreFocus.current=true;
      refreshLock.current=true;setLoading(true);
      deadline=setTimeout(()=>{controller.abort();if(active){refreshLock.current=false;setError('작업 상태 조회 시간이 초과됐습니다. 다시 조회하세요.');setLoading(false);}},25000);
      try{
        let offset=0,snapshot=null,total=null,next=null,rows=[],pages=0,missing=false,uncertain=false;const seen=new Set();
        do{
          const payload={limit:30,offset};if(snapshot)payload.snapshot=snapshot;
          const page=await historyObserveRetry(()=>managementCommand(service,managementCommandIds.historyObserve,payload,{signal:controller.signal}),controller.signal);
          if(!validGeneratorHistoryPage(page,offset,30,snapshot) || (total!==null && page.total!==total) || !Number.isSafeInteger(page.unavailable_count) || page.unavailable_count<0)throw new Error('작업 이력을 확인할 수 없습니다.');
          for(const row of page.records){
            if(!row ||
                typeof row.id!=='string' ||
                !/^[A-Za-z0-9_-]{1,80}$/.test(row.id) ||
                !Object.values(statusSource).includes(row.status_source) ||
                ![...Object.values(generationStatus), observationStatus.unknown].includes(row.recorded_status) ||
                seen.has(row.id))throw new Error('작업 이력을 확인할 수 없습니다.');
            seen.add(row.id);
          }
          if(!snapshot)snapshot=page.snapshot;
          if(total===null)total=page.total;
          missing ||= (page.unavailable_count || 0)>0;
          uncertain ||= page.records.some(row=>row.status_source!==statusSource.job || row.recorded_status===observationStatus.unknown);
          rows.push(...page.records.filter(row=>[generationStatus.running,generationStatus.queued].includes(row.recorded_status) && row.status_source===statusSource.job));
          next=page.next_offset;
          offset=next;pages++;
        }while(next!==null && pages<10);
        const results=new Array(rows.length);let cursor=0;
        async function readStatuses(){
          while(!controller.signal.aborted && cursor<rows.length){
            const index=cursor++,row=rows[index];
            try{
              const statusCommand=generationSourceStatusCommand(service);
              const response=await untilAborted(service===managementServiceIds.promptTranslation ? managementCommand(service,managementCommandIds.translationStatus,{id:row.id},{signal:controller.signal}) : managementCommand(managementServiceIds.hermesAgent,statusCommand,{service,job_id:row.id},{signal:controller.signal}),controller.signal);
              const job=service===managementServiceIds.promptTranslation ? (response?.id===row.id ? response.status : null) : (response?.service===service && response?.job_id===row.id ? response.job : null);
              if(!job || !Object.values(generationStatus).includes(job.status))throw new Error();
              const queuedEdit=service===managementServiceIds.minimaxH3Ref2va && job.status===generationStatus.queued;
              const ticket=queuedEdit ? await readQueueTicket(service,row.id,controller.signal) : null;
              results[index]={id:row.id,job,queuedEdit,ticket};
            }catch{results[index]={id:row.id,error:true};}
          }
        }
        await Promise.all(Array.from({length:Math.min(4,rows.length)},()=>readStatuses()));
        if(active && !controller.signal.aborted){
          const visibleResults=results.filter(item=>item.error || [generationStatus.running,generationStatus.queued].includes(item.job.status));
          const visibleIds=new Set(visibleResults.map(item=>item.id));
          for(const [id,node] of jobRefs.current)if(!visibleIds.has(id) && node.contains(document.activeElement))restoreFocus.current=true;
          setRecords(visibleResults);setTruncated(next!==null || missing>0 || uncertain);setCheckedAt(new Date());setError('');
        }
      }catch{if(active && !controller.signal.aborted)setError('작업 상태를 확인하지 못했습니다. 다시 조회하세요.');}finally{clearTimeout(deadline);if(active && !controller.signal.aborted){refreshLock.current=false;setLoading(false);}}
    }
    read();return()=>{active=false;refreshLock.current=false;clearTimeout(deadline);controller.abort();};
  },[service,revision,refreshKey]);
  const activeSummary=(loading && records!==null ? '조회 중 · ' : '')+(error ? '조회 실패 · 마지막 상태 확인 필요'+(records?.length ? ' · 마지막 작업 '+records.map(item=>item.id).join(', ') : '') : records===null ? '확인 중' : records.length===0 ? (truncated ? '일부 상태 확인 필요' : '진행 중인 작업 없음') : records.map(item=>{if(item.error)return `${item.id} 상태 확인 불가`;const progress=observedGenerationProgress(item.job);return `${item.id} ${item.job.status===generationStatus.running?'실행':'대기'}${progress ? ` · ${generationProgressSummary(progress,service)}` : ''}`;}).join(' · ') + (truncated ? ' · 일부 상태 확인 필요' : '')) + (checkedAt ? ` · 조회 ${checkedAt.toLocaleTimeString('ko-KR',{timeZone:'Asia/Seoul',hour12:false})}` : '');
  return <GeneratorSectionCard cardRef={live.ref} className="active-generator-progress" title="현재 생성 작업" summary={activeSummary} defaultOpen>
    {children}
    <div className="active-generator-progress-heading"><button ref={refreshRef} type="button" disabled={loading} aria-describedby={loading ? loadingId : undefined} onClick={()=>queueRefresh(true)}>{loading?'조회 중…':'상태 새로고침'}</button></div>
    {loading && <p id={loadingId} role="status">{records!==null ? (records.length ? '작업 상태를 다시 조회하고 있습니다. 아래는 마지막 조회 결과입니다.' : '작업 상태를 다시 조회하고 있습니다. 마지막 조회에서 표시할 진행 작업이 없었습니다.') : '작업 상태 확인 중…'}</p>}
    <LiveRefreshControl live={live} label="진행 상황 자동 갱신"/>
    {error && <p role="alert">{error}{records && (records.length ? ' 아래는 마지막 조회 결과입니다.' : ' 마지막 조회에서 표시할 진행 작업이 없었습니다.')}</p>}
    {truncated && <p role="status">일부 이력을 확인하지 못했습니다. 전체 이력에서 작업을 확인하세요.</p>}
    {records===null ? null : records.length===0 ? (!loading && !error && <p>{truncated ? '확인된 이력에 진행 중인 생성 작업이 없습니다.' : '진행 중인 생성 작업 없음'}</p>) : <GalleryList aria-label="진행 중인 생성 작업">{records.map(item=><GalleryListItem className="active-generator-job" key={item.id} itemRef={node=>{if(node)jobRefs.current.set(item.id,node);else jobRefs.current.delete(item.id);}}>
      <div className="active-generator-job-heading"><JobIdentifier id={item.id} compact/>{item.job && <JobStatus state={item.job.status}/>}{item.queuedEdit ? <QueueDetails ticket={item.ticket}/> : resultHref
        ? <a href={resultHref(item.id)} target="_blank" rel="noopener" aria-label={item.id+" 작업 결과 보기 (새 탭)"}>작업 결과 보기 (새 탭)</a>
        : <button type="button" aria-label={item.id+" 작업 결과 보기"} onClick={()=>onOpenResult(item.id)}>작업 결과 보기</button>}</div>
      {item.error ? <p role="alert">이 작업의 현재 상태를 확인하지 못했습니다.</p> : <GenerationProgress jobId={item.id} service={service} job={{...item.job,estimate:validGenerationEstimate(item.job.estimate)?item.job.estimate:null}} supportsProgress={service!==managementServiceIds.promptTranslation} showQueryTime={false} referenceTime={checkedAt}/>}
    </GalleryListItem>)}</GalleryList>}
  </GeneratorSectionCard>;
}
