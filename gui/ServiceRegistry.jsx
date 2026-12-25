import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import {GalleryList,GalleryListItem} from "./GalleryCard.jsx";
import GalleryPagination from "./GalleryPagination.jsx";
import React, {useEffect, useId, useRef, useState} from "react";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {isServiceRegistryPage, SERVICES_PER_PAGE} from "./serviceRegistryPage.mjs";

function formatServiceRestrictions(serviceRestrictionList) {
  return serviceRestrictionList.map(serviceRestrictionEntry =>
    serviceRestrictionEntry.command + " · " + (serviceRestrictionEntry.reason ?? serviceRestrictionEntry.note)
  ).join(" / ");
}

export default function ServiceRegistry({query}) {
  const pageReasonId=useId(),loadingId=useId();
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState(null);
  const [pageQuery,setPageQuery]=useState("");
  const [error, setError] = useState("");
  const [loading,setLoading]=useState(true),[receivedAt,setReceivedAt]=useState(null);
  const [revision, refresh] = useState(0);
  const listRef=useRef(null),focusNextPage=useRef(false),refreshRef=useRef(null),restoreFocus=useRef(false),firstPageRef=useRef(null),focusFailure=useRef(false),refreshPending=useRef(true);
  useEffect(()=>{focusNextPage.current=false;focusFailure.current=false;setOffset(0);},[query]);
  useEffect(()=>{if(!loading && (restoreFocus.current || focusFailure.current)){const failed=focusFailure.current;restoreFocus.current=false;focusFailure.current=false;if(document.activeElement===document.body)(failed ? firstPageRef.current || refreshRef.current : refreshRef.current)?.focus();}},[loading]);
  useEffect(()=>{if(page && focusNextPage.current){focusNextPage.current=false;if(document.activeElement===document.body){listRef.current?.focus({preventScroll:true});listRef.current?.scrollIntoView({block:"start",inline:"nearest"});}}},[page]);
  useEffect(() => {
    // 검색 조건이 바뀌면 이전 응답이 새 목록의 오류나 로딩 상태를 덮어쓰지 않게 한다.
    const serviceRequestController = new AbortController();
    const serviceRequestSignal = serviceRequestController.signal;
    let isRequestCurrent = true;
    let requestTimedOut = false;
    let requestTimeoutTimer;

    async function loadServiceRegistryPage() {
      requestTimeoutTimer = setTimeout(() => {
        requestTimedOut = true;
        serviceRequestController.abort();
      }, 30000);
      try {
        const servicePageRequest = managementCommand(
          managementServiceIds.hermesAgent, managementCommandIds.hermesServiceRegistration,
          {query, offset, limit: SERVICES_PER_PAGE}, {signal: serviceRequestSignal}
        );
        const servicePageResponse = await untilAborted(servicePageRequest, serviceRequestSignal);
        if (!isServiceRegistryPage(servicePageResponse, offset)) {
          throw new Error("서비스 목록 형식을 확인할 수 없습니다.");
        }
        if (!isRequestCurrent || serviceRequestSignal.aborted) return;
        setPage(servicePageResponse);
        setPageQuery(query);
        setReceivedAt(new Date());
      } catch (serviceRequestError) {
        if (!isRequestCurrent) return;
        focusFailure.current = focusNextPage.current;
        focusNextPage.current = false;
        if (requestTimedOut) {
          setError("서비스 목록 조회 시간이 초과됐습니다. 다시 시도하세요.");
        } else if (serviceRequestError instanceof TypeError) {
          setError("서비스 목록에 연결하지 못했습니다. 다시 시도하세요.");
        } else {
          setError(serviceRequestError?.message || "서비스 목록을 조회하지 못했습니다. 다시 시도하세요.");
        }
      } finally {
        clearTimeout(requestTimeoutTimer);
        if (isRequestCurrent) {
          refreshPending.current = false;
          setLoading(false);
        }
      }
    }

    refreshPending.current = true;
    setLoading(true);
    setError("");
    const searchDebounceTimer = setTimeout(loadServiceRegistryPage, 200);
    return () => {
      isRequestCurrent = false;
      clearTimeout(searchDebounceTimer);
      clearTimeout(requestTimeoutTimer);
      serviceRequestController.abort();
    };
  }, [query,offset,revision]);
  const pageLocked = loading || Boolean(error) || query!==pageQuery;
  function changePage(event, nextOffset) {
    focusNextPage.current = document.activeElement === event.currentTarget;
    setOffset(nextOffset);
  }
  return <section aria-label="서비스 등록 목록">
    <button ref={refreshRef} type="button" disabled={loading} aria-describedby={loading ? loadingId : undefined} onClick={event => {if(refreshPending.current)return;refreshPending.current=true;restoreFocus.current=document.activeElement===event.currentTarget;setLoading(true);refresh(value => value+1);}}>{loading?"조회 중…":"등록 목록 새로고침"}</button>
    {error && <p role="alert">{error}{page && (page.services.length ? " · 이전 조회 결과를 유지합니다." : " · 이전 조회에서 표시할 서비스가 없었습니다.")}</p>}
    {error && offset>0 && <button ref={firstPageRef} type="button" onClick={event=>{focusNextPage.current=document.activeElement===event.currentTarget;setOffset(0);}}>첫 페이지부터 다시 조회</button>}
    {loading && <p id={loadingId} role="status">{page ? (page.services.length ? "새 목록을 조회 중입니다. 아래는 이전 결과입니다." : "새 목록을 조회 중입니다. 이전 조회에서 표시할 서비스가 없었습니다.") : "등록 서비스 조회 중…"}</p>}
    {page ? <>
      <p>화면 수신 시각 · {receivedAt?.toLocaleString("ko-KR")}</p>
      <h3 ref={listRef} tabIndex={-1}>등록 서비스</h3>
      <p>{pageQuery?.trim() ? <>검색어 · <strong>{pageQuery.trim()}</strong></> : "검색 조건 · 전체 서비스"}</p>
      {query!==pageQuery && !loading && <p role="status">검색 조건이 변경되었습니다. {page.services.length ? "아래는 이전 검색 결과입니다." : "이전 검색에서 표시할 서비스가 없었습니다."}</p>}
      <GalleryPagination label="등록 서비스 페이지 이동" count={`전체 ${page.total}개 · ${page.services.length}개 표시`}
        range={`${page.total ? Math.floor(page.offset / SERVICES_PER_PAGE)+1 : 0} / ${Math.ceil(page.total / SERVICES_PER_PAGE)} 페이지`}
        previous={{label:"이전 서비스",disabled:pageLocked || page.offset===0,onClick:event=>changePage(event,Math.max(0,page.offset - SERVICES_PER_PAGE))}}
        next={{label:"다음 서비스",disabled:pageLocked || page.next_offset==null,onClick:event=>changePage(event,page.next_offset)}}
        hintId={pageReasonId} hint={pageLocked ? "목록 조회가 완료되면 페이지를 이동할 수 있습니다. 오류가 발생하면 다시 조회하세요." : ""}/>
      {page.services.length===0 && <p role="status">{loading || error || query!==pageQuery ? "이전 조회에서 표시할 서비스가 없었습니다." : pageQuery?.trim() ? "검색 조건에 맞는 서비스가 없습니다. 검색어를 바꾸거나 지워 주세요." : "등록된 서비스가 없습니다."}</p>}
      <GalleryList>{page.services.map(record=><GalleryListItem key={record.service}>
        <strong>{record.service}</strong>
        <details><summary>명령과 제한 확인</summary><dl>
          <dt>등록 명령</dt><dd>{record.commands.join(", ") || "기록 없음"}</dd>
          <dt>게이트웨이 명시 차단</dt><dd>{formatServiceRestrictions(record.gateway_blocked) || "기록 없음"}</dd>
          <dt>확인된 서비스 차단</dt><dd>{formatServiceRestrictions(record.known_service_blocked) || "기록 없음"}</dd>
          <dt>조건부 제한</dt><dd>{formatServiceRestrictions(record.conditional_limitations) || "기록 없음"}</dd>
          <dt>헤르메스 연결 기능</dt><dd>{record.hermes_links.join(", ") || "기록 없음"}</dd>
        </dl></details>
      </GalleryListItem>)}</GalleryList>
      <p>{page.note}</p>
    </> : null}
  </section>;
}
