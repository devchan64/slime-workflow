import {managementRequestPaths} from './managementPaths.mjs';
import BattleEffects from './BattleEffects.jsx';
import React,{useEffect,useId,useRef,useState} from "react";
import ConversationLink from "./ConversationLink.jsx";
import {untilAborted} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";
import {validBattlefieldState,battlefieldLoadFailed,sameBattlefieldState,readBattlefieldMap,updateBattlefieldMap} from "./battlefieldState.mjs";
import {restoreLostFocus} from "./restoreLostFocus.mjs";
import {choiceLabels} from "./choiceLabels.mjs";

import {UNASSIGNED_MAP,outdoorReviewUrl} from './battlefieldState.mjs';
const RUNTIME_CATALOG = 'runtime-catalog';
const UI_BUNDLE_KIND = 'slime-ui-review';

export function BattlefieldControls({state,controlsRef,selectRef,cameraReasonId,onSelect,onRetry,onSpawn,onBlocked,onCamera}){
  const failed=battlefieldLoadFailed(state);
  const choices=choiceLabels(state.choices);
  return <div ref={controlsRef} className="battlefield-controls"><label className="battlefield-select">전투필드 선택<select ref={selectRef} value={state.field} onChange={event=>onSelect(event.target.value)}>
    {choices.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
    {!state.cameraReady && <p id={cameraReasonId}>{failed ? "전투필드 로드에 실패해 시점 조작을 사용할 수 없습니다. 다시 불러오거나 다른 전투필드를 선택하세요." : "전투필드 시점이 준비되면 표시와 확대를 조작할 수 있습니다."}</p>}
    {failed && <button type="button" onClick={onRetry}>현재 전투필드 다시 불러오기</button>}
    <fieldset disabled={!state.cameraReady} aria-describedby={!state.cameraReady ? cameraReasonId : undefined}><legend>전투필드 표시</legend>
      <label className="battlefield-checkbox"><input type="checkbox" checked={state.spawnRegionsVisible} onChange={event=>onSpawn(event.target.checked)}/>스폰지역 보기</label>
      <label className="battlefield-checkbox"><input type="checkbox" checked={state.blockedMarksVisible} onChange={event=>onBlocked(event.target.checked)}/>차단 표시 보기</label>
      <div className="ui-action-row" role="group" aria-label="전투필드 시점">
        {[["zoom-out","축소"],["zoom-in","확대"],["fit","전체 보기"],["reset","시점 복귀"]].map(([action,label])=><button key={action} type="button" onClick={()=>onCamera(action)}>{label}</button>)}
      </div>
    </fieldset><p role={failed ? "alert" : "status"}>{state.status.trim() || "전투필드 상태를 확인할 수 없습니다."}</p></div>;
}

export function BattlefieldError({error,cleanupFailed,retryRef,onRetry,href,defaultHref}){
  return <div><p role="alert">{error}{!cleanupFailed && " 재시도가 계속 실패하면 페이지를 다시 열어 주세요."}</p>{cleanupFailed ? <><a ref={retryRef} href={href}>전투필드 검수 페이지 다시 열기</a>{defaultHref && <> · <a href={defaultHref}>기본 전투필드로 열기</a></>}</> : <button ref={retryRef} type="button" onClick={onRetry}>전투필드 검수 다시 불러오기</button>}</div>;
}

export function BattlefieldHost({hostRef,state,error}){
  return <section ref={hostRef} hidden={Boolean(error)} aria-label="게임 전투필드 검수" aria-busy={!error && (!state || (!state.cameraReady && !battlefieldLoadFailed(state)))}/>;
}

export default function BattlefieldReview({targetReview=false}={}){
  const [catalogFields,setCatalogFields]=useState([]);
  const [preview,setPreview]=useState(null);
  const [selectedTarget,setSelectedTarget]=useState(null);
  const title=targetReview ? "전투필드 렌더러 테스트" : "전투필드 검수";
  const host=useRef(null),controller=useRef(null),pollTimer=useRef(null),controls=useRef(null),selectRef=useRef(null),retryRef=useRef(null),restoreFocus=useRef(false),retryPending=useRef(false);
  const [state,setState]=useState(null),[error,setError]=useState(""),[revision,retry]=useState(0);
  const [cleanupFailed,setCleanupFailed]=useState(false);
  const [mapRecords,setMapRecords]=useState([]),[mapError,setMapError]=useState("");
  const [selectedMap,setSelectedMap]=useState(()=>readBattlefieldMap(location.href) || (targetReview ? "meadow" : ""));
  useEffect(()=>{
    const abort=new AbortController();
    fetch(managementRequestPaths.battlefieldMaps,{signal:abort.signal,cache:"no-store"})
      .then(response=>{if(!response.ok)throw new Error("공식 맵 목록을 불러오지 못했습니다.");return response.json();})
      .then(records=>{if(!Array.isArray(records)||records.some(record=>!record || typeof record.id!=="string" || typeof record.name!=="string"))throw new Error("공식 맵 목록 형식 오류");setMapRecords(records);})
      .catch(problem=>{if(!abort.signal.aborted)setMapError(requestErrorMessage(problem));});
    return ()=>abort.abort();
  },[]);
  const cameraReasonId=useId();
  useEffect(()=>{document.title=title;},[title]);
  useEffect(()=>{
    if(!restoreFocus.current || (!state && !error))return;
    restoreFocus.current=false;restoreLostFocus(document,error ? retryRef.current : selectRef.current);
  },[state,error]);
  function dispose(){
    const previous=controller.current;controller.current=null;
    if(!previous)return null;
    try{previous.dispose();return null;}catch(problem){return problem;}
  }
  function fail(problem,mountIncomplete=false){
    if(controls.current?.contains(document.activeElement))restoreFocus.current=true;
    clearInterval(pollTimer.current);pollTimer.current=null;
    const cleanupError=dispose();setCleanupFailed(Boolean(cleanupError || mountIncomplete));setState(null);
    setError(requestErrorMessage(problem)+(cleanupError ? " · 전투필드 화면 정리에 실패했습니다. 페이지를 다시 열어 주세요. "+requestErrorMessage(cleanupError) : mountIncomplete ? " · 시작 중 화면 정리 여부를 확인할 수 없습니다. 페이지를 다시 열어 주세요." : ""));
  }
  function refresh(expectedField){
    const next=controller.current.readState();
    if(!validBattlefieldState(next))throw new Error("전투필드 검수 상태 형식을 확인할 수 없습니다.");
    if(expectedField!=null && next.field!==expectedField)throw new Error("선택한 전투필드 상태를 확인할 수 없습니다.");
    setState(previous=>sameBattlefieldState(previous,next) ? previous : next);
  }
  useEffect(()=>{
    const abort=new AbortController();
    let active=true,timedOut=false,mountIncomplete=false;
    const timeout=setTimeout(()=>{timedOut=true;abort.abort();},30000);
    setPreview(null);setSelectedTarget(null);setState(null);setError("");setCleanupFailed(false);
    async function read(url,errorMessage="전투필드 검수 번들을 불러올 수 없습니다."){
      const response=await untilAborted(fetch(url,{signal:abort.signal,cache:"no-store"}),abort.signal);
      if(!response.ok)throw new Error(errorMessage);
      return untilAborted(response.json(),abort.signal);
    }
    async function mount(){
      const catalog=await read(managementRequestPaths.managerSourceJson);
      if(!Array.isArray(catalog?.pages))throw new Error("전투필드 검수 목록 형식을 확인할 수 없습니다.");
      const page=catalog.pages.find(row=>new URL(row.path,location.origin).pathname.endsWith("/battlefield-preview.html"));
      if(!page)throw new Error("전투필드 검수 번들이 없습니다.");
      const url=new URL(page.path,location.origin);
      if(url.origin!==location.origin || !/^\/ui-[a-f0-9]{16}\/review\/battlefield-preview\.html$/.test(url.pathname))throw new Error("전투필드 검수 경로 오류");
      const base=new URL("../",url),manifest=await read(new URL("manifest.json",base));
      if(!Array.isArray(manifest?.pages) || !Array.isArray(manifest?.files))throw new Error("전투필드 검수 manifest 형식을 확인할 수 없습니다.");
      const entry=manifest.pages.find(row=>new URL(row.path,base).pathname===url.pathname);
      const path=manifest.componentModules?.[entry?.id];
      if(manifest.schemaVersion!==2 || manifest.kind!==UI_BUNDLE_KIND || !/^assets\/[\w-]+\.js$/.test(path) ||
        !manifest.files.some(file=>file.path===path && /^[a-f0-9]{64}$/.test(file.sha256)))throw new Error("검증된 전투필드 모듈을 찾을 수 없습니다.");
      const module=await import(new URL(path,base).href);
      if(abort.signal.aborted)return;
      if(typeof module.mountReviewPage!=="function")throw new Error("전투필드 검수 화면을 시작할 수 없습니다.");
      const query=new URLSearchParams(location.search);
      let battlefields;
      if(selectedMap){
        const source=await read(managementRequestPaths.battlefieldSourceRoot+encodeURIComponent(selectedMap),
          "공식 전투필드를 불러오지 못했습니다. 게임 콘텐츠 API 주소·인증 파일과 서버 버전을 확인하세요.");
        if(source.mapId!==selectedMap || source.source!==RUNTIME_CATALOG || !Array.isArray(source.fields) || !source.fields.length)throw new Error("공식 전투필드 목록을 확인할 수 없습니다.");
        battlefields=source.fields;
      }
      if(abort.signal.aborted)return;
      setCatalogFields(battlefields ?? []);
      mountIncomplete=true;
      controller.current=module.mountReviewPage(host.current,{targetReview,onPreview:setPreview,onTarget:setSelectedTarget,locale:query.get("locale") || "ko",field:query.get("field") || "all",overview:query.has("overview"),battlefields});
      if(!controller.current || ["dispose","readState","selectField","setSpawnRegionsVisible","adjustCamera"].some(name=>typeof controller.current[name]!=="function"))throw new Error("전투필드 검수 조작을 확인할 수 없습니다.");
      mountIncomplete=false;
      if(targetReview && (typeof controller.current.configurePreview!=="function" || typeof controller.current.selectTarget!=="function"))throw new Error("체급 비교를 지원하는 최신 전투필드 검수 번들이 필요합니다.");
      if(battlefields && !battlefields.every(field=>controller.current.readState().choices.some(choice=>choice[1]===field.id)))throw new Error("공식 전투필드 입력을 지원하는 검수 번들이 필요합니다.");
      refresh();pollTimer.current=setInterval(()=>{try{refresh();}catch(problem){fail(problem);}},1000);
    }
    untilAborted(mount(),abort.signal).catch(problem=>{if(active)fail(timedOut ? new Error("전투필드 검수 조회 시간이 초과됐습니다.") : problem,mountIncomplete);}).finally(()=>{clearTimeout(timeout);if(active)retryPending.current=false;});
    return ()=>{active=false;abort.abort();clearTimeout(timeout);clearInterval(pollTimer.current);pollTimer.current=null;dispose();};
  },[revision,selectedMap]);
  function select(field){
    try{controller.current.selectField(field);refresh(field);const url=new URL(location.href);url.searchParams.set("field",field);history.replaceState(history.state,"",url);}
    catch(problem){fail(problem);}
  }
  const back=outdoorReviewUrl(location.href,selectedMap);
  const currentField=catalogFields.find(field=>field.id===state?.field);
  const defaultField=new URL(location.href);const hasField=defaultField.searchParams.has("field");defaultField.searchParams.delete("field");
  return <article className={targetReview ? "battlefield-review target-review" : "battlefield-review"}><ConversationLink/><a href={back.href}>지도 검수로 돌아가기</a><h1>{title}</h1>
    <div className="battlefield-controls">
    <label className="battlefield-select">전투필드 데이터<select value={selectedMap} onChange={event=>{
      const currentMapIdentifier=event.target.value;
      history.replaceState(history.state,"",updateBattlefieldMap(location.href,currentMapIdentifier));
      setSelectedMap(currentMapIdentifier);
    }}>{!targetReview && <option value="">공개 샘플</option>}<option value={UNASSIGNED_MAP}>일반 조우 미연결 전투필드 · 공식 서버</option>{selectedMap && selectedMap!==UNASSIGNED_MAP && !mapRecords.some(record=>record.id===selectedMap) && <option value={selectedMap} disabled>{mapError ? "공식 맵 정보 확인 불가" : "공식 맵 정보 불러오는 중"}</option>}{mapRecords.map(record=><option key={record.id} value={record.id}>{record.name} · 공식 서버</option>)}</select></label>
    {currentField && <p>전장 ID {currentField.id} · 버전 {currentField.version} · 차단 {currentField.blocked?.length ?? 0}칸 · 아군 시작 {currentField.allySpawns?.length ?? 0}칸 · 적 시작 {currentField.enemySpawns?.length ?? 0}칸</p>}
    {mapError && <p role="status">공식 맵 목록을 사용할 수 없습니다: {mapError}</p>}
    {targetReview ? <>
      {state && <label className="battlefield-select">전투필드 선택<select ref={selectRef} value={state.field} onChange={event=>select(event.target.value)}>
        {choiceLabels(state.choices).map(([id,label])=><option key={id} value={id}>{label}</option>)}
      </select></label>}
      {state && <>
        {preview && <BattleEffects preview={preview} selected={selectedTarget} ready={state.cameraReady}
          configure={patch=>{try{controller.current.configurePreview(patch);}catch(problem){fail(problem);}}}
          select={id=>controller.current.selectTarget(id)}/>}
        <div className="ui-action-row" role="group" aria-label="전투필드 시점">
          {[["zoom-out","축소"],["zoom-in","확대"],["fit","전체 보기"],["reset","시점 복귀"]].map(([action,label])=><button key={action} disabled={!state.cameraReady} type="button" onClick={()=>controller.current.adjustCamera(action)}>{label}</button>)}
          <span role={battlefieldLoadFailed(state)?"alert":"status"}>{state.status}</span>
          {battlefieldLoadFailed(state) && <button type="button" onClick={()=>select(state.field)}>다시 불러오기</button>}
        </div>
      </>}
    </> : <>
    {selectedMap && <p>공식 서버의 실행 중 전투필드 카탈로그를 표시합니다. 게임 중인 전투나 맵 저장 상태와는 별개입니다.</p>}
    {selectedMap===UNASSIGNED_MAP && <p>일반 조우 목록에 없는 등록 전투필드입니다. 주변 배경은 검수용이며 실제 조우 지역을 뜻하지 않습니다.</p>}
    </>}
    </div>
    {error && <BattlefieldError error={error} cleanupFailed={cleanupFailed} retryRef={retryRef} href={location.href} defaultHref={hasField ? defaultField.href : undefined} onRetry={event=>{if(retryPending.current)return;retryPending.current=true;restoreFocus.current=document.activeElement===event.currentTarget;setError("");retry(value=>value+1);}}/>}
    {!state && !error && <p role="status">전투필드 검수 화면을 불러오는 중입니다.</p>}
    {!targetReview && state && <BattlefieldControls state={state} controlsRef={controls} selectRef={selectRef} cameraReasonId={cameraReasonId} onSelect={select}
      onRetry={event=>{const restore=document.activeElement===event.currentTarget;select(state.field);if(restore)requestAnimationFrame(()=>restoreLostFocus(document,selectRef.current));}}
      onSpawn={visible=>{try{controller.current.setSpawnRegionsVisible(visible);refresh();}catch(problem){fail(problem);}}}
      onBlocked={visible=>{try{controller.current.setBlockedMarksVisible(visible);refresh();}catch(problem){fail(problem);}}}
      onCamera={action=>{try{controller.current.adjustCamera(action);}catch(problem){fail(problem);}}}/>}
    <BattlefieldHost key={`${revision}:${selectedMap}`} hostRef={host} state={state} error={error}/>
  </article>;
}
