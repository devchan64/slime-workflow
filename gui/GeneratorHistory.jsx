import {useHistorySummaries} from "./useHistorySummaries.js";
import VideoFileSize from "./VideoFileSize.jsx";
import JobStatus from "./JobStatus.jsx";
import GalleryPagination from "./GalleryPagination.jsx";
import GalleryToolbar from "./GalleryToolbar.jsx";
import GalleryIconButton from "./GalleryIconButton.jsx";
import GalleryCard,{GalleryDetailButton,GalleryLayout} from "./GalleryCard.jsx";
import React, {useEffect,useId,useRef,useState} from "react";
import {managementCommand,untilAborted} from "./managementCommand.js";
import SelectedHistoryDeletion from "./SelectedHistoryDeletion.jsx";
import {requestErrorMessage} from "./requestError.mjs";
import {historyInputSummary} from "./historyInputSummary.mjs";
import {validGeneratorHistoryPage} from "./generatorHistoryPage.mjs";
import {restoreLostFocus,visibleFocusTarget} from "./restoreLostFocus.mjs";
import HistoryInputPreview from "./HistoryInputPreview.jsx";
import HistoryTagEditor from "./HistoryTagEditor.jsx";
import {imageRetryUrl} from "./imageRetryUrl.mjs";
import {startVisibleImageLoadDeadline} from "./imageLoadDeadline.mjs";
import {historyObserveRetry} from "./historyObserveRetry.mjs";

function recordedTime(id) {
  const match=typeof id==="string" && id.match(/^(\d{4}-\d{2}-\d{2})_(\d{2})-(\d{2})-(\d{2})-/);
  return match ? `ID 시각 · ${match[1]} ${match[2]}:${match[3]}:${match[4]} (한국 시간)` : "";
}
const imageServices=new Set(["minimax-h3-image"]);
const videoServices=new Set(["minimax-h3-i2v","minimax-h3-ref2va","dwpose","kimodo"]);
function layeredQualityLabel(service,state,quality){
  if(service!=="qwen-image-layered")return null;
  if(["queued","running"].includes(state))return <span>입력 이미지</span>;
  if(state!=="completed" || !quality)return null;
  return <span>{quality.index===null ? `${quality.state} · 입력 이미지` : quality.manual ? "수동 지정" : quality.state}</span>;
}

function SeeThroughThumbnail({id,revision}){
  const [version,setVersion]=useState(0);
  const path=`/management/assistant/see-through/${encodeURIComponent(id)}/`;
  useEffect(()=>{
    const refresh=event=>{if(event.detail===path)setVersion(v=>v+1);};
    window.addEventListener("see-through-merge",refresh);
    return ()=>window.removeEventListener("see-through-merge",refresh);
  },[path]);
  const src=imageRetryUrl(path+"preview.png",revision+"-"+version);
  return <HistoryThumbnail key={src} src={src} alt="캐릭터 레이어 병합 미리보기"/>;
}

export function HistoryImage({service,record,summary,unavailable,revision=0}) {

  if(service==="see-through" && record.recorded_status==="completed"){
    return <SeeThroughThumbnail id={record.id} revision={revision}/>;
  }
  const isImage=imageServices.has(service), layered=service==="qwen-image-layered";
  const hasAttempt=videoServices.has(service) || layered;
  if(!isImage && !hasAttempt)return null;
  if(layered && ["queued","running"].includes(record.recorded_status)){
    const src=imageRetryUrl(`/management/assistant/layered-input-preview/${encodeURIComponent(record.id)}`,revision);
    return <HistoryThumbnail key={src} src={src} alt="레이어 분리 입력 이미지"/>;
  }
  if(layered && record.recorded_status!=="completed")return null;
  if(!summary)return <span className="history-card-image-placeholder">{unavailable || !/^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(record.id) ? "이미지 확인 불가" : "이미지 확인 중"}</span>;
  if((isImage && typeof summary.image_available!=="boolean") || (hasAttempt && (!Object.hasOwn(summary,"image_attempt") || (summary.image_attempt!==null && (typeof summary.image_attempt!=="string" || !/^[a-f0-9]{32}$/.test(summary.image_attempt))))))return <span className="history-card-image-placeholder">이미지 확인 불가</span>;
  const attempt=typeof summary.image_attempt==="string" && /^[a-f0-9]{32}$/.test(summary.image_attempt) ? summary.image_attempt : "";
  if((isImage && !summary.image_available) || (hasAttempt && !attempt))return <span className="history-card-image-placeholder">{["queued","running"].includes(record.recorded_status) ? "결과 준비 중" : "이미지 없음"}</span>;
  let src;
  if(layered)src=`/management/assistant/layered-preview/${encodeURIComponent(record.id)}/${attempt}?representative=${summary.quality?.index ?? "input"}`;
  else src=isImage ? `/${service}/jobs/${encodeURIComponent(record.id)}/result.png` : `/${service}/jobs/${encodeURIComponent(record.id)}/attempts/${attempt}/output-000.png`;
  const retrySrc=imageRetryUrl(src,revision);
  return <HistoryThumbnail key={retrySrc} src={retrySrc} alt={layered ? (summary.quality?.index===null ? `${summary.quality.state} · 입력 이미지` : "분리 결과 대표 레이어 미리보기") : "생성 결과 미리보기"}/>;
}

