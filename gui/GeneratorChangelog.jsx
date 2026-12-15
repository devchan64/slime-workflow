import React, {useEffect,useId,useRef,useState} from "react";
import Markdown from "react-markdown";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import {requestErrorMessage} from "./requestError.mjs";
import {untilAborted} from "./managementCommand.js";
import {validChangelogPage} from "./changelogPage.mjs";

function ChangelogContent({text,formatted}){
  const source=<pre tabIndex={0} aria-label="변경 기록 원문">{text}</pre>;
  if(!formatted)return <pre tabIndex={0} aria-label="변경 기록 내용">{text}</pre>;
  return <>
    <div className="assistant-markdown" aria-label="변경 기록 내용">
      <Markdown skipHtml components={{h1:"h3",h2:"h4"}}>{text}</Markdown>
    </div>
    <details><summary>변경 기록 원문 보기</summary>{source}</details>
  </>;
}

export default function GeneratorChangelog({generator,card=false,formatted=false,title="생성기 변경 기록"}) {
  const paginationHelpId=useId();
  const [open,setOpen]=useState(false);
  const [position,setPosition]=useState({generator,index:0});
  const index=position.generator===generator ? position.index : 0;
  const [revision,setRevision]=useState(0);
  const [page,setPage]=useState(null);
  const [error,setError]=useState(null);
  const [loading,setLoading]=useState(false);
  const refreshRef=useRef(null),focusRequest=useRef(null),requestBusy=useRef(false);
  useEffect(()=>{setPosition({generator,index:0});focusRequest.current=null;},[generator]);
  useEffect(()=>{if(!open)focusRequest.current=null;},[open]);
  useEffect(()=>{
    if(loading || !focusRequest.current)return;
    const target=focusRequest.current;focusRequest.current=null;
    if(document.activeElement===document.body)(target.isConnected && !target.disabled ? target : refreshRef.current)?.focus();
  },[loading]);
  useEffect(()=>{
    if (!open) return;
    const controller=new AbortController();
    let active=true,timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    requestBusy.current=true;setError(null);setLoading(true);
    async function load() {
      try {
        const result=await untilAborted((async()=>{
          const response=await fetch("/management/assistant/changelog/"+encodeURIComponent(generator)+"?page="+index,
            {cache:"no-store",signal:controller.signal});
          if (!response.ok) throw new Error("변경 기록 조회 실패 · HTTP "+response.status);
          return response.json();
        })(),controller.signal);
        if(!validChangelogPage(result,index))throw new Error("변경 기록 응답을 확인할 수 없습니다.");
        if (!controller.signal.aborted) setPage({...result,generator});
      } catch(problem) {
        if (active) setError({generator,message:timedOut ? "변경 기록 조회 시간이 초과됐습니다. 다시 확인하세요." : requestErrorMessage(problem)});
      } finally {
        clearTimeout(timeout);if(active){requestBusy.current=false;setLoading(false);}
      }
    }
    load();
    return ()=>{active=false;requestBusy.current=false;clearTimeout(timeout);controller.abort();};
  },[open,generator,index,revision]);
  const visiblePage=page?.generator===generator ? page : null;
  const visibleError=error?.generator===generator ? error.message : "";
  const paginationHelp=loading ? "조회가 끝나면 페이지를 이동할 수 있습니다." : !visiblePage ? "다시 조회한 뒤 페이지를 이동할 수 있습니다." : visiblePage.count===1 ? "변경 기록이 한 페이지입니다." : visiblePage.index===0 ? "첫 페이지입니다." : visiblePage.index+1>=visiblePage.count ? "마지막 페이지입니다." : "";
  function navigate(target,event){if(requestBusy.current)return;requestBusy.current=true;focusRequest.current=event.currentTarget;setLoading(true);if(target===index)setRevision(value=>value+1);else setPosition({generator,index:target});}
  function refresh(){if(requestBusy.current)return;requestBusy.current=true;setLoading(true);setRevision(value=>value+1);}
  const content=<>
      {loading && <p role="status">변경 기록을 불러오는 중…</p>}
      {visibleError && <p role="alert">{visibleError}</p>}
      {visiblePage && (loading || visibleError) && <p>아래는 마지막으로 조회한 변경 기록입니다.</p>}
      {paginationHelp && <p id={paginationHelpId}>{paginationHelp}</p>}
      <div className="choice-buttons">
        <button type="button" disabled={loading || !visiblePage || visiblePage.index===0} aria-describedby={paginationHelp && (loading || !visiblePage || visiblePage.index===0) ? paginationHelpId : undefined} onClick={event=>navigate(visiblePage.index-1,event)}>이전 페이지</button>
        <button type="button" disabled={loading || !visiblePage || visiblePage.index+1>=visiblePage.count} aria-describedby={paginationHelp && (loading || !visiblePage || visiblePage.index+1>=visiblePage.count) ? paginationHelpId : undefined} onClick={event=>navigate(visiblePage.index+1,event)}>다음 페이지</button>
        <button ref={refreshRef} type="button" aria-disabled={loading} onClick={refresh}>{loading ? "조회 중…" : visibleError ? "변경 기록 다시 조회" : "새로고침"}</button>
      </div>
      {visiblePage && <><p role="status">{visiblePage.date || "날짜 없음"} · {visiblePage.index+1} / {visiblePage.count}</p>{visiblePage.content.trim() ? <ChangelogContent key={visiblePage.index} text={visiblePage.content} formatted={formatted}/> : <p role="status">등록된 변경 기록 내용이 없습니다.</p>}</>}
    </>;
  if(card)return <GeneratorSectionCard title={title} summary="업데이트 내역" className="generator-changelog" onOpenChange={setOpen}>{open && content}</GeneratorSectionCard>;
  return <details className="generator-changelog" onToggle={event=>setOpen(event.currentTarget.open)}><summary>{title}</summary>{open && content}</details>;
}
