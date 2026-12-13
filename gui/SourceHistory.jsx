import {HistoryImage} from "./GeneratorHistory.jsx";
import {useHistorySummaries} from "./useHistorySummaries.js";
import HistoryCleanup from "./HistoryCleanup.jsx";
import JobIdentifier from "./JobIdentifier.jsx";
import JobStatus from "./JobStatus.jsx";
import KimodoFrames from "./KimodoFrames.jsx";
import WriterActions from "./WriterActions.jsx";
import WriterResult from "./WriterResult.jsx";
import MediaJobResult from "./MediaJobResult.jsx";
import React, {useEffect, useId, useRef, useState} from "react";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {latestRequest} from "./latestRequest.mjs";
import {validSourceHistoryPage} from "./sourceHistoryPage.mjs";
import {orderHistorySources} from "./historySourceOrder.mjs";
import {focusGeneratorRegion} from "./GeneratorSectionNavigation.jsx";

function audioResultLabel(summary,unavailable){
  if(summary?.audio_available===true)return "WAV 오디오 결과";
  if(summary?.audio_available===false)return "오디오 결과 없음";
  return summary || unavailable ? "오디오 확인 불가" : "오디오 확인 중";
}

export function HistoryPage({source, choose, session, initialJob="", label=source.service}) {
  const [selectedJob,setSelectedJob]=useState(initialJob);
  const selectionEpoch=useRef(0);
  function selectJob(id){selectionEpoch.current++;setSelectedJob(id);}
  const [query,setQuery]=useState("");
  const [filter,setFilter]=useState("");
  const [page,setPage]=useState(null);
  const [receivedAt,setReceivedAt]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const busyId=useId(),filterChangedId=useId();
  const request=useRef(null),controllerRef=useRef(null);
  const resultRef=useRef(null),resultTrigger=useRef(null),resultFocusFrame=useRef(null);
  const listRef=useRef(null),focusList=useRef(false),failedPageTrigger=useRef(null),searchRef=useRef(null);
  if(!request.current)request.current=latestRequest();
  useEffect(()=>()=>{request.current.invalidate();controllerRef.current?.abort();if(resultFocusFrame.current!==null)cancelAnimationFrame(resultFocusFrame.current);},[]);
  const mediaKind=source.result_kind;
  const writer=source.service==="writer-agent";
  const kimodo=source.service==="kimodo";
  const hasMediaSummary=["flux","audio","video"].includes(mediaKind) || source.service==="minimax-h3-image";
  const {summaries,summaryVersion,summaryNotice}=useHistorySummaries(source.service,hasMediaSummary ? page : null);
  const hasResult=source.result_path || mediaKind || writer || kimodo;
  function focusResult(){resultRef.current?.focus({preventScroll:true});resultRef.current?.scrollIntoView({block:"start",inline:"nearest"});}
  useEffect(()=>{if(selectedJob && (mediaKind || writer || kimodo) && resultTrigger.current && (document.activeElement===document.body || document.activeElement===resultTrigger.current))focusResult();},[selectedJob,mediaKind,writer,kimodo]);
  useEffect(()=>{if(focusList.current && page && listRef.current){focusList.current=false;if(document.activeElement===document.body){listRef.current.focus({preventScroll:true});listRef.current.scrollIntoView({block:"start",inline:"nearest"});}}},[page]);
  useEffect(()=>{if(!busy && error && failedPageTrigger.current){const target=failedPageTrigger.current;failedPageTrigger.current=null;if(document.activeElement===document.body && target.isConnected)target.focus();}},[busy,error]);
  function closeResult(){const restore=resultRef.current?.contains(document.activeElement),origin=resultTrigger.current;selectJob("");const epoch=selectionEpoch.current;if(resultFocusFrame.current!==null)cancelAnimationFrame(resultFocusFrame.current);if(restore)resultFocusFrame.current=requestAnimationFrame(()=>{resultFocusFrame.current=null;const target=origin?.isConnected && !origin.matches(':disabled') ? origin : searchRef.current;if(epoch===selectionEpoch.current && document.activeElement===document.body && target?.isConnected && !target.matches(':disabled'))target.focus();});}
  function openResult(id,event){resultTrigger.current=event.currentTarget;if(selectedJob===id)focusResult();else selectJob(id);}
  async function load(offset,snapshot,navigate=false,trigger=null,search=query.trim()) {
    const selectionAtStart=selectionEpoch.current;
    const token=request.current.start();
    controllerRef.current?.abort();
    const controller=new AbortController();controllerRef.current=controller;
    let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setBusy(true);
    setError("");
    try {
      const payload={service:source.service,query:search,offset,limit:10};
      if(snapshot) payload.snapshot=snapshot;
      const result=await untilAborted(managementCommand("hermes-agent",source.command,payload,{signal:controller.signal}),controller.signal);
      if(!validSourceHistoryPage(result,source.service,offset,snapshot))throw new Error("이력 페이지를 확인할 수 없습니다. 다시 조회하세요.");
      if(request.current.isCurrent(token)){const unchanged=selectionEpoch.current===selectionAtStart;focusList.current=navigate && unchanged;setPage(result);setReceivedAt(new Date());setFilter(payload.query);}
    } catch(problem) {if(request.current.isCurrent(token)){failedPageTrigger.current=navigate ? trigger : null;setError((timedOut ? "이력 조회 시간이 초과됐습니다. 다시 조회하세요." : problem instanceof TypeError ? "이력 서버에 연결하지 못했습니다. 연결 상태를 확인한 후 다시 조회하세요." : problem?.message || "이력을 조회하지 못했습니다. 다시 조회하세요.")+(page ? (page.records.length ? " · 이전 조회 결과를 유지합니다." : " · 마지막 조회에서 표시할 이력이 없었습니다.") : ""));}}
    finally {clearTimeout(timeout);if(controllerRef.current===controller)controllerRef.current=null;if(request.current.isCurrent(token))setBusy(false);}
  }
  function cleaned(message){setNotice(message);selectJob("");load(0,undefined,false,null,filter);}
  return <>{busy && <p id={busyId} role="status">이력을 조회하고 있습니다. 조회가 끝나면 작업을 계속할 수 있습니다.</p>}<fieldset disabled={busy} aria-describedby={busy ? busyId : undefined}>
    <legend className="generator-visually-hidden">{label} 이력과 작업</legend>
    {writer && <WriterActions onHistory={()=>{if(searchRef.current?.isConnected && !searchRef.current.matches(':disabled'))focusGeneratorRegion(searchRef.current);}} onAccepted={id=>{resultTrigger.current=null;selectJob(id);setNotice(id+" 작가 작업을 접수했습니다.");}}/>}
      {selectedJob && writer && <div ref={resultRef} tabIndex={-1} aria-label="선택한 이력 결과"><button type="button" onClick={closeResult}>결과 닫기</button><WriterResult key={selectedJob} id={selectedJob} onDeleted={id=>{setNotice(id+" 실행 기록을 휴지통으로 옮겼습니다.");selectJob("");load(0,undefined,false,null,filter);}}/><button type="button" onClick={closeResult}>결과 닫기</button></div>}
    <label>작업 ID 검색 <input ref={searchRef} maxLength={80} value={query} onChange={event=>{request.current.invalidate();controllerRef.current?.abort();setBusy(false);setQuery(event.target.value);setError("");}} onKeyDown={event=>{if(event.key==="Enter" && !event.nativeEvent.isComposing && event.nativeEvent.keyCode!==229){event.preventDefault();load(0,undefined,true,event.currentTarget);}}}/></label>
    <button onClick={event=>load(0,undefined,true,event.currentTarget)}>{busy?"조회 중…":"이력 조회"}</button>
    {query && <button type="button" onClick={()=>{request.current.invalidate();controllerRef.current?.abort();setQuery("");setError("");searchRef.current?.focus();}}>검색어 지우기</button>}
    {error && <p role="alert">{error}</p>}
    {page && !busy && query.trim()!==filter && <p id={filterChangedId} role="status">검색어가 변경되었습니다. {page.records.length ? "아래는 이전 검색 결과입니다." : "이전 검색에는 표시할 이력이 없었습니다."} 이력 조회를 눌러 적용하세요.</p>}
    {notice && <p role="status">{notice}</p>}
    {page && <>
      <section ref={listRef} tabIndex={-1} aria-label={source.service+" 생성 이력"}><strong>{label} 생성 이력</strong>
        <p>화면 수신 시각 · {receivedAt?.toLocaleString("ko-KR")}</p>
        <p>{filter ? <>검색어 · <strong>{filter}</strong></> : "검색 조건 · 전체 이력"}</p>
        <p>전체 {page.total}건 · 조회 {page.records.length}건 · 확인 불가 {page.unavailable_count}건</p>
        <button type="button" onClick={()=>{searchRef.current?.focus({preventScroll:true});searchRef.current?.scrollIntoView({block:"center",inline:"nearest"});}}>검색 조건으로 이동</button>
        {(page.offset>0 || page.next_offset!=null) && <nav className="ui-action-row" aria-label="생성 이력 페이지">
          {page.offset>0 && <button disabled={query.trim()!==filter} aria-describedby={query.trim()!==filter ? filterChangedId : undefined} onClick={event=>load(Math.max(0,page.offset-10),page.snapshot,true,event.currentTarget)}>이전 이력</button>}
          {page.next_offset!=null && <button disabled={query.trim()!==filter} aria-describedby={query.trim()!==filter ? filterChangedId : undefined} onClick={event=>load(page.next_offset,page.snapshot,true,event.currentTarget)}>다음 이력</button>}
        </nav>}
        {page.records.length===0 && <div><p>{busy || error || query.trim()!==filter ? "마지막 조회에서 표시할 이력이 없었습니다." : filter ? "검색 조건에 맞는 이력이 없습니다." : "조회된 이력이 없습니다."}</p>{filter && <button type="button" onClick={event=>{setQuery("");load(0,undefined,true,event.currentTarget,"");}}>전체 이력 보기</button>}</div>}
        <div className="session-job-list source-history-list">{page.records.map(record=><article className="session-job" key={record.id}>
          <div className="session-job-heading"><JobIdentifier id={record.id} compact/><div className="source-history-recorded-status"><small>기록 상태</small><JobStatus state={record.recorded_status}/></div></div>
          {mediaKind==="image" && !hasMediaSummary && <p>이미지는 결과 보기에서 확인하세요.</p>}
          {hasMediaSummary && (mediaKind==="audio"
            ? <p>{audioResultLabel(summaries[record.id],summaryNotice || !/^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(record.id))}</p>
            : <HistoryImage service={source.service} record={record} summary={summaries[record.id]} unavailable={Boolean(summaryNotice)} revision={summaryVersion}/>)}
          <div className="session-job-actions"><button type="button" aria-label={record.id+" 작업을 대화에 추가"} onClick={()=>choose(source.service+" 작업",record.id)}>대화에 추가</button>
            {hasResult && <>
              {kimodo && <a href={"/management/assistant/kimodo/?"+new URLSearchParams({restore:record.id,...(session?{session}:{})})}>입력 재사용</a>}
              {kimodo && <button aria-label={record.id+(record.recorded_status==="completed"?" 원본 프레임 보기":" 작업 상태 보기")} aria-expanded={selectedJob===record.id} onClick={event=>openResult(record.id,event)}>{record.recorded_status==="completed"?"원본 프레임 보기":"작업 상태 보기"}</button>}
              {(mediaKind || writer) && <button aria-label={record.id+" 결과 보기"} aria-expanded={selectedJob===record.id} onClick={event=>openResult(record.id,event)}>결과 보기</button>}
              {source.result_path && <a aria-label={record.id+" 작업 열기"} href={source.result_path+"?"+new URLSearchParams({job:record.id,...(session?{session}:{})})}>작업 열기</a>}
            </>}
          </div>
        </article>)}</div>
      </section>

      {selectedJob && mediaKind && <div ref={resultRef} tabIndex={-1} aria-label="선택한 이력 결과"><button type="button" onClick={closeResult}>결과 닫기</button><MediaJobResult kind={mediaKind} key={selectedJob} service={source.service} id={selectedJob}>
        {job=>mediaKind!=="character" && job?.status==="completed" && job.result_status==="available" && job.file_observation!=="unavailable" &&
          <button onClick={()=>choose(source.service+" 생성 결과",selectedJob)}>이 결과를 대화 입력에 추가</button>}
      </MediaJobResult><button type="button" onClick={closeResult}>결과 닫기</button></div>}
      <p>{page.note}</p>

    </>}
    {kimodo && (selectedJob ? <div ref={resultRef} tabIndex={-1} aria-label="선택한 이력 결과"><button type="button" onClick={closeResult}>결과 닫기</button><KimodoFrames key={selectedJob} id={selectedJob} choose={choose} onDeleted={cleaned}/><button type="button" onClick={closeResult}>결과 닫기</button></div> :
      <HistoryCleanup service="kimodo" onDeleted={cleaned}/>)}
  </fieldset></>;
}

