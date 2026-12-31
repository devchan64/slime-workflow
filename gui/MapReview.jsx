import MapOcclusionReview from "./MapOcclusionReview.jsx";
import { brushTool } from './ui/map/map-brush-controls.js';
import { draftAction, mapObjectKind } from './mapDraftIds.mjs';
import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import MapSelectionPanel from "./MapSelectionPanel.jsx";
import {billboardFactory,compareWallTiles} from "./mapBatch.mjs";
import {mapComponents} from "./mapComponents.mjs";
import MapPaletteEditor from "./MapPaletteEditor.jsx";
import React,{useEffect,useId,useRef,useState} from "react";

import {managementCommand,untilAborted} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";
import {progressDeadline} from "./progressDeadline.mjs";
import ActionButton from "./ActionButton.jsx";
import MapDraftWarning from "./MapDraftWarning.jsx";
import {restoreLostFocus,visibleFocusTarget} from "./restoreLostFocus.mjs";
import {validMapDraftPreview,mapDraftSaveReason,isMapCellDirty,invalidMapCellHeight,readMapCell} from "./mapDraftPreview.mjs";
import usePageTitle from "./usePageTitle.js";
import ConversationLink from "./ConversationLink.jsx";

const mapLoadIdleTimeoutMs=90000;
const terrainTools = new Set([brushTool.raise, brushTool.lower, brushTool.floor, brushTool.wall]);

export function MapDraftFileInput({cellDirty,error,onFile,inputRef}){
  return <><label>초안 JSON 불러오기<input ref={inputRef} type="file" accept=".json,application/json" disabled={cellDirty} aria-invalid={error ? true : undefined} aria-describedby={[cellDirty && "map-cell-pending-reason",error && "map-import-error"].filter(Boolean).join(" ") || undefined} onChange={event=>{
    const file=event.target.files[0],focused=event.currentTarget===document.activeElement;event.target.value="";onFile(file,focused);
  }}/></label>{error && <p id="map-import-error" role="alert">{error}</p>}</>;
}

function invalidMapCoordinate(value,max){
  return value.trim()==="" || !Number.isInteger(Number(value)) || Number(value)<0 || (max!==undefined && Number(value)>max);
}

export function MapCoordinateInput({axis,value,max,onChange,label,descriptionId}){
  const errorId=useId();
  const invalid=invalidMapCoordinate(value,max);
  const hint=descriptionId || errorId;
  return <div><label>{label || `셀 ${axis} (0부터 시작)`}<input type="number" required min="0" max={max} step="1" value={value} aria-invalid={invalid || undefined} aria-describedby={invalid ? hint : undefined} onChange={event=>onChange(event.target.value)}/></label>{invalid && <small id={hint}>{label || axis} 입력에는 {max===undefined ? "0 이상의 정수를 입력하세요." : `0~${max}의 정수를 입력하세요.`}</small>}</div>;
}

export function MapReviewNavigation({field,destination,onNavigate,saving,cellDirty,unsafeAutosave}){
  const help=[saving && "map-saving-status",cellDirty && "map-cell-pending-reason",unsafeAutosave && "map-storage-failure"].filter(Boolean).join(" ") || undefined;
  return <nav aria-label="지도 검수 이동"><a href={destination(field?"town":"field")} onClick={onNavigate} aria-describedby={help}>{field?"도시맵":"야외필드"} 검수</a> · <a href={destination("battle")} onClick={onNavigate} aria-describedby={help}>전투필드 검수</a></nav>;
}

export function mapSelectionReasons({draft,field,reading,saving}){
  return [draft && "map-change-reason",field && reading && (saving ? "map-saving-status" : "map-reading-status")].filter(Boolean).join(" ") || undefined;
}

export function mapBrushFailure(stroke,error){
  const first=stroke?.[0],last=stroke?.[stroke.length-1];
  const position=point=>point && Number.isInteger(point.column) && Number.isInteger(point.row) ? `열 ${point.column} · 행 ${point.row}` : "위치 확인 불가";
  const range=first && last && first!==last ? `시작 ${position(first)} · 끝 ${position(last)}` : position(first);
  return {summary:`${range} · ${stroke?.length || 0}곳 · ${requestErrorMessage(error)}`,points:(stroke || []).map(point=>({position:position(point),object:typeof point.object==="string" ? point.object : ""}))};
}

export function MapBrushErrors({errors,onDismiss}){
  if(!errors.length)return null;
  return <section className="map-brush-errors" aria-label="브러시 편집 오류"><p role="alert">브러시 획 {errors.length}개가 초안에 반영되지 않았습니다. 원인을 확인하고 다시 그리세요.</p><ol>{errors.map((error,index)=><li key={index}>{error.summary}<details><summary>적용 대상 {error.points.length}곳 보기</summary><ol>{error.points.map((point,pointIndex)=><li key={pointIndex}>{point.position}{point.object && ` · 배치 ${point.object}`}</li>)}</ol></details></li>)}</ol><button type="button" onClick={onDismiss}>브러시 오류 안내 닫기</button></section>;
}

