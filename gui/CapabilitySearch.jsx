import {managementRequestPaths} from './managementPaths.mjs';
import {GalleryList,GalleryListItem} from "./GalleryCard.jsx";
import GalleryPagination from "./GalleryPagination.jsx";
import React, {useEffect, useRef, useState} from "react";
import {untilAborted} from "./managementCommand.js";

// format_capability_table의 첫 두 열은 표시 이름과 명령 ID다. 나머지 열은 아래 순서로 표시한다.
const CAPABILITY_DETAIL_LABELS = ["연결", "입력", "영향", "GPU", "재시도", "확인 사항"];
const CAPABILITIES_PER_PAGE = 20;

export function validCapabilityCatalog(capabilityCatalogResponse) {
  if (typeof capabilityCatalogResponse?.summary !== "string" || !Array.isArray(capabilityCatalogResponse.rows)) {
    return false;
  }

  // 명령 ID는 검색 결과의 React 키이자 대화 초안에 삽입할 식별자다.
  const seenCommandIds = new Set();
  for (const capabilityTableRow of capabilityCatalogResponse.rows) {
    if (!Array.isArray(capabilityTableRow) || capabilityTableRow.length !== 2 + CAPABILITY_DETAIL_LABELS.length) {
      return false;
    }
    if (!capabilityTableRow.every(capabilityFieldValue => typeof capabilityFieldValue === "string")) return false;
    const [commandDisplayLabel, capabilityCommandId] = capabilityTableRow;
    if (!commandDisplayLabel.trim() || !capabilityCommandId.trim() || seenCommandIds.has(capabilityCommandId)) {
      return false;
    }
    seenCommandIds.add(capabilityCommandId);
  }
  return true;
}

export default function CapabilitySearch({search, choose}) {
  const [catalog, setCatalog] = useState(null);
  const [error, setError] = useState("");
  const [loading,setLoading] = useState(true), [receivedAt,setReceivedAt] = useState(null);
  const [revision, refresh] = useState(0);
  const [pagination,setPagination] = useState({query:"",page:0});
  const headingRef=useRef(null),focusPage=useRef(null),refreshRef=useRef(null),restoreFocus=useRef(false),refreshPending=useRef(true);
  useEffect(()=>{if(!loading && restoreFocus.current){restoreFocus.current=false;if(document.activeElement===document.body)refreshRef.current?.focus();}},[loading]);
  useEffect(() => {
    const controller = new AbortController();
    let active=true,timedOut=false;
    const timer=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    async function load() {
      setLoading(true);setError("");
      try {
        const record = await untilAborted((async()=>{
          const response = await fetch(managementRequestPaths.capabilities, {signal:controller.signal});
          if (!response.ok) throw new Error("관리 기능을 조회할 수 없습니다.");
          return response.json();
        })(),controller.signal);
        if (!validCapabilityCatalog(record)) throw new Error("관리 기능 목록 형식을 확인할 수 없습니다.");
        if (!controller.signal.aborted) {setCatalog(record);setReceivedAt(new Date());}
      } catch (problem) {
        if (active && (timedOut || !controller.signal.aborted)) setError(timedOut ? "관리 기능 조회 시간이 초과됐습니다. 다시 시도하세요." : problem instanceof TypeError ? "관리 기능에 연결하지 못했습니다. 다시 시도하세요." : problem?.message || "관리 기능을 조회하지 못했습니다. 다시 시도하세요.");
      } finally {clearTimeout(timer);if (active) {refreshPending.current=false;setLoading(false);}}
    }
    load();
    return () => {active=false;clearTimeout(timer);controller.abort();};
  }, [revision]);
  const query = search.trim().toLowerCase();
  const rows = catalog?.rows.filter(row => row.join(" ").toLowerCase().includes(query)) || [];
  useEffect(()=>{setPagination({query,page:0});},[query]);
  const currentPage=pagination.query===query?pagination.page:0;
  const pageCount=Math.max(1,Math.ceil(rows.length / CAPABILITIES_PER_PAGE));
  const safePage=Math.min(currentPage,pageCount-1);
  const firstVisibleIndex = safePage * CAPABILITIES_PER_PAGE;
  const visibleRows = rows.slice(firstVisibleIndex, firstVisibleIndex + CAPABILITIES_PER_PAGE);
  useEffect(()=>{const origin=focusPage.current;focusPage.current=null;if(origin && (document.activeElement===document.body || document.activeElement===origin)){headingRef.current?.focus({preventScroll:true});headingRef.current?.scrollIntoView({block:"start",inline:"nearest"});}},[safePage]);
  function changePage(event,next){focusPage.current=document.activeElement===event.currentTarget ? event.currentTarget : null;setPagination({query,page:next});}
  function refreshCatalog(event){
    if(refreshPending.current)return;
    refreshPending.current=true;restoreFocus.current=document.activeElement===event.currentTarget;setLoading(true);refresh(value=>value+1);
  }
  return <section aria-label="관리 기능 검색 결과">
    <button ref={refreshRef} type="button" disabled={loading} onClick={refreshCatalog}>{loading?"조회 중…":"관리 기능 새로고침"}</button>
    {error && <p role="alert">{error}{catalog && " · 이전 조회 결과를 유지합니다."}</p>}
    {loading && catalog && <p role="status">관리 기능을 다시 조회하고 있습니다.</p>}
    {catalog ? <>
      <p>화면 수신 시각 · {receivedAt?.toLocaleString("ko-KR")}</p>
      <h3 ref={headingRef} tabIndex={-1}>관리 기능</h3><p>{catalog.summary}</p>
      <GalleryPagination label="관리 기능 페이지 이동" count={`${rows.length}개 검색됨`}
        range={`${rows.length ? safePage+1 : 0} / ${rows.length ? pageCount : 0} 페이지`}
        previous={{label:"이전 기능",disabled:safePage===0,onClick:event=>changePage(event,safePage-1)}}
        next={{label:"다음 기능",disabled:safePage+1>=pageCount,onClick:event=>changePage(event,safePage+1)}}/>
      {rows.length===0 && <p role="status">{catalog.rows.length===0 ? "등록된 관리 기능이 없습니다." : "검색 조건에 맞는 관리 기능이 없습니다. 검색어를 바꾸거나 지워 주세요."}</p>}
      <GalleryList>{visibleRows.map(([label,command,...fields]) => <GalleryListItem key={command}>
        <button type="button" onClick={() => choose(label,command)}>{label}</button>
        <details><summary>{command}</summary><dl>
          {CAPABILITY_DETAIL_LABELS.map((name,index) =>
            <React.Fragment key={name}><dt>{name}</dt><dd>{fields[index]}</dd></React.Fragment>
          )}
        </dl></details>
      </GalleryListItem>)}</GalleryList>
    </> : !error && <p role="status">관리 기능 조회 중…</p>}
  </section>;
}