function HistoryThumbnail({src,alt}) {
  const [failed,setFailed]=useState(false);
  const image=useRef(null),cancelDeadline=useRef(null),settled=useRef(false);
  useEffect(()=>{
    if(settled.current)return;
    const cancel=startVisibleImageLoadDeadline(image.current,()=>{cancelDeadline.current=null;settled.current=true;setFailed("timeout");});
    cancelDeadline.current=cancel;
    return ()=>{cancel();if(cancelDeadline.current===cancel)cancelDeadline.current=null;};
  },[]);
  function finish(error){
    if(settled.current)return;
    settled.current=true;cancelDeadline.current?.();cancelDeadline.current=null;
    if(error)setFailed("error");
  }
  if(failed)return <span className="history-card-image-placeholder">{failed==="timeout" ? "미리보기 시간 초과" : "미리보기 실패"} · 이력 새로고침</span>;
  return <img ref={image} className="history-card-image" loading="lazy" decoding="async" src={src} alt={alt} onLoad={()=>finish(false)} onError={()=>finish(true)}/>;
}

export function HistoryPagination({page,query,filter,pageSize,hintId,onPage}) {
  const changed=query.trim()!==filter,previousDisabled=changed || !page.offset,nextDisabled=changed || page.next_offset==null;
  const hint=changed ? "변경한 검색어를 조회하면 페이지를 이동할 수 있습니다." : !page.offset && page.next_offset==null ? "표시할 다른 이력 페이지가 없습니다." : !page.offset ? "첫 번째 이력 페이지입니다." : page.next_offset==null ? "마지막 이력 페이지입니다." : "";
  return <GalleryPagination label="생성 이력 페이지" className="generator-history-pagination" hintId={hintId} hint={hint}
    count={`총 ${page.total}건 · 이번 조회 ${page.records.length}건`}
    range={`${page.records.length ? (page.offset+1)+"–"+(page.offset+page.records.length) : "0"} / ${page.total}건`}
    previous={{label:"이전 이력 페이지",disabled:previousDisabled,onClick:()=>onPage(Math.max(0,page.offset-pageSize))}}
    next={{label:"다음 이력 페이지",disabled:nextDisabled,onClick:()=>onPage(page.next_offset)}}/>;
}

export default function GeneratorHistory(props){
  return <GeneratorHistoryForService key={props.service} {...props}/>;
}

