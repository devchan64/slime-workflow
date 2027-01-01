import { ShadowReviewCoverage } from "./BillboardContactReview.jsx";
import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import BillboardCandidatePreview from './BillboardCandidatePreview.jsx';
import SnapshotStatus from "./SnapshotStatus.jsx";
import BillboardLifecycle from "./BillboardLifecycle.jsx";
import BillboardRegistration from "./BillboardRegistration.jsx";
import BillboardProperties from "./BillboardProperties.jsx";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import RecoverableImage from "./RecoverableImage.jsx";
import React,{useEffect,useId,useRef,useState} from "react";
import ConversationLink from "./ConversationLink.jsx";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";
import {GalleryList, GalleryListItem} from "./GalleryCard.jsx";
import UiIcon from "./UiIcon.jsx";
import CardGallery from "./CardGallery.jsx";
import GeneratorPageIdentity from "./GeneratorPageIdentity.jsx";
import GeneratorUsage from "./GeneratorUsage.jsx";
import GalleryToolbar from "./GalleryToolbar.jsx";
import GalleryIconButton from "./GalleryIconButton.jsx";
import GalleryPagination from "./GalleryPagination.jsx";
import {DATABASE_STORAGE,readBillboardPage,billboardCategoryLabel} from "./billboardCatalogPage.mjs";
import {restoreLostFocus} from "./restoreLostFocus.mjs";

const categories={vegetation:"식생",herbaceous:"초본","large-trees":"대형 나무","rocks-minerals":"바위·광물",props:"소품"};

function imageUrl(id){
  return "/management/map-assets/billboards/"+encodeURIComponent(id)+".png";
}

function billboardVariantLabel(asset){
  const variantNumber=asset.id.match(/-variant-(\d+)-v\d+$/)?.[1];
  return variantNumber ? asset.name+" · 변형 "+variantNumber : asset.name;
}

