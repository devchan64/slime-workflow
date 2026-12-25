import {managementRequestPaths} from './managementPaths.mjs';
import React, {useEffect, useRef, useState} from "react";
import {requestErrorMessage} from "./requestError.mjs";
import {toolField, toolFieldLabels, matchesToolField} from "./toolFields.mjs";
import {Command} from "cmdk";
import {managementLookupPages} from "./managementLookupPages.mjs";
import {toolHistoryLink} from "./toolHistoryLink.mjs";

export function usePanelDividerDrag(width,direction,resize){
  const origin=useRef(null);
  return {
    onPointerDown(event){
      if(event.button!==0 || !event.isPrimary)return;
      event.preventDefault();
      event.currentTarget.focus();
      event.currentTarget.setPointerCapture(event.pointerId);
      origin.current={x:event.clientX,width};
    },
    onPointerMove(event){
      if(origin.current && event.currentTarget.hasPointerCapture(event.pointerId)){
        resize(origin.current.width+direction*(event.clientX-origin.current.x));
      }
    },
    onLostPointerCapture(){origin.current=null;}
  };
}
export function SidePanel({title,subtitle,onClose,onKeyDown,width,minWidth,maxWidth,onResize,hidden=false,children}) {
  const body=useRef(null),heading=useRef(null);
  const drag=usePanelDividerDrag(width,-1,onResize);
  useEffect(()=>{if(body.current)body.current.scrollTop=0;},[title]);
  useEffect(()=>{if(!hidden && title!=="도구 탐색")heading.current?.focus();},[title,hidden]);
  return <section id="hermes-side-panel" className="generator-drawer" style={hidden?{display:"none"}:undefined} aria-labelledby="hermes-side-panel-title" onKeyDown={onKeyDown}>
    <div className="generator-drawer-divider" role="separator" tabIndex={0} aria-label="오른쪽 패널 너비" aria-describedby="side-panel-resize-help" title="드래그하거나 좌우 화살표로 너비 조절 · Home 최소 · End 최대" aria-controls="hermes-side-panel" aria-orientation="vertical" aria-valuemin={minWidth} aria-valuemax={maxWidth} aria-valuenow={width}
      {...drag}
      onKeyDown={event=>{const sizes={ArrowLeft:width+16,ArrowRight:width-16,Home:minWidth,End:maxWidth};if(Object.hasOwn(sizes,event.key)){event.preventDefault();event.stopPropagation();onResize(sizes[event.key]);}}}/>
    <span id="side-panel-resize-help" className="generator-visually-hidden">드래그하거나 좌우 화살표로 너비를 조절합니다. Home은 최소, End는 최대 너비입니다.</span>
    <header className="generator-drawer-header"><div><h2 id="hermes-side-panel-title" ref={heading} tabIndex={-1}>{title}</h2><small>{subtitle}</small></div>
      <button type="button" aria-label={title+" 닫기"} onClick={onClose}>닫기</button></header>
    <div className="generator-drawer-body" ref={body}>{children}</div>
  </section>;
}