function GeneratorHistoryForService({service, statusCommand, restore, showInputs=Boolean(restore), inspectResult, openResult, renderResult, readJob, readJobWithSignal, allowPriority=false, onSelectedDeleted, card=false, resultId='', externalResultId='', onCloseResult, footer, renderSelectionAction, toggleResult=false, emptyMessage, emptySearchMessage}) {
  const resultPanelId=useId(),searchErrorId=useId(),paginationHintId=useId(),busyId=useId();
  const detailsRef=useRef(null),selectedRef=useRef(null),resultPanelRef=useRef(null),focusOpenedResult=useRef(false),focusTimer=useRef(null),historyEpoch=useRef(0),mounted=useRef(true);
  const layeredHistory = service === "qwen-image-layered";
  const bottomDetailRef = useRef(null);
  const detailTriggerRef = useRef(null);
  const [page,setPage]=useState(null);
  const [query,setQuery]=useState("");
  const searchRef=useRef(null);
  const inputReviewRef=useRef(null);
  const [filter,setFilter]=useState("");
  const appliedCondition = filter ? <>작업 ID 또는 태그 ‘<span style={{overflowWrap:"anywhere"}}>{filter}</span>’</> : "전체 이력";
  const [pageSize,setPageSize]=useState(10);
  const [selected,setSelected]=useState(null);
  const [job,setJob]=useState(null);
  const [busy,setBusy]=useState(false),[busyInSelection,setBusyInSelection]=useState(false);
  const pending=useRef(false);
  const [error,setError]=useState("");
  const [errorScope,setErrorScope]=useState("");
  const {summaries,summaryVersion,summaryNotice,updateHistoryTag,updateHistoryMarker}=useHistorySummaries(service,page);
  const [markerBusy,setMarkerBusy]=useState(null),[markerError,setMarkerError]=useState('');
  async function toggleHistoryMarker(record){
    if(markerBusy)return;
    const marked=!summaries[record.id]?.marked;
    setMarkerBusy(record.id);setMarkerError('');
    try{
      const response=await fetch('/management/history-marker',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({service,id:record.id,marked})});
      const result=await response.json();
      if(!response.ok || result.id!==record.id || result.marked!==marked)throw new Error(result.error || '마커를 저장하지 못했습니다.');
      updateHistoryMarker(record.id,marked);
    }catch(error){setMarkerError(error.message || '마커를 저장하지 못했습니다.');}
    finally{setMarkerBusy(null);}
  }
  useEffect(()=>{
    if(!layeredHistory || !page)return;
    const ids=page.records.filter(item=>["running","queued"].includes(item.recorded_status)).map(item=>item.id);
    if(!ids.length)return;
    const controller=new AbortController();
    let timer;
    async function refreshStatuses(){
      try{
        const response=await fetch("/management/history-summaries",{
          method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({service,ids}),signal:controller.signal
        });
        if(!response.ok)return;
        const {summaries}=await response.json();
        if(controller.signal.aborted || !summaries)return;
        const records=page.records.map(item=>{
          const status=summaries[item.id]?.layered_status;
          return status && status!==item.recorded_status ? {...item,recorded_status:status} : item;
        });
        if(records.some((item,index)=>item!==page.records[index])){
          setPage(current=>current===page ? {...page,records} : current);
        }
      }catch{
        // 일시적인 조회 실패 시 기존 카드와 선택을 유지하고 다음 주기에 재시도한다.
      }finally{
        if(!controller.signal.aborted)timer=setTimeout(refreshStatuses,5000);
      }
    }
    timer=setTimeout(refreshStatuses,5000);
    return ()=>{clearTimeout(timer);controller.abort();};
  },[layeredHistory,page,service]);
  const [resultLookup,setResultLookup]=useState(null);
  const [lookupRevision,retryLookup]=useState(0);
  const lookupRequest=useRef(null),listRequest=useRef(null),inputRequest=useRef(null);
  const inputScope=useRef(null);
  inputScope.current={service,resultId,externalResultId};
  function cancelInput(){
    const current=inputRequest.current;
    if(!current)return;
    inputRequest.current=null;current.superseded=true;current.controller.abort();
  }
  function cancelList(){
    const current=listRequest.current;
    if(!current)return;
    listRequest.current=null;current.superseded=true;current.controller.abort();
  }
  useEffect(()=>{mounted.current=true;return ()=>{mounted.current=false;cancelList();cancelInput();clearTimeout(focusTimer.current);focusTimer.current=null;};},[]);
  useEffect(()=>{cancelInput();},[service,resultId,externalResultId]);
  function cancelLookup(){
    const current=lookupRequest.current;
    if(!current)return;
    lookupRequest.current=null;current.cancel();
    setResultLookup({id:current.id,error:'자동 이력 찾기를 중단했습니다. 작업 결과를 직접 확인합니다.'});
  }
  function retryResultLookup(){
    focusOpenedResult.current=Boolean(resultPanelRef.current?.contains(document.activeElement));
    retryLookup(value=>value+1);
  }
  useEffect(()=>{
    if(!resultId){focusOpenedResult.current=false;return;}
    if(!focusOpenedResult.current || resultLookup?.id!==resultId || resultLookup.loading)return;
    const frame=requestAnimationFrame(()=>{focusOpenedResult.current=false;if(document.activeElement===document.body && resultPanelRef.current?.isConnected)resultPanelRef.current.focus();});
    return ()=>cancelAnimationFrame(frame);
  },[resultId,resultLookup]);
  useEffect(()=>{
    if(!resultId)return;
    cancelList();
    if(detailsRef.current)detailsRef.current.open=true;
    const visible=page?.records.find(record=>record.id===resultId);
    if(visible){setSelected(visible);setResultLookup({id:resultId});return;}
    let active=true,timedOut=false;
    const controller=new AbortController();
    const request={id:resultId,cancel:()=>{active=false;controller.abort();}};
    lookupRequest.current=request;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setResultLookup({id:resultId,loading:true});
    (async()=>{
      try{
        let result;
        for(let attempt=0;attempt<3;attempt++){
          try{result=await untilAborted(managementCommand(service,'history-observe',{limit:30,offset:0,query:resultId},{signal:controller.signal}),controller.signal);break;}
          catch(problem){if(controller.signal.aborted || attempt===2 || !requestErrorMessage(problem).includes('이력 조회가 이미 진행 중'))throw problem;await new Promise(resolve=>setTimeout(resolve,1000));if(!active)return;}
        }
        if(!validGeneratorHistoryPage(result,0,30))throw new Error('이력 응답을 확인할 수 없습니다.');
        if(!active)return;
        const match=result.records.find(record=>record.id===resultId);
        if(!match){setResultLookup({id:resultId,error:'이력에서 해당 작업을 찾지 못했습니다. 작업 결과를 직접 확인합니다.'});return;}
        setPage(result);setQuery(resultId);setFilter(resultId);setPageSize(30);setSelected(match);setJob(null);setResultLookup({id:resultId});
      }catch(problem){if(active)setResultLookup({id:resultId,error:'이력 조회 실패 · '+(timedOut?'조회 시간이 초과됐습니다.':requestErrorMessage(problem))+' · 작업 결과를 직접 확인합니다.'});}
      finally{clearTimeout(timeout);if(lookupRequest.current===request)lookupRequest.current=null;}
    })();
    return ()=>{if(lookupRequest.current===request)lookupRequest.current=null;active=false;clearTimeout(timeout);controller.abort();};
  },[resultId,service,lookupRevision]);
  useEffect(()=>{
    if(!resultId && detailsRef.current?.open && !page && !error)perform(()=>list(0,query.trim()));
  },[resultId]);
  async function perform(operation, scope="history") {
    if(pending.current)return;
    const epoch=historyEpoch.current;
    clearTimeout(focusTimer.current);focusTimer.current=null;
    const focused=detailsRef.current?.contains(document.activeElement) ? document.activeElement : null;
    pending.current=true;setBusyInSelection(Boolean(focused?.closest('.generator-history-selection')));setBusy(true); setError("");setErrorScope(scope);
    try { await operation(); }
    catch(problem) { if(mounted.current)setError(requestErrorMessage(problem)); }
    finally {
      pending.current=false;
      if(mounted.current){setBusy(false);focusTimer.current=setTimeout(()=>{
        focusTimer.current=null;
        if(epoch!==historyEpoch.current || !detailsRef.current?.open || !focused?.isConnected || document.activeElement!==document.body)return;
        if(!focused.disabled)focused.focus();
        else if(focused.closest('.generator-history-pagination'))
          (detailsRef.current?.querySelector('.generator-history-pagination button:not(:disabled)') || searchRef.current)?.focus();
      },50);}
    }
  }
  async function list(offset, search, size=pageSize, pageAction="", clearSelection=false) {
    if(search && /[\x00-\x1f\x7f]/.test(search))throw new Error("검색어에는 줄바꿈이나 제어 문자를 사용할 수 없습니다.");
    cancelLookup();
    const payload={limit:size,offset,query:search};
    if(offset)payload.snapshot=page.snapshot;
    const controller=new AbortController();let timedOut=false;
    const request={controller,superseded:false};listRequest.current=request;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    try {
      const result=await historyObserveRetry(()=>managementCommand(service,"history-observe",payload,{signal:controller.signal}),controller.signal);
      if(request.superseded)return;
      if(!validGeneratorHistoryPage(result,offset,size,payload.snapshot))throw new Error("이력 응답을 확인할 수 없습니다.");
      const ids=new Set(result.records.map(record=>record.id));
      // 범위 밖 결과도 해당 카드가 다시 보이면 최신 상태로 상세를 복원한다.
      setSelected(current=>clearSelection ? null : result.records.find(record=>record.id===(resultId || current?.id)) ?? null);
      setJob(current=>!clearSelection && current && ids.has(current.id) ? current : null);
      setPage(result);setFilter(search);setPageSize(size);
      if(resultId && !clearSelection)setResultLookup({id:resultId});
    } catch(problem) {
      if(request.superseded)return;
      const message=timedOut ? "이력 조회 시간이 초과됐습니다." : requestErrorMessage(problem);
      const retryHint=pageAction ? ` ${Math.floor(offset/size)+1}페이지로 이동하려면 ‘${pageAction}’를 다시 누르세요.` : /다시 (시도|조회|확인)하세요[.!]?/.test(message) ? "" : " 다시 조회하세요.";
      throw new Error(message+(page ? page.records.length ? selected && !clearSelection ? " · 이전 이력과 선택을 유지합니다." : " · 이전 이력을 유지합니다." : " · 이전 조회에서 이력이 없었습니다." : "")+retryHint);
    } finally {clearTimeout(timeout);if(listRequest.current===request)listRequest.current=null;}
  }
  function deleted(id,message) {
    setSelected(null);
    setJob(current=>current?.id===id ? null : current);
    setPage(previous=>({...previous,records:previous.records.filter(record=>record.id!==id),total:Math.max(0,previous.total-1)}));
    onSelectedDeleted(id,message);
    perform(()=>list(0,filter));
  }
  async function read(id) {
    const controller=new AbortController();let timedOut=false;
    const request={controller,superseded:false,scope:inputScope.current};inputRequest.current=request;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    try {
      const result=await untilAborted(readJobWithSignal ? readJobWithSignal(id,{signal:controller.signal}) : readJob ? readJob(id) : managementCommand(service,statusCommand,{id},{signal:controller.signal}),controller.signal);
      const scope=inputScope.current;
      if(request.superseded || scope.service!==request.scope.service || scope.resultId!==request.scope.resultId || scope.externalResultId!==request.scope.externalResultId)return null;
      if(result?.id!==id || !result.request || typeof result.request!=="object" || Array.isArray(result.request))throw new Error("작업 입력을 확인할 수 없습니다.");
      return result;
    } catch(problem) {
      const scope=inputScope.current;
      if(request.superseded || scope.service!==request.scope.service || scope.resultId!==request.scope.resultId || scope.externalResultId!==request.scope.externalResultId)return null;
      if(timedOut)throw new Error("작업 입력 조회 시간이 초과됐습니다. 현재 입력은 유지됩니다. 다시 시도하세요.");
      throw problem;
    } finally {clearTimeout(timeout);if(inputRequest.current===request)inputRequest.current=null;}
  }
  async function showResult(id) {
    if(openResult) openResult(id);
    else if(inspectResult){const result=await read(id);if(result)inspectResult(result);}
  }
  const currentLookup=resultId && resultLookup?.id===resultId ? resultLookup : null;
  const selectedResultId=resultId || externalResultId || selected?.id;
  const resultOutside=selectedResultId && page && !currentLookup?.loading && !currentLookup?.error && !page.records.some(record=>record.id===selectedResultId);
  const historySummary=[(busy || currentLookup?.loading) && "조회 중",(error || currentLookup?.error) && "확인 필요",summaryNotice && "입력 요약 확인 필요",page && !busy && query.trim()!==filter && "검색 조건 미적용",selectedResultId && (resultOutside ? "선택 결과 범위 밖" : "결과 선택됨"),page && `마지막 ${filter ? "검색" : "전체 이력"} ${page.total}건`].filter(Boolean).join(" · ") || "이력 미조회";
  async function showInput(id) {
    const focused=document.activeElement;
    const result=await read(id);
    if(!result)return;
    setJob(result);
    requestAnimationFrame(()=>{if(document.activeElement===focused || document.activeElement===document.body)inputReviewRef.current?.focus();});
  }
  function submitHistoryQuery() {
    const search=query.trim();
    const clearSelection=Boolean(page && search===filter);
    if(clearSelection && !pending.current){
      cancelInput();
      cancelLookup();
      setSelected(null);
      setJob(null);
      setResultLookup(null);
      onCloseResult?.();
    }
    return perform(()=>list(0,search,pageSize,"",clearSelection));
  }
  function toggleHistory(event){
    if(event.currentTarget.open){if(!page && !error && !resultId)perform(()=>list(0,query.trim()));return;}
    historyEpoch.current++;
    cancelInput();
    event.currentTarget.querySelectorAll('video,audio').forEach(media=>media.pause());
  }
  function openBottomDetail(record, trigger) {
    detailTriggerRef.current = trigger;
    cancelInput();
    if (selected?.id !== record.id) setJob(null);
    setError("");
    setSelected(record);
    if (openResult) openResult(record.id);
    else if (!renderResult && inspectResult) perform(() => showResult(record.id));
    requestAnimationFrame(() => {
      bottomDetailRef.current?.focus({preventScroll:true});
      bottomDetailRef.current?.scrollIntoView({block:"start"});
    });
  }
  function closeOutsideResult() {
    cancelInput();
    cancelLookup();
    setSelected(null);
    setJob(null);
    setResultLookup(null);
    onCloseResult?.();
    requestAnimationFrame(()=>restoreLostFocus(document,visibleFocusTarget(searchRef.current)));
  }
  function returnToHistory() {
    const selectedId=selected?.id;
    cancelInput();
    setSelected(null);
    setJob(null);
    onCloseResult?.();
    requestAnimationFrame(() => {
      const trigger = detailTriggerRef.current;
      const card = selectedId && [...(detailsRef.current?.querySelectorAll('[data-history-id]') || [])].find(item=>item.dataset.historyId===selectedId);
      (trigger?.isConnected && trigger.closest('[data-history-id]')?.dataset.historyId===selectedId ? trigger : card?.querySelector('.history-item-toggle') || searchRef.current)?.focus();
    });
  }
  function renderHistoryHeading(id, close, label) {
    return <header className="history-detail-heading"><h3>작업 상세 <code>{id}</code></h3>{close && <button type="button" onClick={close}>{label}</button>}</header>;
  }
  function renderDetail(record, visible) {
    return (<section ref={bottomDetailRef} tabIndex={-1} hidden={!visible} id={`${resultPanelId}-${record.id}`} className="generator-history-selection" aria-label={"선택 이력 · "+record.id}>{visible && <>
            {renderHistoryHeading(record.id,returnToHistory,"이력 목록으로")}
            <HistoryTagEditor key={record.id} service={service} id={record.id} value={summaries[record.id]?.history_tag} onSaved={updateHistoryTag}/>
            <div className="generator-history-actions">
              {showInputs && <button className="history-action-input" type="button" aria-expanded={job?.id===record.id} aria-controls={job?.id===record.id ? `${resultPanelId}-input` : undefined} onClick={event=>{if(job?.id===record.id){event.currentTarget.focus();setJob(null);return;}perform(()=>showInput(record.id),"input");}}>{job?.id===record.id ? '입력 접기' : '입력 보기'}<span className="generator-visually-hidden"> · 작업 ID {record.id}</span></button>}
            </div>
            {busy && busyInSelection && <p id={busyId} className="history-action-detail" role="status">이력 요청을 처리하고 있습니다.</p>}
            {errorScope==="input" && error && <p className="history-input-error" role="alert">{error}{!/다시\s*(시도|조회|검색)/.test(error) && " · 입력 상태를 확인한 후 다시 시도하세요."}</p>}
            {job?.id===record.id && <section id={`${resultPanelId}-input`} ref={inputReviewRef} tabIndex={-1} aria-label="불러온 입력 확인" className={`history-action-detail${layeredHistory ? ' layered-history-input' : ''}`}><HistoryInputPreview request={job.request} service={service} jobId={job.id}/>
              {restore && <>
                <button type="button" disabled={Boolean(job.restore_error)} aria-describedby={layeredHistory ? `${resultPanelId}-apply-note` : undefined} onClick={()=>perform(()=>restore(job.request,job),"input")}>이 입력으로 생성하기</button>
                {layeredHistory && <p className="history-input-apply-note" id={`${resultPanelId}-apply-note`}>{job.restore_error || "저장 입력을 생성폼에 적용합니다. 생성은 자동으로 시작하지 않습니다."}</p>}
              </>}
            </section>}
            {onSelectedDeleted && <SelectedHistoryDeletion key={service+"/"+record.id} service={service} id={record.id} allowPriority={allowPriority} onDeleted={deleted}/>}
            {renderSelectionAction?.(record)}
            {renderResult && <div tabIndex={-1} aria-label={"선택 이력의 작업 결과 · "+record.id} className="history-action-detail history-inline-result">{renderResult(record.id,returnToHistory)}</div>}
          </>}</section>);
  }
  return <details ref={detailsRef} className={`generator-history${card ? ' generator-section-card' : ''}`} onToggle={toggleHistory}><summary>{card ? <><span className="generator-section-card-heading" role="heading" aria-level="2">생성 이력</span><span className="generator-section-card-summary">{historySummary}</span></> : <>생성 이력 · {historySummary}</>}</summary>
    {busy && !busyInSelection && <p id={busyId} role="status">이력 요청을 처리하고 있습니다.</p>}
    <fieldset className={card ? 'generator-section-card-body' : undefined} aria-label="생성 이력 조회와 선택" disabled={busy} aria-describedby={busy ? busyId : undefined}>
    <GalleryToolbar
      search={<label>작업 ID 또는 태그 검색 <input ref={searchRef} value={query} maxLength={80} placeholder="ID 또는 태그 입력" aria-describedby={error.startsWith("검색어에는") ? searchErrorId : undefined} aria-invalid={error.startsWith("검색어에는") || undefined} onChange={e=>{cancelLookup();setQuery(e.target.value);setError(value=>value.startsWith("검색어에는") ? "" : value);}} onKeyDown={e=>{if(e.key==="Enter" && !e.nativeEvent.isComposing){e.preventDefault();submitHistoryQuery();}}}/></label>}
      actions={<>
      <GalleryIconButton icon={page && query.trim()===filter ? "refresh" : "search"} label={busy?"조회 중…":page && query.trim()===filter?"이력 새로고침":"이력 조회"} onClick={submitHistoryQuery}/>
      {(query || filter) && <GalleryIconButton icon="clear" label="검색 초기화" onClick={()=>{setQuery("");perform(()=>list(0,"")).then(()=>requestAnimationFrame(()=>{if(document.activeElement===document.body)searchRef.current?.focus();}));}}/>}
      </>}
      pageSize={<label>페이지당 이력 <select value={pageSize} onChange={e=>{const size=Number(e.target.value);perform(()=>list(0,query.trim(),size));}}>{[5,10,20,30].map(size=><option key={size} value={size}>{size}건</option>)}</select></label>}/>
      {error && errorScope!=="pagination" && (!selected || errorScope!=="input") && <p id={searchErrorId} role="alert">{error}</p>}
      {!page && !busy && !error && !resultId && <p>이력 조회를 눌러 작업 목록을 확인하세요.</p>}
      {resultId && resultLookup?.id===resultId && resultLookup.loading && <p role="status">선택한 작업을 이력에서 찾고 있습니다.</p>}
      {resultId && resultLookup?.id===resultId && resultLookup.error && <section ref={resultPanelRef} tabIndex={-1} className="history-action-detail" aria-label="이력 밖 선택 결과">{renderHistoryHeading(resultId,toggleResult && closeOutsideResult,"결과 닫기")}<p role="alert">{resultLookup.error}</p><button type="button" onClick={retryResultLookup}>이력에서 다시 찾기</button>{renderResult?.(resultId,closeOutsideResult)}</section>}
      {page && <>
        {busy && !busyInSelection ? <p role="status">이력 조회 중입니다. 마지막 조회 조건은 {appliedCondition}입니다.</p> : query.trim()!==filter && <p role="status">현재 목록의 조회 조건은 {appliedCondition}입니다. 변경한 검색어를 적용하려면 이력 조회를 누르세요.</p>}
        {externalResultId && !page.records.some(record=>record.id===externalResultId) && <p role="status">열린 작업 결과는 현재 이력 검색 또는 페이지 범위 밖에 있습니다.</p>}
        {externalResultId && selected && selected.id!==externalResultId && <p role="status">아래 열린 결과는 현재 선택한 이력과 다른 작업입니다.</p>}
        {error && errorScope==="pagination" && <p className="history-page-error" role="alert">{error}</p>}
        <HistoryPagination page={page} query={query} filter={filter} pageSize={pageSize} hintId={paginationHintId} onPage={offset=>perform(()=>list(offset,filter,pageSize,offset>page.offset ? "다음 이력 페이지" : "이전 이력 페이지"),"pagination")}/>
        {summaryNotice && <p role="status">{summaryNotice}</p>}
        {markerError && <p role="alert">{markerError}</p>}
        {page.records.length===0 && !error && !(busy && !busyInSelection) && query.trim()===filter && <p>{filter ? <>{appliedCondition} 검색 결과가 없습니다. {emptySearchMessage || "전체 이력으로 돌아가려면 검색 초기화를 누르세요."}</> : (emptyMessage || "조회된 이력이 없습니다. 작업을 생성하면 이력이 표시됩니다.")}</p>}
        <GalleryLayout className="generator-history-list">{page.records.map(record=><GalleryCard key={record.id} id={record.id} className="generator-history-item" data-history-id={record.id} data-selected={selected?.id===record.id ? "true" : undefined}
          preview={<>
            <HistoryImage key={record.id} service={service} record={record} summary={summaries[record.id]} unavailable={Boolean(summaryNotice)} revision={summaryVersion}/><span className="history-card-content"><span className="history-card-heading"><JobStatus state={record.recorded_status} quality={summaries[record.id]?.quality}/>{selected?.id===record.id && <span className="history-card-selected">상세 열림</span>}{layeredQualityLabel(service,record.recorded_status,summaries[record.id]?.quality)}{recordedTime(record.id) && <span>{recordedTime(record.id)}</span>}</span>{historyInputSummary(summaries[record.id],service).length>0 && <span className="history-card-summary">{historyInputSummary(summaries[record.id],service).join(" · ")}</span>}{record.recorded_status==="completed" && videoServices.has(service) && !["dwpose","kimodo"].includes(service) && /^[a-f0-9]{32}$/.test(summaries[record.id]?.image_attempt || "") && <VideoFileSize inline url={`/${service}/jobs/${encodeURIComponent(record.id)}/attempts/${summaries[record.id].image_attempt}/preview.mp4`}/>}</span>

          </>}
          action={<div className="ui-action-row"><GalleryDetailButton
            itemName={"작업 ID "+record.id}
            className="history-item-toggle"
            aria-current={selected?.id===record.id ? "true" : undefined}
            aria-controls={selected?.id===record.id ? `${resultPanelId}-${record.id}` : undefined}
            onClick={event=>openBottomDetail(record, event.currentTarget)}
          /><button type="button" className="gallery-icon-button history-marker-button" aria-label={`작업 ID ${record.id} 마커`} aria-pressed={Boolean(summaries[record.id]?.marked)} disabled={Boolean(markerBusy) || !summaries[record.id]} onClick={()=>toggleHistoryMarker(record)}><span aria-hidden="true">{summaries[record.id]?.marked ? '★' : '☆'}</span></button></div>}/>)}</GalleryLayout>
        {selected && renderDetail(selected, true)}
        {resultId && resultLookup?.id===resultId && !resultLookup.loading && !resultLookup.error && !page.records.some(record=>record.id===resultId) && <section ref={resultPanelRef} tabIndex={-1} className="history-action-detail" aria-label="이력 범위 밖 선택 결과">{renderHistoryHeading(resultId,onCloseResult && closeOutsideResult,"결과 닫기")}<p>선택한 작업이 현재 이력 검색 또는 페이지 범위 밖에 있습니다.</p>{renderResult?.(resultId,closeOutsideResult)}</section>}
      </>}
    </fieldset>
    {footer && <div className="generator-section-card-body">{footer}</div>}
  </details>;
}