export default function MapReview(){
  const field=location.pathname.replace(/\/$/,"").endsWith("/field-map");
  const title=field?"야외필드":"도시맵";
  usePageTitle(title+" 검수",false);
  const [cell,setCell]=useState(null),[reading,setReading]=useState(false);
  const heightHelpId=useId();
  const [cellOriginal,setCellOriginal]=useState(null);
  const [source,setSource]=useState(null),[draft,setDraft]=useState(null),[preview,setPreview]=useState(null);
  const [past,setPast]=useState([]),[future,setFuture]=useState([]);
  const [texture,setTexture]=useState(""),[objectId,setObjectId]=useState("");
  const [cellColumn,setCellColumn]=useState("0"),[cellRow,setCellRow]=useState("0");
  const [comparison,setComparison]=useState(null);
  const comparisonRequest=useRef(null);
  const [batch,setBatch]=useState(false);
  const overlay=useRef(null);
  const [editing,setEditing]=useState(false);
  const [billboardFile,setBillboardFile]=useState(null),[billboardColumn,setBillboardColumn]=useState('0'),[billboardRow,setBillboardRow]=useState('0'),[billboardHeight,setBillboardHeight]=useState('160'),[billboardPreview,setBillboardPreview]=useState(false);
  const [billboardProperties,setBillboardProperties]=useState('');
  const [wall,setWall]=useState("");
  const [floor,setFloor]=useState("");
  const [brush,setBrush]=useState(brushTool.pan),[strokeCount,setStrokeCount]=useState(0);
  const [storageNotice,setStorageNotice]=useState("");
  const [saving,setSaving]=useState(false);
  const [saveUncertain,setSaveUncertain]=useState(false);
  const [storageFailed,setStorageFailed]=useState(false);
  const [importError,setImportError]=useState("");
  const [brushErrors,setBrushErrors]=useState([]);
  const [recovery,setRecovery]=useState(null);
  const readRequest=useRef(null),importRequest=useRef(null),savingRef=useRef(false),cellFormRef=useRef(null),cellFocusOrigin=useRef(null),feedbackRef=useRef(null),feedbackFocusOrigin=useRef(null),restorePreviewFocus=useRef(false),importInputRef=useRef(null),restoreImportFocus=useRef(false),discardedRecovery=useRef(new Set());
  useEffect(()=>()=>{readRequest.current?.abort();importRequest.current?.abort();},[]);
  async function readMap(command,payload){
    const controller=new AbortController();readRequest.current=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    try{return await untilAborted(managementCommand(managementServiceIds.mapAssets,command,payload,{signal:controller.signal}),controller.signal);}
    catch(problem){if(timedOut)throw new Error("지도 조회 또는 초안 검증 시간이 초과됐습니다. 다시 시도하세요.");throw problem;}
    finally{clearTimeout(timeout);if(readRequest.current===controller)readRequest.current=null;}
  }
  async function applyMapPreview(render){
    const controller=new AbortController();readRequest.current=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    try{await untilAborted(window.mapReviewApplyDraft(render,{signal:controller.signal}),controller.signal);}
    catch(error){if(timedOut)throw new Error("지도 미리보기 적용 시간이 초과됐습니다. 다시 시도하세요.");throw error;}
    finally{clearTimeout(timeout);if(readRequest.current===controller)readRequest.current=null;}
  }
  function downloadDraft(map,text){
    const url=URL.createObjectURL(new Blob([text],{type:"application/json"}));
    const link=document.createElement("a");link.href=url;link.download=map+"-draft.json";
    link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  async function importDraft(file,focused=false){
    if(!file || importRequest.current || readRequest.current || savingRef.current)return;
    if(window.mapReviewBrushActive || window.mapReviewBrushBusy || window.mapReviewBrushQueue?.length){setImportError("진행 중이거나 대기 중인 브러시 편집을 먼저 처리한 뒤 파일을 다시 선택하세요.");return;}
    restoreImportFocus.current=focused;
    const controller=new AbortController();importRequest.current=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setImportError("");setReading(true);
    try{
      const text=await untilAborted(file.text(),controller.signal);
      clearTimeout(timeout);
      let record;
      try{record=JSON.parse(text);}catch{throw new Error("올바른 JSON 초안 파일을 선택하세요.");}
      if(!record || typeof record!=="object" || Array.isArray(record))throw new Error("올바른 JSON 초안 파일을 선택하세요.");
      const next=record.version===1?record.state?.draft:record;
      if(next?.map!==draft.map || next.revision!==draft.revision)throw new Error("현재 지도와 원본 리비전이 일치하는 초안을 선택하세요.");
      if(controller.signal.aborted)return;
      await applyDraft(next,draftAction.import);
    }catch(error){if(timedOut)setImportError("초안 파일 읽기 시간이 초과됐습니다. 파일을 다시 선택하세요.");else if(!controller.signal.aborted)setImportError(requestErrorMessage(error));}
    finally{clearTimeout(timeout);if(importRequest.current===controller)importRequest.current=null;if(!controller.signal.aborted || timedOut)setReading(false);}
  }
  async function discardDraft(event){
    if(readRequest.current || importRequest.current || savingRef.current)return;
    if(window.mapReviewBrushActive || window.mapReviewBrushBusy || window.mapReviewBrushQueue?.length){setFeedback("진행 중이거나 대기 중인 브러시 편집을 먼저 처리하세요.");return;}
    if(!window.confirm("현재 지도의 미저장 초안과 편집 이력을 버릴까요?"))return;
    feedbackFocusOrigin.current=event?.currentTarget===document.activeElement ? event.currentTarget : null;
    setFeedback("");setReading(true);
    try{
      const fresh=await readMap(managementCommandIds.mapEditLoad,{map:draft.map});
      await applyMapPreview(fresh.render);
      let storageError="";
      try{sessionStorage.removeItem(storageKey(draft.map));discardedRecovery.current.delete(draft.map);}
      catch(error){discardedRecovery.current.add(draft.map);storageError="탭 임시본을 삭제하지 못했습니다. 페이지를 다시 열면 이전 초안이 자동 복원될 수 있습니다. "+requestErrorMessage(error);}
      setCell(null);setSource(null);setDraft(null);setPreview(null);
      setPast([]);setFuture([]);setBrush(brushTool.pan);setStorageFailed(false);setSaveUncertain(false);setStorageNotice(storageError);setFeedback("지도 원본을 다시 불러왔습니다.");
    }catch(error){setFeedback(requestErrorMessage(error));}
    finally{setReading(false);}
  }
  function discardRecovery(){
    try{
      if(sessionStorage.getItem(storageKey(recovery.map))!==recovery.raw){
        setFeedback("임시본이 변경되었습니다. 셀을 다시 조회하세요.");return;
      }
      sessionStorage.removeItem(storageKey(recovery.map));setRecovery(null);
      setFeedback("임시본을 삭제했습니다. 셀을 다시 조회해 현재 원본으로 시작하세요.");
    }catch(error){setFeedback(requestErrorMessage(error));}
  }
  const storageKey=map=>"slime-map-editor-draft-v1:"+map;
  useEffect(()=>{
    if(!draft || (!past.length && !future.length))return;
    try{
      sessionStorage.setItem(storageKey(draft.map),JSON.stringify({version:1,savedAt:new Date().toISOString(),
        state:{snapshot:source,draft,history:past,future}}));
      discardedRecovery.current.delete(draft.map);
      setStorageFailed(false);
      setStorageNotice("현재 탭에 초안과 편집 이력을 보관했습니다.");
    }catch(error){setStorageFailed(true);setStorageNotice("탭 임시저장 실패 · "+requestErrorMessage(error));}
  },[draft,past,future,source]);
  useEffect(()=>{if(!draft)setImportError("");},[draft]);
  const placed=draft?.objects || [];
  const sourceHeight=cell && source.terrain.elevations[cell.row][cell.column];
  const cellDirty=isMapCellDirty(cell,cellOriginal);
  const unsafeAutosave=Boolean(draft && (past.length || future.length) && storageFailed);
  useEffect(()=>{
    const warn=event=>{if(cellDirty || unsafeAutosave || saving || saveUncertain || (field && (window.mapReviewBrushActive || window.mapReviewBrushBusy || window.mapReviewBrushQueue?.length))){event.preventDefault();event.returnValue=true;}};
    window.addEventListener("beforeunload",warn);
    return ()=>window.removeEventListener("beforeunload",warn);
  },[cellDirty,unsafeAutosave,saving,saveUncertain,field]);
  const atCell=item=>cell && item.position.column===cell.column && item.position.row===cell.row;
  const selectedObject=placed.find(item=>item.id===objectId);
  function addObject(event){
    const object=billboardFactory(placed)(cell,texture);
    applyDraft({...draft,objects:[...placed,object]},draftAction.edit,null,event);
  }
  function moveObject(event){
    const objects=placed.map(item=>item.id===objectId?{...item,position:{column:cell.column,row:cell.row}}:item);
    applyDraft({...draft,objects},draftAction.edit,null,event);
  }
  function editCell(key,value){
    setCell({...cell,[key]:value});setPreview(null);
  }
  async function previewCell(event){
    event.preventDefault();
    if(invalidMapCellHeight(cell.height))return;
    restorePreviewFocus.current=event.currentTarget.contains(document.activeElement);
    const {column,row,tile,height,blocked}=cell;
    const cells=draft.cells.filter(item=>item.column!==column || item.row!==row);
    const next={...draft,cells:[...cells,{column,row,tile,height:Number(height),blocked,...(cell.wall?{wall:cell.wall}:{})}]};
    await applyDraft(next,draftAction.cell);
  }
  async function applyDraft(next,action,stroke=null,event=null){
    if(readRequest.current || savingRef.current || (importRequest.current && action!==draftAction.import))return;
    if(action!==draftAction.brush && (window.mapReviewBrushActive || window.mapReviewBrushBusy || window.mapReviewBrushQueue?.length)){setFeedback("진행 중이거나 대기 중인 브러시 편집을 먼저 처리하세요. 셀 입력이 변경됐다면 취소한 뒤 다시 시도하세요.");return;}
    if(cellDirty && action!==draftAction.cell){setFeedback("변경한 셀 입력을 먼저 검증하거나 셀 입력 취소를 선택하세요.");return;}
    if(event)restorePreviewFocus.current=document.activeElement===event.currentTarget;
    setReading(true);setPreview(null);setFeedback("");
    try{
      const result=await readMap(managementCommandIds.mapEditPreview,next);
      if(!validMapDraftPreview(result))throw new Error("초안 검증 결과 형식을 확인할 수 없습니다.");
      await applyMapPreview(result.render);
      if(action===draftAction.undo){
        setPast(past.slice(0,-1));setFuture([...future,draft]);setCell(null);setCellOriginal(null);
      }else if(action===draftAction.redo){
        setFuture(future.slice(0,-1));setPast([...past,draft]);setCell(null);setCellOriginal(null);
      }else{
        setPast([...past,draft]);setFuture([]);
        if(action===draftAction.import){setCell(null);setCellOriginal(null);}
        else if(cell){const updated=next.cells.find(item=>item.column===cell.column && item.row===cell.row);if(updated){setCell(updated);setCellOriginal(updated);}}
      }
      setStorageFailed(true);setDraft(next);setPreview(result);
      setFeedback("검증 완료 · 변경 셀 "+result.cells+"개"+(Number.isInteger(result.objects) && result.objects>=0 ? " · 배치물 총 "+result.objects+"개" : "")+" · 도달 가능 "+result.reachable+"칸");
    }catch(error){
      if(action===draftAction.import)throw error;
      if(action===draftAction.brush)setBrushErrors(errors=>[...errors,mapBrushFailure(stroke,error)]);
      else setFeedback(requestErrorMessage(error));
    }
    finally{setReading(false);}
  }
  async function save(event){
    if(savingRef.current || readRequest.current || importRequest.current || mapDraftSaveReason(preview))return;
    if(window.mapReviewBrushActive || window.mapReviewBrushBusy || window.mapReviewBrushQueue?.length){setFeedback("진행 중이거나 대기 중인 브러시 편집을 먼저 처리하세요.");return;}
    restorePreviewFocus.current=Boolean(event && event.currentTarget===document.activeElement);
    savingRef.current=true;
    const controller=new AbortController();let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},90000);
    setSaving(true);setReading(true);setPreview(null);setFeedback("");
    try{
      const result=await untilAborted(managementCommand(managementServiceIds.mapAssets,managementCommandIds.mapEditSave,{...draft,token:preview.token},{signal:controller.signal}),controller.signal);
      if(result.map!==draft.map || result.saved!==true)throw new Error("저장 결과를 확인할 수 없습니다.");
      try{sessionStorage.removeItem(storageKey(draft.map));discardedRecovery.current.delete(draft.map);setStorageNotice("");}
      catch(error){discardedRecovery.current.add(draft.map);setStorageNotice("저장 후 탭 임시본을 삭제하지 못했습니다. 페이지를 다시 열면 이전 초안이 자동 복원될 수 있습니다. "+requestErrorMessage(error));}
      setPast([]);setFuture([]);setCell(null);setSource(null);setDraft(null);setStorageFailed(false);setSaveUncertain(false);setFeedback(result.map+" 저장 완료");
    }catch(error){setSaveUncertain(true);setFeedback("저장 결과를 확인하지 못했습니다. 다시 저장하기 전에 원본 상태를 확인하세요. · "+(timedOut ? "저장 응답 시간이 초과됐습니다." : requestErrorMessage(error)));}
    finally{clearTimeout(timeout);savingRef.current=false;setSaving(false);setReading(false);}
  }
  async function inspectSaveRevision(event){
    if(!draft || readRequest.current || importRequest.current || savingRef.current)return;
    restorePreviewFocus.current=Boolean(event && event.currentTarget===document.activeElement);
    setReading(true);setFeedback("");
    try{
      const result=await readMap(managementCommandIds.mapEditLoad,{map:draft.map});
      if(result?.map!==draft.map || typeof result.revision!=="string" || !result.revision)throw new Error("원본 리비전을 확인할 수 없습니다.");
      setFeedback((result.revision===draft.revision ? "조회 시점에 원본 리비전이 초안의 기준과 같습니다." : "조회 시점에 원본 리비전이 초안의 기준과 다릅니다.")+" 저장이 아직 진행 중일 수 있으므로 이 조회만으로 저장 완료 여부를 판단할 수 없습니다. 초안을 보관하고 원본 상태를 확인하세요.");
    }catch(error){setFeedback("원본 상태 조회 실패 · "+requestErrorMessage(error));}
    finally{setReading(false);}
  }
  async function inspectCell(override=null,component=null){
    if(readRequest.current || importRequest.current || savingRef.current)return;
    if(window.mapReviewBrushActive || window.mapReviewBrushBusy || window.mapReviewBrushQueue?.length){setFeedback("진행 중이거나 대기 중인 브러시 편집을 먼저 처리하세요.");return;}
    if(cellDirty){setFeedback("변경한 셀 입력을 먼저 검증하거나 셀 입력 취소를 선택하세요.");return;}
    const selected=override || window.mapReviewSelectedCell;
    if(!selected){setFeedback("지도를 눌러 셀을 선택하거나 아래 열·행을 입력해 조회하세요.");return;}
    const focusAtStart=document.activeElement;
    setReading(true);
    try{
      const map=window.mapReviewControlOptions().selected;
      const snapshot=source?.map===map ? source : await readMap(managementCommandIds.mapEditLoad,{map});
      const originalCell=readMapCell(snapshot,map,selected);
      setSource(snapshot);window.mapReviewSelectedCell=selected;
      let current=draft;
      if(!current){
        let raw;
        try{if(!discardedRecovery.current.has(map))raw=sessionStorage.getItem(storageKey(map));}
        catch(error){setStorageNotice("탭 임시저장을 사용할 수 없습니다. "+requestErrorMessage(error));}
        setRecovery(null);
        if(raw){
          setRecovery({map,raw});
          const saved=JSON.parse(raw),state=saved.state;
          if(saved.version!==1 || !Array.isArray(state?.history) || !Array.isArray(state.future) ||
            ![state.draft,...state.history,...state.future].every(item=>item?.map===map && item.revision===snapshot.revision &&
              Array.isArray(item.cells) && Array.isArray(item.objects)))throw new Error("원본 리비전 또는 임시본 형식이 달라 복원할 수 없습니다.");
          const checked=await readMap(managementCommandIds.mapEditPreview,state.draft);
          if(!validMapDraftPreview(checked))throw new Error("복원 초안 검증 결과 형식을 확인할 수 없습니다.");
          await applyMapPreview(checked.render);
          setRecovery(null);current=state.draft;setStorageFailed(true);setPast(state.history);setFuture(state.future);setPreview(checked);
        }else current={map,revision:snapshot.revision,cells:[],
        objects:snapshot.tiles.objects.filter(item=>item.kind===mapObjectKind.decoration),
        ...(snapshot.terrain.terrainEffects?{terrainEffects:snapshot.terrain.terrainEffects}:{})};
        setDraft(current);
      }
      // 탭 임시본을 복원하면 선택한 배치가 이동하거나 삭제됐을 수 있다.
      const target=component ? mapComponents(componentView.read()).find(item=>item.key===component.key)?.position : selected;
      if(!target)throw new Error("현재 초안에서 해당 구성물을 찾을 수 없습니다. 목록을 다시 확인하세요.");
      const {column,row}=target;
      const nextCell={...(component ? readMapCell(snapshot,map,target) : originalCell),
        ...current.cells.find(item=>item.column===column && item.row===row)};
      if(component){
        window.mapReviewSelectedCell=target;
        const billboard=current.objects.find(item=>item.id===component.billboardId);
        setObjectId(billboard?.id ?? "");
        setCellColumn(String(column));
        setCellRow(String(row));
        window.mapReviewEditingEnabled=true;
        setEditing(true);
        setBrush(brushTool.pan);
        requestAnimationFrame(()=>cellFormRef.current?.scrollIntoView({block:"nearest"}));
      }
      cellFocusOrigin.current=focusAtStart;setCell(nextCell);setCellOriginal(nextCell);
      setFeedback("");
    }catch(error){feedbackFocusOrigin.current=focusAtStart;setFeedback(requestErrorMessage(error));requestAnimationFrame(()=>{if(document.activeElement===focusAtStart || document.activeElement===document.body)feedbackRef.current?.focus();});}
    finally{setReading(false);}
  }
  const [mapSize,setMapSize]=useState(null),[feedback,setFeedback]=useState("");
  const viewControlsRef=useRef(null);
  const mapChooserRef=useRef(null);
  const cellPanelRef=useRef(null);
  const toolsRef=useRef(null);
  const ready=Boolean(mapSize);
  const [componentView,setComponentView]=useState(null);
  // 렌더러가 적용한 초안만 색인한다. 검증 실패 시 이전 목록을 유지한다.
  const components=React.useMemo(()=>componentView ? mapComponents(componentView.read()) : [],[componentView,draft]);
  const setSelectionMode=React.useCallback(enabled=>{
    setBatch(enabled);
    setBrush(brushTool.pan);
  },[]);
  useEffect(()=>()=>{comparisonRequest.current?.abort();},[]);
  async function compareWalls(texture,selection){
    if(reading || draft || comparisonRequest.current || comparison)return;
    const plan=compareWallTiles(componentView.read(),selection,texture);
    if(!plan.count){setFeedback("선택한 벽면이 이미 같은 타일입니다.");return;}
    const controller=new AbortController();
    comparisonRequest.current=controller;
    setReading(true);
    try{
      await componentView.compareWalls(plan.overrides,texture,controller.signal);
      setComparison({texture,count:plan.count});
    }catch(error){if(!controller.signal.aborted)setFeedback(requestErrorMessage(error));}
    finally{comparisonRequest.current=null;setReading(false);}
  }
  function restoreWalls(){
    try{componentView.restoreWalls();setComparison(null);}
    catch(error){setFeedback(requestErrorMessage(error));}
  }
  function locateComponent(entry){
    try{componentView.locate(entry);}
    catch(error){setFeedback(requestErrorMessage(error));}
  }
  useEffect(()=>{if(reading || !cellFocusOrigin.current)return;const origin=cellFocusOrigin.current;cellFocusOrigin.current=null;if(document.activeElement===origin || document.activeElement===document.body)focusMapSection(cellFormRef);},[reading,cell]);
  useEffect(()=>{if(reading || !feedback || !feedbackFocusOrigin.current)return;const origin=feedbackFocusOrigin.current;feedbackFocusOrigin.current=null;if(document.activeElement===origin || document.activeElement===document.body)feedbackRef.current?.focus();},[reading,feedback]);
  useEffect(()=>{if(!reading && feedback && restorePreviewFocus.current){restorePreviewFocus.current=false;restoreLostFocus(document,feedbackRef.current);}},[reading,feedback]);
  useEffect(()=>{if(reading || !restoreImportFocus.current)return;restoreImportFocus.current=false;const target=importInputRef.current;if(target?.isConnected && !target.matches(':disabled'))restoreLostFocus(document,visibleFocusTarget(target));},[reading,importError]);
  const [loadError,setLoadError]=useState("");
  const recoveryParams=new URLSearchParams({mapKind:field?"field":"town"});
  const recoveryMap=new URLSearchParams(location.search).get("map");
  if(recoveryMap)recoveryParams.set("map",recoveryMap);
  const recoverySession=new URLSearchParams(location.search).get("session");
  if(recoverySession)recoveryParams.set("session",recoverySession);
  useEffect(()=>{
    let active=true,timeoutStage="";
    const controller=new AbortController();
    const cancelDeadline=progressDeadline(window,"map-review-load-progress",()=>{
      timeoutStage=document.getElementById("status")?.textContent || "지도 초기화 중";
      controller.abort();
    },mapLoadIdleTimeoutMs);
    setLoadError("");setMapSize(null);
    const url=new URL(location.href);
    url.searchParams.set("mapKind",field?"field":"town");
    history.replaceState(history.state,"",url);
    untilAborted(import(new URL("/isloon-map-review/block-map-review.js",location.origin).href),controller.signal).then(({mapGridSize,componentView})=>{
      if(active){setMapSize(mapGridSize);setComponentView(componentView);}
    }).catch(error=>{if(active)setLoadError(timeoutStage ? mapLoadIdleTimeoutMs/1000+"초 동안 로딩 진행이 없어 중단했습니다. 마지막 단계 · "+timeoutStage : requestErrorMessage(error));}).finally(cancelDeadline);
    return ()=>{active=false;cancelDeadline();controller.abort();};
  },[field]);
  useEffect(()=>{
    if(!field || !ready)return;
    const receive=()=>setStrokeCount(value=>value+1);
    window.addEventListener("map-editor-brush",receive);
    return ()=>window.removeEventListener("map-editor-brush",receive);
  },[field,ready]);
  useEffect(()=>{
    if(!field || !ready)return;
    window.mapReviewBrushTool=draft && !cellDirty && !batch ? brush : brushTool.pan;
    window.mapReviewBrushTexture=texture;window.mapReviewBrushTile=floor;window.mapReviewBrushWall=wall;
  },[field,ready,brush,draft,floor,wall,texture,cellDirty,batch]);
  useEffect(()=>{if(!field || !ready)return;window.mapReviewBrushReadOnly=reading;return()=>{window.mapReviewBrushReadOnly=false;};},[field,ready,reading]);
  useEffect(()=>{
    const queue=window.mapReviewBrushQueue;
    if(reading || readRequest.current || importRequest.current || savingRef.current || cellDirty || !draft || !queue?.length)return;
    const stroke=queue.shift();
    try{
      const cells=new Map(draft.cells.map(item=>[[item.column,item.row].join(","),item]));
      let objects=[...draft.objects];
      const makeBillboard=billboardFactory(objects);
      for(const {column,row,tool,tile,wall:wallTile,texture:asset,object:id} of stroke){
        if(tool===brushTool.place){
          if(!source.textures.includes(asset))throw new Error("배치할 빌보드 에셋을 선택하세요.");
          objects.push(makeBillboard({column,row},asset));
          continue;
        }
        if(tool===brushTool.delete){
          objects=objects.filter(item=>item.id!==id);
          continue;
        }
        if(!terrainTools.has(tool))throw new Error("지원하지 않는 지도 브러시입니다.");
        const key=[column,row].join(",");
        const current=cells.get(key) || {column,row,tile:source.tiles.rows[row][column],
          height:source.terrain.elevations[row][column],
          blocked:source.terrain.blocked.some(([x,y])=>x===column && y===row)};
        if(tool===brushTool.wall){
          if(!source.wall_tiles?.includes(wallTile))throw new Error("벽면 타일을 선택하세요.");
          cells.set(key,{...current,wall:wallTile});
          continue;
        }
        if(tool===brushTool.floor){
          if(!Object.hasOwn(source.codes,tile))throw new Error("바닥 브러시용 타일을 선택하세요.");
          cells.set(key,{...current,tile,blocked:current.blocked || source.blocked_tile_codes.includes(tile)});
          continue;
        }
        const height=current.height+(tool===brushTool.raise?1:-1);
        if(height<0 || height>20)throw new Error("높이는 0~20 범위입니다.");
        cells.set(key,{...current,height});
      }
      setCell(null);
      applyDraft({...draft,objects,cells:[...cells.values()]},draftAction.brush,stroke).finally(()=>{
        window.mapReviewBrushBusy=false;window.mapReviewFlushBrushQueue?.();
      });
    }catch(error){
      setBrushErrors(errors=>[...errors,mapBrushFailure(stroke,error)]);window.mapReviewBrushBusy=false;window.mapReviewFlushBrushQueue?.();
    }
  },[strokeCount,reading,draft,cellDirty]);
  const destination=kind=>{
    const url=new URL(location.href);
    url.pathname="/management/frame/map-review/";
    url.searchParams.delete("map");url.searchParams.set("mapKind",kind);
    return url.href;
  };
  async function exportImage(){
    try{setFeedback(await window.mapReviewExportImage());}
    catch(error){setFeedback(requestErrorMessage(error));}
  }
  function guardNavigation(event){
    const brushPending=field && (window.mapReviewBrushActive || window.mapReviewBrushBusy || window.mapReviewBrushQueue?.length);
    if((cellDirty || unsafeAutosave || saving || brushPending) && event.button===0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey){event.preventDefault();setFeedback(saving ? "지도 저장 결과를 확인하는 중입니다." : brushPending ? "진행 중이거나 대기 중인 브러시 편집을 먼저 처리하세요. 셀 입력이 변경됐다면 취소한 뒤 다시 시도하세요." : cellDirty ? "변경한 셀 입력을 먼저 검증하거나 셀 입력 취소를 선택하세요." : "탭 임시저장을 확인하지 못했습니다. 이동 전 초안을 저장하거나 JSON으로 내려받으세요.");}
  }
  const maxColumn=mapSize ? mapSize.columns-1 : undefined,maxRow=mapSize ? mapSize.rows-1 : undefined;
  const coordinateErrors=[
    invalidMapCoordinate(cellColumn,maxColumn) && "map-cell-column-error",
    invalidMapCoordinate(cellRow,maxRow) && "map-cell-row-error"
  ].filter(Boolean);
  const height=Number(billboardHeight);
  const invalidBillboardHeight=!Number.isInteger(height) || height<1 || height>1000;
  const billboardReasons=[!billboardFile && "temporary-billboard-file-help",invalidMapCoordinate(billboardColumn,maxColumn) && "temporary-billboard-column-error",invalidMapCoordinate(billboardRow,maxRow) && "temporary-billboard-row-error",invalidBillboardHeight && "temporary-billboard-height-error"].filter(Boolean);
  return <article className="map-review">
    <header className="map-review-header">
      <h1 id="map-title" tabIndex={-1}>{title} 검수</h1>
      <MapReviewNavigation field={field} destination={destination} onNavigate={guardNavigation} saving={saving} cellDirty={cellDirty} unsafeAutosave={unsafeAutosave}/>
      <ConversationLink/>
    </header>
    {loadError && <section className="map-load-error" role="alert">
      <h2>지도를 불러오지 못했습니다</h2>
      <p>{loadError}</p>
      <div className="ui-action-row">
        <button type="button" onClick={()=>location.reload()}>다시 불러오기</button>
        <a href={"/management/frame/map-review/?"+recoveryParams} target="_blank" rel="noopener noreferrer">새 탭에서 지도 검수 열기</a>
      </div>
    </section>}
    <fieldset ref={mapChooserRef} className="map-view-controls ui-control-panel" disabled={!ready} aria-describedby={!ready ? "status" : undefined} tabIndex={-1}><legend>지도 선택과 내보내기</legend>
      <div className="map-chooser-row">
        <div className="ui-select-action"><label>맵 선택<select id="map-select" disabled={Boolean(draft) || reading} aria-describedby={mapSelectionReasons({draft,field,reading,saving})}/></label><button id="load-map" disabled={Boolean(draft) || reading} aria-describedby={mapSelectionReasons({draft,field,reading,saving})}>맵 불러오기</button></div>
        <section className="map-selection-row" hidden={field}><label>건물 선택<select id="building"><option value="">건물 선택</option></select></label></section>
        <div className="ui-action-row"><button type="button" onClick={()=>focusMapSection(viewControlsRef)}>지도와 시점으로 이동</button><button onClick={exportImage}>전체 맵 PNG 내보내기</button><a id="map-export-download" hidden>PNG 다운로드</a>
          {field && <button type="button" onClick={()=>focusMapSection(cellPanelRef)}>셀 검수로 이동</button>}
          <button type="button" onClick={()=>focusMapSection(toolsRef)}>팔레트·원본 보기</button>
        </div>
      </div>
      {draft && <p id="map-change-reason">현재 지도 초안이 열려 있습니다. 지도를 바꾸려면 초안을 저장하거나 초안 보관 및 복원에서 원본으로 되돌리세요.</p>}
    </fieldset>
    <div className="map-load-summary"><p role="status" id="status">{loadError ? "지도 검수 화면을 불러오지 못했습니다." : "지도를 불러오는 중입니다."}</p></div>
    {feedback && <p ref={feedbackRef} className="map-review-feedback" role="status" tabIndex={-1}>{feedback}</p>}
    <MapBrushErrors errors={brushErrors} onDismiss={event=>{if(document.activeElement===event.currentTarget)document.getElementById("map-title")?.focus();setBrushErrors([]);}}/>
    {field && reading && <p id={saving ? "map-saving-status" : "map-reading-status"} role="status">{saving ? "지도 저장 결과를 확인하고 있습니다." : "지도 조회 또는 초안 처리를 진행하고 있습니다."}</p>}
    <div className="map-workspace">
      <div className="map-canvas-panel">
      <fieldset ref={viewControlsRef} tabIndex={-1} className="ui-control-panel" disabled={!ready} aria-describedby={!ready ? "status" : undefined}>
        <legend>시점과 표시</legend>
        <div className="ui-action-row" role="group" aria-label="지도 시점">
          {[["zoom-out","축소"],["zoom-in","확대"],["actual-size","사람 중심 · 100%"]].map(([id,label])=><button key={id} id={id}>{label}</button>)}
          <label>보기 방향 <select id="town-rotation" defaultValue="0">
            {[0,90,180,270].map((angle,turn)=><option key={angle} value={turn}>{angle}°</option>)}
          </select></label>
          <span className="action-value-pair"><button id="fit">전체 보기</button><output id="zoom-level" aria-label="현재 지도 배율" aria-live="polite"/></span>
          <button type="button" onClick={()=>focusMapSection(mapChooserRef)}>지도 선택으로 이동</button>
          <span id="zoom-minimum-help" className="generator-visually-hidden">최소 배율입니다.</span><span id="zoom-maximum-help" className="generator-visually-hidden">최대 배율입니다.</span>
        </div>
        <div className="ui-option-grid" role="group" aria-label="지도 표시 옵션">
        {[["show-character","가람",true],["show-safe-boundary","결계탑 · 결계 오러",true],["edges","메시 경계",false],["tile-edges","타일 경계",false],["blocked-areas","이동금지 영역",false]].map(([id,label,checked])=>
          <label key={id}><input type="checkbox" id={id} defaultChecked={checked} onChange={()=>window.mapReviewDisplayOptions(...["show-character","show-safe-boundary","edges"].map(key=>document.getElementById(key).checked),"contrast",document.getElementById("tile-edges").checked,document.getElementById("blocked-areas").checked)}/>{label}</label>)}
        </div>
      </fieldset>
      <div className="map-review-viewport">
        <canvas id="map" className="map-review-canvas" width="768" height="576" tabIndex="0" aria-label={title+" 지도"} aria-describedby="map-keyboard-help"/>
        {field && <canvas ref={overlay} className="map-selection-overlay" aria-hidden="true"/>}
      </div>
      </div>
      <div className="map-sidebar">
        {ready && componentView && <MapSelectionPanel
          view={componentView} entries={components} field={field} overlay={overlay}
          active={batch} onMode={setSelectionMode} busy={reading || saving} dirty={cellDirty}
          source={source} draft={draft} feedback={feedback} comparison={comparison}
          onCompare={compareWalls} onRestore={restoreWalls} onLoad={point=>inspectCell(point)}
          onApply={(next,event)=>applyDraft(next,draftAction.edit,null,event)}
          onLocate={locateComponent} onInspect={entry=>{setBatch(false);inspectCell(entry.position,entry);}}/>}
      </div>
    </div>
    {ready && componentView && <MapOcclusionReview key={title} currentMapDraft={draft} currentComponentView={componentView}/> }
    <details><summary>지도 키보드 조작법</summary>
      <p id="map-keyboard-help">지도에 초점을 둔 뒤 방향키로 화면 이동, Shift+방향키로 캐릭터 이동, +·−로 확대·축소, 0으로 전체 보기를 사용할 수 있습니다.{field && " 셀 검수에서 열·행 입력으로도 조회할 수 있습니다."}</p>
    </details>
    {field && <fieldset ref={cellPanelRef} tabIndex={-1} className="map-cell-panel" disabled={!ready || reading || !!comparison} aria-describedby={[!ready && "status",reading && (saving ? "map-saving-status" : "map-reading-status")].filter(Boolean).join(" ") || undefined}><legend>셀 검수</legend>
      {saveUncertain && <section aria-label="저장 결과 확인"><p>이전 저장 결과가 불확실합니다. 초안은 유지됩니다. 새로 검증하거나 원본 리비전을 조회해도 이전 저장의 완료 여부가 확인되는 것은 아닙니다.</p><button type="button" onClick={inspectSaveRevision}>현재 원본 리비전 확인</button></section>}
      <div className="ui-action-row map-cell-actions">
        <label><input type="checkbox" checked={editing} aria-describedby={cellDirty ? "map-cell-pending-reason" : undefined} onChange={event=>{if(cellDirty){setFeedback("변경한 셀 입력을 먼저 검증하거나 셀 입력 취소를 선택하세요.");return;}setBatch(false);window.mapReviewEditingEnabled=event.target.checked;setEditing(event.target.checked);setBrush(brushTool.pan);window.mapReviewSelectedCell=null;setCell(null);setCellOriginal(null);}}/>캐릭터 이동 대신 셀 선택</label>
        <button type="button" onClick={()=>focusMapSection(viewControlsRef)}>지도로 돌아가기</button>
      </div>
      <p id="map-cell-selection-help">지도를 눌러 셀을 선택한 뒤 조회하거나, 아래 열·행을 입력해 바로 조회할 수 있습니다.</p>
      <button aria-describedby={["map-cell-selection-help",cellDirty && "map-cell-pending-reason"].filter(Boolean).join(" ")} onClick={()=>inspectCell()}>선택 셀 속성 조회</button>
      <form className="map-cell-inspect-form" onSubmit={event=>{event.preventDefault();inspectCell({column:Number(cellColumn),row:Number(cellRow)});}}>
        <div className="generator-settings-grid">
        <MapCoordinateInput axis="열" max={maxColumn} descriptionId="map-cell-column-error" value={cellColumn} onChange={setCellColumn}/>
        <MapCoordinateInput axis="행" max={maxRow} descriptionId="map-cell-row-error" value={cellRow} onChange={setCellRow}/>
        </div>
        <button type="submit" disabled={coordinateErrors.length>0} aria-describedby={[...coordinateErrors,cellDirty && "map-cell-pending-reason"].filter(Boolean).join(" ") || undefined}>입력한 셀 속성 조회</button>
        {cellDirty && <p id="map-cell-pending-reason">다른 초안 조작을 하려면 셀 입력을 먼저 검증하거나 취소하세요.</p>}
      </form>
      {cell && <form ref={cellFormRef} className="map-cell-editor" tabIndex={-1} aria-label="선택 셀 편집" onSubmit={previewCell}><p>현재 지도 · 열 {cell.column} · 행 {cell.row} · {cellOriginal.tile} · 높이 {cellOriginal.height}{cellOriginal.height!==sourceHeight && ` (원본 ${sourceHeight})`} · {cellOriginal.blocked?"이동 금지":"이동 가능"} · 배치물 {placed.filter(atCell).map(item=>item.id).join(", ") || "없음"}</p>
        <div className="generator-settings-grid">
        <label>지형<select value={cell.tile} onChange={e=>editCell("tile",e.target.value)}>
          {Object.entries(source.codes).map(([code,name])=><option key={code} value={code}>{name} · {code}</option>)}</select></label>
        <div><label>높이<input type="number" required min="0" max="20" step="1" value={cell.height} aria-invalid={invalidMapCellHeight(cell.height) || undefined} aria-describedby={heightHelpId} onChange={e=>editCell("height",e.target.value)}/></label><small id={heightHelpId}>{invalidMapCellHeight(cell.height) ? "0~20의 정수를 입력하세요." : "높이 0~20 · 1단계씩 조정"}</small></div>
        </div>
        <label><input type="checkbox" checked={cell.blocked} onChange={e=>editCell("blocked",e.target.checked)}/>이동 금지</label>
        {cellDirty && <p role="status">이 셀 입력은 검증 전이라 초안 자동 보관과 JSON 다운로드에 포함되지 않습니다.</p>}
        <div className="ui-action-row"><ActionButton variant="primary" type="submit" reasons={[invalidMapCellHeight(cell.height) && "높이를 0~20의 정수로 수정하세요."]}>초안 검증 및 미리보기</ActionButton>{cellDirty && <button type="button" onClick={event=>{if(document.activeElement===event.currentTarget)cellFormRef.current?.focus({preventScroll:true});setCell(cellOriginal);setFeedback("셀 입력을 이전 값으로 되돌렸습니다.");}}>셀 입력 취소</button>}</div></form>}
      {recovery && <section aria-label="임시본 복구"><p>복원하지 못한 임시본을 파일로 보관하거나 삭제할 수 있습니다.</p>
        <div className="ui-action-row"><button onClick={()=>downloadDraft(recovery.map,recovery.raw)}>임시본 JSON 다운로드</button>
        <button onClick={()=>{if(window.confirm("이 탭에 보관한 "+recovery.map+" 임시본을 삭제할까요?"))discardRecovery();}}>임시본 삭제</button></div>
      </section>}
      {draft && <details><summary>초안 보관 및 복원{importError && " · 파일 오류"}</summary>
        <button onClick={()=>downloadDraft(draft.map,JSON.stringify(draft,null,2))}>초안 JSON 다운로드</button>
        <MapDraftFileInput inputRef={importInputRef} cellDirty={cellDirty} error={importError} onFile={importDraft}/>
        <button onClick={discardDraft}>초안 버리고 원본 다시 읽기</button>
      </details>}
      {storageNotice && <p role="status">{storageNotice}</p>}
      {unsafeAutosave && <p id="map-storage-failure">이동 전 초안을 저장하거나 JSON으로 내려받으세요.</p>}
      {draft && <label>지도 드래그 도구<select value={brush} disabled={!editing || cellDirty} aria-describedby={cellDirty ? "map-cell-pending-reason" : !editing ? "map-brush-reason" : undefined} onChange={e=>{setBatch(false);setBrush(e.target.value);}}>
        <option value={brushTool.pan}>이동·셀 선택</option><option value={brushTool.floor} disabled={!source?.blocked_tile_codes}>바닥 칠하기</option><option value={brushTool.wall} disabled={!source?.wall_tiles?.length}>벽면 칠하기</option><option value={brushTool.raise}>높이 올리기</option><option value={brushTool.lower}>높이 내리기</option><option value={brushTool.place}>빌보드 배치</option><option value={brushTool.delete}>빌보드 삭제</option>
      </select></label>}
      {draft && !editing && <p id="map-brush-reason">드래그 도구를 사용하려면 셀 선택을 켜세요.</p>}
      {draft && brush===brushTool.wall && <label>브러시 벽면 타일<select value={wall} onChange={e=>setWall(e.target.value)}>
        <option value="">타일 선택</option>{source.wall_tiles.map(key=><option key={key}>{key}</option>)}
      </select></label>}
      {draft && brush===brushTool.floor && <label>브러시 바닥 타일<select value={floor} onChange={e=>setFloor(e.target.value)}>
        <option value="">타일 선택</option>{Object.entries(source.codes).map(([code,name])=><option key={code} value={code}>{name} · {code}</option>)}
      </select></label>}
      {draft && <fieldset><legend>빌보드 배치</legend>
        <label>추가할 에셋<select value={texture} onChange={e=>setTexture(e.target.value)}>
          <option value="">에셋 선택</option>{(source.textures || []).map(key=><option key={key}>{key}</option>)}</select></label>
        <ActionButton reasons={[cellDirty && "셀 입력을 먼저 검증하거나 취소하세요.",!cell && "지도에서 셀을 선택하고 속성을 조회하세요.",!source.textures?.includes(texture) && "추가할 에셋을 선택하세요."]} onClick={addObject}>선택 셀에 추가</ActionButton>
        <label>배치 ID<select value={selectedObject?.id || ""} onChange={e=>setObjectId(e.target.value)}>
          <option value="">배치 선택</option>{placed.map(item=><option key={item.id}>{item.id}</option>)}</select></label>
        <ActionButton reasons={[cellDirty && "셀 입력을 먼저 검증하거나 취소하세요.",!selectedObject && "이동할 배치를 선택하세요.",!cell && "이동할 셀을 선택하고 속성을 조회하세요.",selectedObject && cell && atCell(selectedObject) && "이미 선택한 셀에 있습니다."]} onClick={moveObject}>선택 셀로 이동</ActionButton>
        <ActionButton reasons={[cellDirty && "셀 입력을 먼저 검증하거나 취소하세요.",!selectedObject && "삭제할 배치를 선택하세요."]} onClick={event=>applyDraft({...draft,objects:placed.filter(item=>item.id!==objectId)},draftAction.edit,null,event)}>선택 배치 삭제</ActionButton>
        <ActionButton reasons={[cellDirty && "셀 입력을 먼저 검증하거나 취소하세요.",!cell ? "셀을 선택하고 속성을 조회하세요." : !placed.some(atCell) && "선택한 셀에 빌보드가 없습니다."]} onClick={event=>applyDraft({...draft,objects:placed.filter(item=>!atCell(item))},draftAction.edit,null,event)}>선택 셀의 빌보드 모두 삭제</ActionButton>
      </fieldset>}
      {draft && <div>
        <ActionButton reasons={[cellDirty && "셀 입력을 먼저 검증하거나 취소하세요.",!past.length && "되돌릴 편집이 없습니다."]} onClick={event=>{restorePreviewFocus.current=document.activeElement===event.currentTarget;applyDraft(past[past.length-1],draftAction.undo);}}>한 단계 되돌리기</ActionButton>
        <ActionButton reasons={[cellDirty && "셀 입력을 먼저 검증하거나 취소하세요.",!future.length && "다시 실행할 편집이 없습니다."]} onClick={event=>{restorePreviewFocus.current=document.activeElement===event.currentTarget;applyDraft(future[future.length-1],draftAction.redo);}}>한 단계 다시 실행</ActionButton>
        <span>편집 이력 {past.length} / {past.length+future.length}단계</span>
      </div>}
      {preview && <MapDraftWarning key={preview.token} originalMapRender={source.render} draftMapRender={preview.render} applyMapPreview={applyMapPreview} currentComponentView={componentView} saveBlockReason={mapDraftSaveReason(preview)} saveReviewedDraft={save}/>}
    </fieldset>}
    <div className="map-tools-heading" ref={toolsRef} tabIndex={-1}>
      <h2>팔레트와 원본</h2>
      <button type="button" onClick={()=>focusMapSection(viewControlsRef)}>지도로 돌아가기</button>
    </div>
    <MapPaletteEditor disabled={Boolean(draft||saving||cellDirty||comparison)}/>
    <details><summary>임시 빌보드 외형 검수</summary><fieldset disabled={!ready}><legend>임시 이미지 배치</legend>
      <p>이미지는 현재 화면에서만 표시되며 맵·에셋 등록과 통행 판정에는 반영되지 않습니다.</p>
      <label>투명 PNG 이미지<input type="file" accept="image/png" onChange={event=>setBillboardFile(event.target.files?.[0]||null)}/></label>
      <MapCoordinateInput label="열" max={maxColumn} value={billboardColumn} onChange={setBillboardColumn} descriptionId="temporary-billboard-column-error"/>
      <MapCoordinateInput label="행" max={maxRow} value={billboardRow} onChange={setBillboardRow} descriptionId="temporary-billboard-row-error"/>
      <div><label>표시 높이<input type="number" required min="1" max="1000" step="1" aria-invalid={invalidBillboardHeight || undefined} aria-describedby={invalidBillboardHeight ? "temporary-billboard-height-error" : undefined} value={billboardHeight} onChange={event=>setBillboardHeight(event.target.value)}/></label>{invalidBillboardHeight && <small id="temporary-billboard-height-error">1~1000의 정수를 입력하세요.</small>}</div>
      <label>공용 빌보드 속성 JSON (선택)<textarea value={billboardProperties} onChange={event=>setBillboardProperties(event.target.value)}/></label><p>앵커·점유·그림자 속성을 입력하면 임시 미리보기에만 반영합니다.</p>
      {!billboardFile && <p id="temporary-billboard-file-help">임시 배치를 보려면 PNG 이미지를 선택하세요.</p>}
      <button type="button" disabled={billboardReasons.length>0} aria-describedby={billboardReasons.join(" ") || undefined} onClick={()=>{if(!billboardColumn.trim()||!billboardRow.trim()||!billboardHeight.trim()){setFeedback('열·행·표시 높이를 입력하세요.');return;}const url=URL.createObjectURL(billboardFile),image=new Image();image.onload=()=>{URL.revokeObjectURL(url);try{window.mapReviewPreviewBillboard(image,Number(billboardColumn),Number(billboardRow),Number(billboardHeight),billboardProperties.trim()?JSON.parse(billboardProperties):null);setBillboardPreview(true);}catch(error){setFeedback(requestErrorMessage(error));}};image.onerror=()=>{URL.revokeObjectURL(url);setFeedback('이미지를 불러오지 못했습니다.');};image.src=url;}}>임시 배치 보기</button>
      {billboardPreview && <button type="button" onClick={()=>{window.mapReviewPreviewBillboard(null);setBillboardPreview(false);}}>임시 배치 지우기</button>}
    </fieldset></details>
    {[["tile","지형 타일"],["building","건물 스프라이트"],["billboard","빌보드"],["structure","결계·경비 구조물"]].map(([id,label])=>
      <details key={id}><summary>{label} 원본</summary><div id={"applied-"+id+"-list"}/></details>)}
  </article>;
}

// 키보드 이용자도 같은 위치에서 다음 조작을 이어가도록 초점과 화면을 함께 옮긴다.
function focusMapSection(sectionRef){
  const section=sectionRef.current;
  if(!section)return;
  section.focus({preventScroll:true});
  section.scrollIntoView({block:"start"});
}