export default function SourceHistory({choose, session, tools=[]}) {
  const [sources,setSources]=useState([]);
  const [selected,select]=useState("");
  const [error,setError]=useState("");
  const [loading,setLoading]=useState(true),[attempt,setAttempt]=useState(0);
  const serviceRef=useRef(null),retryRef=useRef(null),sectionRef=useRef(null),restoreFocus=useRef(false);
  useEffect(()=>{
    const controller=new AbortController();
    let active=true,timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setLoading(true);setError("");
    untilAborted(fetch("/management/assistant/history-services",{signal:controller.signal})
      .then(response=>{if(!response.ok)throw new Error("생성기 목록을 조회할 수 없습니다.");return response.json();}),controller.signal)
      .then(rows=>{if(!Array.isArray(rows) || rows.some(row=>!row || typeof row.service!=="string" || typeof row.command!=="string"))throw new Error("생성기 목록 형식을 확인할 수 없습니다.");if(!controller.signal.aborted){const ordered=orderHistorySources(rows);setSources(ordered);select(current=>ordered.some(row=>row.service===current) ? current : ordered[0]?.service || "");}})
      .catch(problem=>{if(active)setError(timedOut ? "이력 서비스 조회 시간이 초과됐습니다. 다시 시도하세요." : problem instanceof TypeError ? "이력 서비스에 연결하지 못했습니다. 연결 상태를 확인하세요." : problem?.message || "이력 서비스를 조회하지 못했습니다. 다시 시도하세요.");})
      .finally(()=>{clearTimeout(timeout);if(active)setLoading(false);});
    return ()=>{active=false;clearTimeout(timeout);controller.abort();};
  },[attempt]);
  useEffect(()=>{
    if(loading || !restoreFocus.current)return;
    restoreFocus.current=false;
    if(document.activeElement===document.body)(error ? retryRef : sources.length ? serviceRef : sectionRef).current?.focus();
  },[loading,error,sources]);
  const source=sources.find(row=>row.service===selected);
  function sourceLabel(row){
    const tool=tools.find(item=>item.id===row.service || item.id===row.service+"-generator");
    return tool && tool.label!==row.service ? tool.label+" · "+row.service : row.service;
  }
  return <section ref={sectionRef} tabIndex={-1} aria-label="생성 이력">
    {loading && <p role="status">이력 서비스를 조회하고 있습니다.{sources.length>0 && " 아래 목록은 마지막 조회 결과입니다."}</p>}
    {error && <div><p role="alert">{error}{sources.length>0 && " 아래 목록은 마지막 조회 결과입니다."}</p><button ref={retryRef} type="button" onClick={()=>{restoreFocus.current=true;setAttempt(value=>value+1);}}>다시 시도</button></div>}
    {!loading && !error && sources.length===0 && <p>조회할 수 있는 이력 서비스가 없습니다.</p>}
    {sources.length>0 && <label>이력 서비스 <select ref={serviceRef} value={selected} onChange={event=>select(event.target.value)}>
      {sources.map(row=><option key={row.service} value={row.service}>{sourceLabel(row)}{row.archived === true ? " · 이전 이력" : ""}</option>)}
    </select></label>}
    {source && <HistoryPage key={selected} source={source} label={sourceLabel(source)} session={session} choose={choose}/>}
  </section>;
}