export function ToolDrawer({toolSearch,category,changeCategory,search,setSearch,chooseTool,reviewLink,session=""}){
  const [tools,setTools]=useState([]);
  const [catalogError,setCatalogError]=useState(""),[catalogLoading,setCatalogLoading]=useState(true),[catalogRevision,retryCatalog]=useState(0);
  useEffect(()=>{let active=true,timedOut=false;const controller=new AbortController();const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);setCatalogLoading(true);setCatalogError("");fetch(managementRequestPaths.tools,{signal:controller.signal}).then(r=>{if(!r.ok)throw new Error("도구 목록을 불러올 수 없습니다.");return r.json();}).then(v=>{if(!Array.isArray(v) || v.some(item=>!item || typeof item!=="object" || ["id","label","category"].some(key=>typeof item[key]!=="string" || !item[key])))throw new Error("도구 목록 응답을 읽을 수 없습니다.");if(active)setTools([...v,...managementLookupPages.filter(currentLookupPage=>currentLookupPage.id==="combat" && !v.some(currentToolRecord=>currentToolRecord.id===currentLookupPage.id))].sort((a,b)=>a.label.localeCompare(b.label,"ko")))}).catch(e=>{if(active)setCatalogError(timedOut ? "도구 목록 조회 시간이 초과됐습니다. 다시 조회하세요." : requestErrorMessage(e))}).finally(()=>{clearTimeout(timeout);if(active)setCatalogLoading(false)});
    return()=>{active=false;clearTimeout(timeout);controller.abort();};},[catalogRevision]);
  const availableFields=new Map(tools.map(tool=>[toolField(tool),tool.category_label || tool.category]));
  const categories=new Map([...toolFieldLabels].filter(([id])=>availableFields.has(id)));
  for(const [id,label] of availableFields)if(!categories.has(id))categories.set(id,label);
  const previousCategory=tools.find(tool=>tool.category===category);
  const terms=search.trim().toLowerCase().split(/\s+/);
  const toolSearchAliases={"kimodo-generator":"키모도 김도"};
  const matchedTools=tools.filter(tool=>matchesToolField(tool,category) &&
    terms.every(term=>[tool.label,tool.id,tool.description,toolSearchAliases[tool.id] || ""].join(" ").toLowerCase().includes(term)));
  return <div className="tool-drawer-content">
      <label>도구 분야 <select value={category} onChange={e=>changeCategory(e.target.value)}>
        <option value="all">전체</option>
        {category!=="all" && !categories.has(category) && <option value={category}>{previousCategory ? "이전 분야 · "+(previousCategory.category_label || category) : category}</option>}
        {Array.from(categories,([id,label])=><option key={id} value={id}>{label || id}</option>)}
      </select></label>
      {catalogError && <div role="alert"><p>{catalogError}</p><button type="button" onClick={()=>{toolSearch.current?.focus();retryCatalog(value=>value+1);}}>도구 목록 다시 조회</button></div>}
      <Command label="도구 검색" shouldFilter={false} loop onKeyDownCapture={e=>{
        if(e.key==="Enter" && (e.nativeEvent.isComposing || e.nativeEvent.keyCode===229))e.stopPropagation();
      }}>
        <label className="tool-search-label">도구 검색<Command.Input ref={toolSearch} aria-label="도구 검색" placeholder="이름·기능 검색" maxLength={100} value={search} onValueChange={setSearch}/></label>
        {!catalogError && <p role="status">{catalogLoading ? "도구 목록을 불러오는 중입니다." : tools.length===0 ? "등록된 도구가 없습니다." : <>검색 결과 {matchedTools.length}건{!matchedTools.length && " · 검색어나 도구 분야를 바꿔 보세요."}</>}</p>}
        {search && <button type="button" onKeyDown={event=>{if(event.key==="Enter" || event.key===" ")event.stopPropagation();}} onClick={()=>{setSearch("");requestAnimationFrame(()=>toolSearch.current?.focus());}}>검색어 지우기</button>}
        {category!=="all" && <button type="button" onKeyDown={event=>{if(event.key==="Enter" || event.key===" ")event.stopPropagation();}} onClick={()=>{changeCategory("all");requestAnimationFrame(()=>toolSearch.current?.focus());}}>도구 분야 초기화</button>}
        <Command.List label="도구 카드 검색 결과">
          <div className="ui-card-gallery">
            {matchedTools.map(tool=><Command.Group className="tool-match ui-gallery-card" key={tool.id} heading={tool.label}>
              {!tool.pageOnly && <Command.Item aria-label={tool.label+" · 대화에 추가"} value={tool.id+"/chat"} onSelect={()=>chooseTool(tool.label,tool.id)}>대화에 추가</Command.Item>}
              {tool.review_path && <Command.Item aria-label={tool.label+(toolHistoryLink(tool.id) ? " · 생성 입력 새 창에서 열기" : " · 새 창에서 화면 열기")} value={tool.id+"/page"} onSelect={()=>window.open(reviewLink(tool.review_path),"_blank","noopener,noreferrer")}>{toolHistoryLink(tool.id) ? "생성 입력 새 창" : "새 창에서 열기"}</Command.Item>}
              {toolHistoryLink(tool.id) && <Command.Item aria-label={tool.label+" · 생성 이력 새 창에서 열기"} value={tool.id+"/history"} onSelect={()=>window.open(toolHistoryLink(tool.id,session),"_blank","noopener,noreferrer")}>생성 이력 새 창</Command.Item>}
            </Command.Group>)}
          </div>
        </Command.List>
      </Command>
    </div>;
}