export default function BillboardCatalog({choose}){
  const detailId=useId(),queryRef=useRef(null);
  const [query,setQuery]=useState(""),[category,setCategory]=useState("");
  const [request,setRequest]=useState({offset:0,limit:12}),[page,setPage]=useState(null);
  const [notice,setNotice]=useState(""),[uncertainNotices,setUncertainNotices]=useState([]);
  const [loading,setLoading]=useState(true),[displayedRequest,setDisplayedRequest]=useState(null);
  const [imageRevision,setImageRevision]=useState(0),[editingProperties,setEditingProperties]=useState(false);
  const [lifecycleActive,setLifecycleActive]=useState(false);
  const [selected,select]=useState(null),[error,setError]=useState("");
  const detailRef=useRef(null),triggerRef=useRef(null),searchRef=useRef(null),resultsRef=useRef(null),errorRef=useRef(null),restoreSearchFocus=useRef(false),focusEpoch=useRef(0);
  const editingReasonId=useId(),lifecycleReasonId=useId(),loadingId=useId(),pageReasonId=useId();
  const locked=editingProperties || lifecycleActive;
  const lockDescription=[editingProperties && editingReasonId,lifecycleActive && lifecycleReasonId].filter(Boolean).join(" ") || undefined;
  useEffect(()=>()=>{focusEpoch.current++;},[]);
  useEffect(()=>{if(selected && triggerRef.current && (document.activeElement===triggerRef.current || document.activeElement===document.body))detailRef.current?.focus();},[selected]);
  useEffect(()=>{
    if(loading || !restoreSearchFocus.current)return;
    restoreSearchFocus.current=false;
    restoreLostFocus(document,(error ? errorRef : resultsRef).current);
  },[loading,error,page]);
  useEffect(()=>{
    let active=true,timedOut=false;
    const controller=new AbortController(),timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setLoading(true);setError("");
    readBillboardPage(request,part=>untilAborted(
      managementCommand(managementServiceIds.hermesAgent,managementCommandIds.hermesBillboardCatalog,part,{signal:controller.signal}),controller.signal
    )).then(result=>{
      if(active){setPage(result);setDisplayedRequest(request);setLoading(false);}
    }).catch(problem=>{if(active){setError(timedOut ? "카탈로그 조회 시간이 초과됐습니다. 다시 검색하세요." : requestErrorMessage(problem));setLoading(false);}}).finally(()=>clearTimeout(timeout));
    return ()=>{active=false;clearTimeout(timeout);controller.abort();};
  },[request]);
  function search(e){
    e.preventDefault();
    if(loading || locked)return;
    restoreSearchFocus.current=document.activeElement===searchRef.current;
    if(refresh && selected)select(null);
    setRequest({offset:refresh ? request.offset : 0,limit:request.limit,query,...(category?{category}:{})});
  }
  function changePageSize(event){
    restoreSearchFocus.current=document.activeElement===event.currentTarget;
    setRequest({offset:0,limit:Number(event.target.value),query,...(category?{category}:{})});
  }
  function resetFilters(){
    setQuery("");setCategory("");
    setRequest({offset:0,limit:request.limit});
    queryRef.current?.focus();
  }
  function movePage(offset,event){restoreSearchFocus.current=document.activeElement===event.currentTarget;setRequest({...request,offset});}
  function closeDetail(){
    const epoch=++focusEpoch.current;
    const target=resultsRef.current?.querySelector('button[aria-pressed="true"]') ?? triggerRef.current;
    select(null);
    requestAnimationFrame(()=>{if(epoch!==focusEpoch.current)return;if(!restoreLostFocus(document,target))restoreLostFocus(document,searchRef.current);});
  }
  const resultsStale=!!page && displayedRequest!==request;
  const filtersChanged=query!==(request.query || "") || category!==(request.category || "");
  const [composingQueryText,setComposingQueryText]=useState(false);
  // 한글 조합이 끝난 뒤에만 요청하고 새 입력이 오면 예약된 검색을 취소한다.
  useEffect(()=>{
    if(!filtersChanged || locked || composingQueryText)return;
    const pendingCatalogSearch=setTimeout(()=>{
      setRequest({offset:0,limit:request.limit,query,...(category?{category}:{})});
    },300);
    return ()=>clearTimeout(pendingCatalogSearch);
  },[filtersChanged,locked,composingQueryText,request.limit,query,category]);
  const pageReason=loading ? "조회가 끝나면 페이지를 이동할 수 있습니다." : resultsStale ? "목록을 다시 검색한 뒤 페이지를 이동하세요." : filtersChanged ? "검색 결과가 갱신되면 페이지를 이동할 수 있습니다." : "";
  const emptyResults=loading || resultsStale || filtersChanged ? "이전 조회에서 표시할 빌보드가 없었습니다." : page?.total ? "현재 페이지에 표시할 빌보드가 없습니다. 이전 페이지를 확인하세요." : "조회한 조건에 맞는 빌보드가 없습니다.";
  function selectAsset(id,event){
    const asset=page.items.find(item=>item.id===id);
    if(!asset)return;
    focusEpoch.current++;triggerRef.current=event.currentTarget;
    if(selected?.id===id){
      detailRef.current?.focus({preventScroll:true});
      detailRef.current?.scrollIntoView({block:"start"});
    }else select(asset);
  }
  const SectionHeading=choose ? "h4" : "h2";
  const disabled=loading || locked;
  const disabledBy=[lockDescription,loading && loadingId].filter(Boolean).join(" ") || undefined;
  const refresh=page && !filtersChanged && !resultsStale;
  const hint=pageReason || (editingProperties ? "편집을 취소하거나 저장하면 이동할 수 있습니다." :
    lifecycleActive ? "원본 검토를 마치면 이동할 수 있습니다." :
    !page?.total ? "검색 결과가 없습니다." : !page.offset && page.next_offset==null ? "한 페이지입니다." :
    !page.offset ? "첫 페이지입니다." : page.next_offset==null ? "마지막 페이지입니다." : "");
  return <section className={"billboard-catalog"+(!choose ? " billboard-standalone" : "")}>
    {choose ? <h3>빌보드 에셋</h3> : <>
      <ConversationLink/>
      <GeneratorPageIdentity service="asset-editor" showReturn={false} changelogCard formatChangelog/>
      <GeneratorUsage generator="asset-editor"/>
    </>}
    {editingProperties && <p id={editingReasonId} role="status">속성 편집 중입니다. 다른 에셋을 열거나 검색하려면 편집을 취소하거나 저장하세요.</p>}
    {lifecycleActive && <p id={lifecycleReasonId} role="status">원본 축소 또는 폐기를 검토 중입니다. 다른 에셋을 열거나 검색하려면 검토를 취소하거나 완료하세요.</p>}
    <form aria-label="등록된 빌보드 검색" className="billboard-search" onSubmit={search}>
      <GalleryToolbar
        filter={<label>분류<select disabled={disabled} aria-describedby={disabledBy} value={category} onChange={e=>setCategory(e.target.value)}>
          <option value="">전체</option>{Object.entries(categories).map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>}
        search={<label><span>이름·ID·모델링 설명·<wbr/>사용 맵</span><span className="asset-search-field"><UiIcon name="search"/><input disabled={locked} aria-describedby={lockDescription} onCompositionStart={()=>setComposingQueryText(true)} onCompositionEnd={()=>setComposingQueryText(false)} ref={queryRef} type="search" maxLength={100} value={query} onChange={e=>setQuery(e.target.value)}/></span></label>}
        actions={<>
          <GalleryIconButton ref={searchRef} type="submit" icon={refresh?"refresh":"search"} label={refresh?"빌보드 새로고침":"빌보드 검색"} disabled={disabled} aria-describedby={disabledBy}/>
          <GalleryIconButton icon="clear" label="검색 초기화" onClick={resetFilters} disabled={disabled || (!category && !query && !request.offset && !filtersChanged)} aria-describedby={disabledBy}/>
        </>}
        pageSize={<label>페이지 크기<select value={request.limit} disabled={disabled} aria-describedby={disabledBy}
          onChange={changePageSize}>
          {[12,24,48].map(size=><option key={size} value={size}>{size}개</option>)}
        </select></label>}/>
    </form>
    {filtersChanged && page && !loading && <p role="status">검색 조건이 변경되었습니다. {page.items.length ? "아래는 이전 조건의 결과입니다." : "이전 조회에 표시할 빌보드가 없었습니다."} 입력을 마치면 자동으로 검색합니다.</p>}
    {loading && <p id={loadingId} role="status">{page ? (page.items.length ? "새 결과를 조회하고 있습니다. 아래는 이전 조회 결과입니다." : "새 결과를 조회하고 있습니다. 이전 조회에 표시할 빌보드가 없었습니다.") : "카탈로그 조회 중…"}</p>}
    {resultsStale && !loading && <p role="status">조회에 실패했습니다. {page.items.length ? "아래는 이전 조회 결과입니다." : "이전 조회에 표시할 빌보드가 없었습니다."}</p>}
    {page?.storage===DATABASE_STORAGE && <SnapshotStatus/>}
    {notice && <p role="status">{notice}</p>}
    {uncertainNotices.map(warning=><div key={warning.texture+"/"+warning.requestId}><p role="alert">{warning.texture} · {warning.message}</p><button type="button" aria-label={"확인 안내 닫기 · "+warning.texture+" · 접수 "+warning.requestId} onClick={event=>{const focused=document.activeElement===event.currentTarget;setUncertainNotices(previous=>previous.filter(item=>item!==warning));if(focused)requestAnimationFrame(()=>restoreLostFocus(document,searchRef.current?.disabled ? detailRef.current : searchRef.current));}}>확인 안내 닫기</button></div>)}
    {error && <p ref={errorRef} tabIndex={-1} role="alert">{error}</p>}
    {page && <div ref={resultsRef} tabIndex={-1} aria-label="빌보드 검색 결과">
      <GalleryPagination label="빌보드 페이지 이동" count={"검색 결과 "+page.total+"종"}
        range={page.items.length ? (page.offset+1)+"–"+(page.offset+page.items.length)+"번째" : "0건"}
        hint={hint} hintId={pageReasonId}
        previous={{label:"이전 페이지",disabled:disabled || !!pageReason || !page.offset,onClick:event=>movePage(Math.max(0,page.offset-page.limit),event)}}
        next={{label:"다음 페이지",disabled:disabled || !!pageReason || page.next_offset==null,onClick:event=>movePage(page.next_offset,event)}}/>
      {!choose && !loading && !resultsStale && !filtersChanged && page.items.length > 0 &&
        <ShadowReviewCoverage key={JSON.stringify([page.queried_at,request,imageRevision,selected?.id])}
          items={page.items} disabled={disabled} />}
      <CardGallery label="빌보드" showDetail items={page.items.map(asset=>({id:asset.id,label:billboardVariantLabel(asset),description:billboardCategoryLabel(categories,asset.category)}))} selected={selected?.id} imageUrl={item=>imageUrl(item.id)+"?r="+imageRevision} onSelect={selectAsset} external={{detailId,emptyMessage:emptyResults,disabledItem:item=>loading || filtersChanged || (locked && selected?.id!==item.id),disabledReasonId:disabledBy,focusFallback:searchRef}}/>
    </div>}
    {selected && <section id={detailId} ref={detailRef} tabIndex={-1} aria-label="선택한 빌보드 상세" className="billboard-detail">
      <div className="billboard-detail-heading">
        <SectionHeading className="billboard-section-heading">{billboardVariantLabel(selected)}</SectionHeading>
        {choose && <button onClick={()=>choose("빌보드 "+selected.name,selected.id)}>대화 입력에 추가</button>}
        <button type="button" disabled={locked} aria-describedby={lockDescription} onClick={closeDetail}>상세 닫기</button>
      </div>
      {editingProperties && <p>편집 중에는 상세를 닫을 수 없습니다. 입력 아래에서 편집을 취소하거나 변경을 검토한 뒤 저장하세요.</p>}
      {page && !page.items.some(item=>item.id===selected.id) && <p role="status">열린 빌보드는 현재 검색 결과에 없습니다. 마지막으로 선택한 상세를 유지합니다.</p>}
      <fieldset disabled={lifecycleActive} style={{border:0,padding:0,margin:0}}><BillboardProperties detailRef={detailRef} key={selected.id} texture={selected.id} onDirtyChange={setEditingProperties} onSaveResolved={id=>setUncertainNotices(previous=>previous.filter(item=>item.requestId!==id))} onSaveUncertain={warning=>setUncertainNotices(previous=>previous.some(item=>item.texture===warning.texture && item.requestId===warning.requestId) ? previous : [...previous,warning])} onCrop={()=>setImageRevision(n=>n+1)}
        mapUsage={
          <GeneratorSectionCard key={selected.id} title="사용 맵" summary={selected.maps_truncated ? "처음 20개 맵" : selected.maps.length+"개 맵"}>
            {selected.maps.length ? <GalleryList>{selected.maps.map(map=>
              <GalleryListItem key={JSON.stringify([map.map,map.source_path])}>
                <strong>{map.map}</strong>
                <p>사용 횟수 · {map.occurrences ?? "미확인"}</p>
                <code>{map.source_path}</code>
              </GalleryListItem>
            )}</GalleryList> : <p>{selected.maps_truncated ? "표시할 사용 맵 정보가 없습니다. 다시 검색하세요." : "이 빌보드가 배치된 맵이 없습니다."}</p>}
          </GeneratorSectionCard>
        }>
          <GeneratorSectionCard key={"original-"+selected.id} title="원본 이미지">
            <RecoverableImage key={selected.id+":"+imageRevision} src={imageUrl(selected.id)+"?r="+imageRevision} name={selected.name}/>
            <p>{selected.modeling.purpose}</p><p>{selected.modeling.composition}</p>
          </GeneratorSectionCard>
      </BillboardProperties></fieldset>
      <fieldset disabled={editingProperties} style={{border:0,padding:0,margin:0}}><BillboardLifecycle key={selected.id} texture={selected.id} onInteractionChange={setLifecycleActive} onComplete={(msg,{retired})=>{setNotice(msg);if(retired){restoreSearchFocus.current=document.activeElement===document.body || Boolean(detailRef.current?.contains(document.activeElement));select(null);}setImageRevision(n=>n+1);setRequest({...request,offset:0});}}/></fieldset>
    </section>}
    <section className="billboard-registration-group" aria-label="새 빌보드 등록">
      <SectionHeading className="billboard-section-heading">새 빌보드 등록</SectionHeading>
      {!choose && <BillboardCandidatePreview/>}
      {locked && <p>진행 중인 편집이나 검토를 완료하거나 취소하면 새 빌보드를 등록할 수 있습니다.</p>}
      <fieldset disabled={locked} aria-describedby={lockDescription} style={{border:0,padding:0,margin:0}}><BillboardRegistration onSaved={()=>setRequest({...request,offset:0})}/></fieldset>
    </section>
  </section>;
}
