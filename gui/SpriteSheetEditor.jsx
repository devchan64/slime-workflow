import {canvasOperation, frameTarget, canvasMode} from './spriteCanvasIds.mjs';
import { anchorField, gifEdge, markerType, registrationKind, shadowKind, sheetCategoryId, sheetChange, sheetOperation, sheetSourceId, sheetVersion, spriteAction, spriteDirection } from './spriteSheetIds.mjs';
import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import SpriteMotionFit from "./SpriteMotionFit.jsx";
import {saveSheet} from "./sheetUpdate.js";
import {readBattleSpriteGeometry,calculateBattleActorBounds} from './ui/battle/vendor/battle-renderer/battle-renderer.mjs';
import SegmentedControl from "./SegmentedControl.jsx";
import {toggleMarker,sameMarkers,readSavedSheet,sheetThumbnailUrl,refreshSheetHash,frameSizeLabel} from "./spriteSave.mjs";
import {measureGrid} from './spriteSilhouette.mjs';
import GeneratorChangelog from "./GeneratorChangelog.jsx";
import GeneratorUsage from "./GeneratorUsage.jsx";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import MonsterBattlePlayer from "./MonsterBattlePlayer.jsx";
import MotionLab from "./MotionLab.jsx";
import {canReuseBaselineImage,markedGifRange,invalidSpriteGridCount,invalidSpriteGrid,invalidSpriteFrameRange,spriteFrameRangeIssues,spriteFrameIssue,spriteFrameInputs,spriteFrameFieldIssues,spriteOutputSizeIssues,alignedSpriteSizeExceeded,packedSpriteColumnCount} from "./spriteGridValidation.mjs";
import SpriteAnchorRestore from "./SpriteAnchorRestore.jsx";
import React,{useEffect,useId,useMemo,useRef,useState} from "react";
import usePageTitle from "./usePageTitle.js";
import ConversationLink from "./ConversationLink.jsx";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";
import {candidateVersionPattern,registrationIssues,isRegistrationCurrent} from "./spriteRegistration.mjs";
import JobIdentifier from "./JobIdentifier.jsx";
import EditableLabel from "./EditableLabel.jsx";
import CardGallery from "./CardGallery.jsx";
import GalleryPagination from "./GalleryPagination.jsx";
import GalleryToolbar from "./GalleryToolbar.jsx";
import GalleryIconButton from "./GalleryIconButton.jsx";
import {DecimalStepField} from "./RatioField.jsx";
import ResultTable from "./ResultTable.jsx";
import ActionButton from "./ActionButton.jsx";
import {restoreLostFocus,visibleFocusTarget} from "./restoreLostFocus.mjs";

import applySpriteCanvas from "./applySpriteCanvas.mjs";
import renderSpritePreview,{referenceHeightError,gameHeightError,maximumSpriteHeadY,commitSpriteHeadReference} from "./renderSpritePreview.mjs";
import {cropCandidate,confirmCropCandidate} from "./spriteCropCandidate.mjs";
import {linkedSpriteSheet,findLinkedSprite,preferRegisteredMonsterIdle,sheetCategoryNames,sheetSource,sheetCategory,sheetTitle} from "./spriteSourceLink.mjs";

const SEARCH_ICON = 'search';
const markerActions = [
  spriteAction.attack, spriteAction.slash, spriteAction.pushKick, spriteAction.heavySlash,
  spriteAction.risingSlash, spriteAction.thrust, spriteAction.strongStrike, spriteAction.hurt,
];

const fields=["x","y","width","height",anchorField.anchorX,anchorField.anchorY];
const labels=["X","Y","너비","높이","앵커 X","앵커 Y"];

const rendererModule="/management/assistant/field-renderer.mjs";
function normalizedShadow(draft){
  if(!draft)return null;
  const width=Number(draft.width);
  if(!Number.isFinite(width) || width<0.05 || width>3)return null;
  return {kind:draft.kind,width,height:width/2};
}
function normalizedBattleSpriteShadow(draft){
  if(!draft || Object.values(draft).some(value=>value===''))return null;
  const {width,height,opacity}=Object.fromEntries(Object.entries(draft).map(([key,value])=>[key,Number(value)]));
  if(!Number.isFinite(width)||width<0.05||width>3||!Number.isFinite(height)||height<0.01||height>1.5||!Number.isFinite(opacity)||opacity<0||opacity>1)return null;
  return {width,height,opacity};
}

export function FrameTargets({count,selection,onChange,helpId}){
  const [page,setPage]=useState(0);
  const group=useRef(null),hintId=useId();
  const size=16,pages=Math.ceil(count/size),start=page*size;
  const summary=selection.length+" / "+count+"개 선택";
  function focusFirst(){
    group.current?.querySelector("input")?.focus();
  }
  function move(next){
    setPage(next);
    requestAnimationFrame(focusFirst);
  }
  return <div className="ui-control-panel">
    {pages>1 ? <GalleryPagination label="반영 대상 페이지 이동" className="building-guides-pages" hintId={hintId}
      count={summary} range={`${page+1} / ${pages} 페이지`}
      hint={page===0?"첫 페이지입니다.":page===pages-1?"마지막 페이지입니다.":""}
      previous={{label:"이전 대상 페이지",disabled:page===0,onClick:()=>move(page-1)}}
      next={{label:"다음 대상 페이지",disabled:page===pages-1,onClick:()=>move(page+1)}}/>
      : <span role="status">{summary}</span>}
    <div ref={group} className="ui-option-grid" role="group" aria-label="대상 프레임" aria-describedby={helpId}>
      {Array.from({length:Math.min(size,count-start)},(_,i)=>{
        const number=start+i+1;
        return <label key={number}><input type="checkbox" checked={selection.includes(number)}
          onChange={e=>onChange(e.target.checked ? [...selection,number] : selection.filter(n=>n!==number))}/>{number}번</label>;
      })}
    </div>
    <div className="ui-action-row">
      <button type="button" disabled={!selection.length} onClick={()=>{focusFirst();onChange([]);}}>모든 선택 해제</button>
      <small id={helpId}>{selection.length ? "체크한 프레임에만 반영합니다." : "반영할 프레임을 하나 이상 선택하세요."}</small>
    </div>
  </div>;
}

function SpritePreview({front,saveButton,headCoordinateDraft,setHeadCoordinateDraft,onMeasured,fieldShadow,onShadowChange,gifRange,onGifRange,gameHeight,setGameHeight,rows,image,bounds,fps,original,onEdit,canvas,onReferenceEdit,canvasIssue,setCanvasIssue,restoredFeet}){
  const playbackHelpId=useId(),previewStatusId=useId(),targetHelpId=useId();
  const [gameSize,setGameSize]=useState(false),[guide,setGuide]=useState(true),[feet,setFeet]=useState(false);
  const [referenceHeight,setReferenceHeight]=useState(original?.runtimeDimensions?.referenceBodyHeight ?? original?.animation?.referenceBodyHeight ?? "");
  const [reference,setReference]=useState(null);
  const savedReference=original?.runtimeDimensions?.bodyReference;
  const isSaved=reference && savedReference && savedReference.frameId===original.animation?.frames?.[reference.frame-1]?.frameId && savedReference.headY===reference.headY;
  const [previewStatus,setPreviewStatus]=useState("");
  const [mode,setMode]=useState(canvasMode.crop),[target,setTarget]=useState(frameTarget.all),[selection,setSelection]=useState([]);
  const [notice,setNotice]=useState(null),[revision,refresh]=useState(0);
  function togglePlayback(){
    if(playing)setFrame((canvas.current?.spriteEditorState?.displayedIndex ?? frame-1)+1);
    setPlaying(!playing);
  }
  function selectClip(id){
    const animation=original.animation;
    const selected=animation.clips.find(item=>item.clipId===id);
    const first=animation.frames.findIndex(item=>item.frameId===selected?.frames?.[0]?.frameId);
    setClip(id);setPlaying(false);
    if(!id)setFrame(1);
    else if(first>=0)setFrame(first+1);
  }
  const [draftSummary,setDraftSummary]=useState("");
  const [hasDraft,setHasDraft]=useState(false),[canUndo,setCanUndo]=useState(false);
  const editingFront=mode===canvasMode.front;
  const frontCache=useRef(null);
  const [autoFront,setAutoFront]=useState(null);
  const showTargets=!editingFront && target===frameTarget.selected && (mode!==canvasMode.head || hasDraft);
  const missingTargets=showTargets && !selection.length;
  function syncCanvas(){
    const state=canvas.current?.spriteEditorState;
    if(!state)return;
    const pending=Object.entries(state.drafts).filter(([i,row])=>row.some((v,j)=>v!==state.rows?.[i]?.[j]));
    setHasDraft(pending.length>0);
    const draft=state.drafts[frame-1],previous=state.rows?.[frame-1];
    setDraftSummary(draft && previous ? draft.flatMap((value,index)=>{
      const delta=value-previous[index];
      const label=["크롭 X","크롭 Y","너비","높이","앵커 X","앵커 Y"][index];
      return delta ? [label+" "+(delta>0?"+":"")+Number(delta.toFixed(3))+"px"] : [];
    }).join(" · ") : "");
    setCanUndo(state.undo.length>0);
    setReference(state.bodyReference ?? null);
    onMeasured(state.bodyReference?.height??"");
    setHeadCoordinateMax(rows.some(spriteFrameIssue) ? -1 : maximumSpriteHeadY(state.drafts[frame-1] ?? state.rows?.[frame-1]));
    setCanvasIssue(state.referenceError || (pending.length
      ? pending.map(([i])=>Number(i)+1).join(", ")+"번 프레임에 미반영 좌표가 있습니다. 반영 대상을 확인하고 좌표를 반영하거나 ‘미반영 변경 취소’를 누르세요."
      : ""));
  }
  function apply(operation){
    const data=rows.map(row=>fields.map(field=>row[field]));
    const [updated,message]=applySpriteCanvas(data,target,selection,operation,canvas.current);
    const nextRows=updated.data ? updated.data.map(row=>Object.fromEntries(fields.map((field,i)=>[field,row[i]]))) : rows;
    if(updated.data)onEdit(nextRows);
    if(operation===canvasOperation.discard)refresh(n=>n+1);
    setNotice({message,rows:nextRows});
  }
  const [frame,setFrame]=useState(1),[playing,setPlaying]=useState(false),[clip,setClip]=useState("");
  useEffect(()=>{setHeadCoordinateDraft(null);},[mode,frame,setHeadCoordinateDraft]);
  const [headCoordinateMax,setHeadCoordinateMax]=useState(-1);
  const headCoordinateHelpId=useId();
  const headCoordinateValue=headCoordinateDraft?.frame===frame ? headCoordinateDraft.value : reference?.frame===frame ? reference.headY : "";
  const headCoordinateNumber=Number(headCoordinateValue);
  const hasCalculatedHeadCoordinate=!headCoordinateDraft && reference?.frame===frame && !Number.isInteger(reference.headY);
  const headCoordinateIssue=hasCalculatedHeadCoordinate ? "" : headCoordinateMax<0 ? "현재 크롭과 배치 앵커를 확인하세요. 크롭 안에서 앵커보다 위에 있는 픽셀이 필요합니다."
    : String(headCoordinateValue).trim()==="" ? "크롭 위쪽을 0으로 하여 머리끝 Y를 입력하세요."
    : !Number.isInteger(headCoordinateNumber) || headCoordinateNumber<0 || headCoordinateNumber>headCoordinateMax ? `크롭 안에서 배치 앵커보다 위인 0~${headCoordinateMax}px의 정수를 입력하세요.` : "";
  function applyHeadCoordinate(){
    const currentEditorState=canvas.current?.spriteEditorState;
    if(playing || headCoordinateIssue || !currentEditorState || !commitSpriteHeadReference(currentEditorState,frame-1,headCoordinateNumber))return;
    syncCanvas();setHeadCoordinateDraft(null);setNotice(null);onReferenceEdit();refresh(previousRevision=>previousRevision+1);
  }
  const [repeat,setRepeat]=useState(true);
  const clips=original?.animation?.clips;
  const singleClip=clips?.length===1 ? clips[0] : null;
  const [shadow,setShadow]=useState(true),[baseline,setBaseline]=useState(true),[onion,setOnion]=useState(false);
  const [tileGuide,setTileGuide]=useState(true);
  const [previewBackground,setPreviewBackground]=useState("#888");
  const [renderer,setRenderer]=useState(null);
  useEffect(()=>{
    import(rendererModule).then(setRenderer).catch(()=>setRenderer(false));
  },[]);
  useEffect(()=>{
    const el=canvas.current;
    const source={...original,tileMetrics:tileGuide && renderer?.FIELD_RENDER_METRICS};
    if(editingFront && front){
      const direction=(clips?.find(item=>item.clipId===clip)??clips?.[0])?.direction;
      source.frontGuide={
        facing:direction?.endsWith("left")?-1:1,
        distance:front.value,
        onChange:front.change,
        measure:(image,rows)=>{
          const signature=JSON.stringify(rows);
          if(frontCache.current?.src!==image.src || frontCache.current.signature!==signature){
            const frames=rows.map(([x,y,width,height,anchorX,anchorY],index)=>({
              frameId:String(index),rect:{x,y,width,height},anchor:{x:anchorX,y:anchorY}
            }));
            try{
              const geometry=readBattleSpriteGeometry(image,{data:{frames}});
              frontCache.current={src:image.src,signature,bounds:calculateBattleActorBounds(geometry.values(),false,1,"ally")};
            }catch{
              setAutoFront(null);
              return null;
            }
          }
          const {bounds}=frontCache.current;
          const distance=source.frontGuide.facing===1?bounds.maximumOffsetX:-bounds.minimumOffsetX;
          setAutoFront(distance);
          return distance;
        }
      };
    }
    if(singleClip){
      source.previewLoop=repeat;
      source.onPlaybackEnd=index=>{
        setFrame(index+1);
        setPlaying(false);
      };
    }
    if(fieldShadow){
      source.fieldShadow=normalizedShadow(fieldShadow) || original.runtimeDimensions.fieldShadow;
      source.drawMonsterFieldShadow=renderer?.drawMonsterFieldShadow;
    }
    const message=renderSpritePreview("data:image/png;base64,"+image,rows.map(row=>fields.map(field=>row[field])),frame,
      playing,shadow,mode,bounds,fps,baseline,onion,singleClip?.clipId ?? clip,source,gameSize,referenceHeight,gameHeight,feet,restoredFeet,guide,el);
    syncCanvas();
    setPreviewStatus(message);
    return ()=>{el.spritePreviewRevision++;};
  },[image,rows,frame,playing,shadow,bounds,fps,baseline,onion,clip,singleClip,repeat,original,mode,revision,gameSize,referenceHeight,gameHeight,feet,restoredFeet,guide,fieldShadow,renderer,tileGuide,front?.value]);
  const invalidReferenceHeight=previewStatus.includes(referenceHeightError);
  const invalidGameHeight=previewStatus.includes(gameHeightError);
  const pendingFrameEdit=hasDraft || Boolean(headCoordinateDraft);
  const pendingEditHintId=useId();
  return <>
    {original?.runtimeDimensions?.profileHeightPercent && original.path?.includes("/animations/walk/") &&
      <SpriteMotionFit original={original} rows={rows} referenceHeight={reference?.height ?? Number(referenceHeight)}
        blockedReason={playing ? "재생을 정지한 뒤 비교하세요." : canvasIssue ||
          (pendingFrameEdit ? "미반영 입력을 적용하거나 취소하세요." : rows.some(spriteFrameIssue) ? "등록 프레임 좌표의 오류를 수정하세요." : "")}
        onApply={currentFitPlan=>{
          const currentCanvasState=canvas.current.spriteEditorState;
          const currentFrameRow=currentFitPlan.rows[currentFitPlan.frame-1];
          currentCanvasState.bodyReference={frame:currentFitPlan.frame,headY:currentFitPlan.headY,height:currentFitPlan.height,
            floorY:currentFrameRow.anchorY,row:fields.map(currentFieldName=>Number(currentFrameRow[currentFieldName]))};
          currentCanvasState.headValues={[currentFitPlan.frame-1]:currentFitPlan.headY};
          currentCanvasState.referenceError="";
          setFrame(currentFitPlan.frame);setGameSize(true);setNotice({rows:currentFitPlan.rows,message:"보정 반영됨 · 미리보기 확인 후 저장하세요."});onEdit(currentFitPlan.rows);
        }}/>}
    <SegmentedControl label="투명 배경 검수" value={previewBackground} onChange={setPreviewBackground}
      options={[["#888","회색"],["#fff","흰색"],["#000","검정"],["#00ff80","민트"]].map(([value,name])=>({
        value,label:<span style={{display:"inline-flex",alignItems:"center",gap:6}}>
          <span aria-hidden="true" style={{width:14,height:14,borderRadius:"50%",border:"1px solid currentColor",backgroundColor:value}}/>{name}
        </span>
      }))}/>
    <canvas ref={canvas} onPointerUp={()=>{if(!playing){syncCanvas();setHeadCoordinateDraft(null);setNotice(null);onReferenceEdit();}}} width="640" height="640" aria-label="크롭과 앵커 미리보기" style={{backgroundColor:previewBackground,width:"100%",maxWidth:640,touchAction:"none"}}/>
    <div className="ui-action-row" role="group" aria-label="프레임 재생" aria-describedby={pendingFrameEdit ? pendingEditHintId : undefined}>
    <button type="button" disabled={pendingFrameEdit} onClick={togglePlayback}>{playing?"정지":"재생"}</button>
    <button type="button" disabled={playing || pendingFrameEdit || frame===1} onClick={()=>setFrame(1)}>첫 프레임</button>
    <div className="ui-action-row sprite-frame-slider" role="group" aria-label="정지 프레임">
      <GalleryIconButton icon="previous" label="이전 프레임" disabled={playing || pendingFrameEdit || frame<=1} onClick={()=>setFrame(frame-1)}/>
      <input type="range" aria-label="정지 프레임" min="1" max={rows.length} aria-valuetext={`${frame} / ${rows.length} 프레임`} disabled={playing || pendingFrameEdit} aria-describedby={playing ? playbackHelpId : undefined} value={frame}
      onChange={e=>setFrame(Number(e.target.value))}/>
      <GalleryIconButton icon="next" label="다음 프레임" disabled={playing || pendingFrameEdit || frame>=rows.length} onClick={()=>setFrame(frame+1)}/>
      <span aria-hidden="true">{playing ? "재생 중" : frame+" / "+rows.length}</span>
    </div>
    <button type="button" disabled={playing || pendingFrameEdit || frame===rows.length} onClick={()=>setFrame(rows.length)}>마지막 프레임</button>
    {singleClip && <label><input type="checkbox" checked={repeat} disabled={pendingFrameEdit}
      onChange={e=>setRepeat(e.target.checked)}/>반복 재생</label>}
    {clips?.length>1 && <label>검수 동작<select disabled={pendingFrameEdit} value={clip} onChange={e=>selectClip(e.target.value)}>
      <option value="">전체 시트</option>{original.animation.clips.map(item=><option key={item.clipId} value={item.clipId}>{item.action} · {item.direction}</option>)}</select></label>}
    </div>
    {!playing && !pendingFrameEdit && <small>슬라이더에 초점을 두고 방향키로 한 장씩, Home과 End로 처음과 끝을 확인하세요.</small>}
    {pendingFrameEdit && <p id={pendingEditHintId} role="status">{headCoordinateDraft ?
      "머리끝 Y를 적용하거나 입력을 취소하면 프레임을 이동할 수 있습니다." :
      "좌표를 반영하거나 미반영 변경을 취소하면 재생과 프레임 이동을 사용할 수 있습니다."}</p>}
    {previewStatus && <p id={previewStatusId} role="status">{previewStatus}</p>}
    {!playing && reference && mode!==canvasMode.head && <small>머리 기준 · {reference.frame}번 프레임 · Y {reference.headY}px · {isSaved ? "저장됨" : "원본 반영 전"}</small>}
    {playing && <p id={playbackHelpId} role="status">재생을 정지하면 캔버스 편집과 프레임 선택을 사용할 수 있습니다.</p>}
    <fieldset className="ui-control-panel sprite-canvas-controls" disabled={playing} aria-describedby={playing ? playbackHelpId : undefined}><legend>캔버스 편집</legend>
      <div className="sprite-canvas-choices">
        <SegmentedControl label="편집 도구" value={mode}
          options={[canvasMode.crop,canvasMode.anchor,canvasMode.head,...(front?[canvasMode.front]:[])].map(tool=>({value:tool,label:tool,disabled:pendingFrameEdit && tool!==mode}))}
          onChange={tool=>{setMode(tool);setNotice(null);}}/>
        {!editingFront && mode!==canvasMode.head && <SegmentedControl label="반영 대상" value={target}
          options={[
            {value:frameTarget.all,label:`전체 (${rows.length}개)`},
            {value:frameTarget.current,label:`현재 (${frame}번)`},
            {value:frameTarget.selected,label:`선택 (${selection.length}개)`}
          ]} onChange={scope=>{setTarget(scope);setNotice(null);}}/>}
      </div>
      {!editingFront && mode!==canvasMode.head && !playing && <div className="sprite-canvas-help" role="status">
        <span>{hasDraft ? frame+"번 변경량 · "+draftSummary
          : mode===canvasMode.crop?"캔버스에서 남길 영역을 드래그하세요.":"캔버스를 클릭하거나 드래그해 앵커를 옮기세요. 크롭 밖에도 지정할 수 있습니다."}</span>
        <small>{target===frameTarget.all ? rows.length+"개 프레임에 같은 변경량을 더합니다." : target===frameTarget.selected ? "선택한 프레임에 같은 변경량을 더합니다." : frame+"번 프레임만 변경합니다."}</small>
      </div>}
      {!playing && !editingFront && mode!==canvasMode.crop && rows[frame-1] && <div className="sprite-reference-summary" role="status">
        <div><small>{frame}번 배치 앵커{hasDraft?" · 반영 전":""}</small><strong>X {rows[frame-1].anchorX} · Y {rows[frame-1].anchorY}</strong></div>
        <div><small>머리 기준{reference?" · "+reference.frame+"번":""}</small><strong>{reference?"Y "+reference.headY+" px":"미지정"}</strong></div>
        <div><small>머리부터 앵커까지</small><strong>{reference?Number(reference.height.toFixed(2))+" px":"—"}</strong></div>
      </div>}
      {editingFront && front && <>
        <div className="sprite-front-fields">
          <DecimalStepField label="앵커에서 전면까지" unit="px" min={0} max={3840} increment={1}
            value={front.value??autoFront??""} required={false} invalid={front.invalid} onChange={front.change}/>
          <div className="sprite-canvas-help">
            <strong role="status" data-dirty={front.dirty}>
              {front.value==null?"자동 계산":"직접 지정"} · {front.dirty?"미저장":"저장됨"}
            </strong>
            <span>노란 선을 드래그하거나 거리를 입력하세요.</span>
            <small>시트 전체에 적용되며 전투 시작 시 준비 자세의 위치를 정합니다.</small>
          </div>
        </div>
        {front.value==null && autoFront==null && <small>불투명 영역을 확인할 수 없으면 직접 지정하세요.</small>}
        {front.invalid && <p role="alert">전면 거리를 0~3840px로 입력하세요.</p>}
      </>}
      {mode===canvasMode.head && reference && <small>{isSaved?"머리 기준 저장됨":original?.metadataSha256?"머리 기준 미저장 · 변경사항을 저장하세요.":reference.frame===1 && original?.estimatedHeadY===reference.headY?"실루엣에서 추정한 머리 기준입니다. 등록 전에 확인하세요.":"신규 등록 시 신체 기준 높이에 반영됩니다."}</small>}
      {showTargets && <FrameTargets count={rows.length} selection={selection} helpId={targetHelpId}
        onChange={next=>{setSelection(next);setNotice(null);}}/>}
      {mode===canvasMode.head && <>
        <p>{fieldShadow ? "머리 윗선을 클릭하거나 Y를 입력하세요. 귀·날개는 제외합니다." : "머리끝을 클릭하거나 Y를 입력하세요."}</p>
        <div className="ui-action-row ui-field-row" onKeyDown={event=>{
          if(event.key==="Enter" && event.target.tagName==="INPUT"){event.preventDefault();applyHeadCoordinate();}
        }}>
          <DecimalStepField label={`${frame}번 프레임 머리끝 Y`} min={0} max={Math.max(0,headCoordinateMax)} unit="px"
            increment={1} inputStep={hasCalculatedHeadCoordinate?"any":1} required={false} readOnly={headCoordinateMax<0} value={headCoordinateValue}
            invalid={headCoordinateMax>=0 && headCoordinateValue!=="" && Boolean(headCoordinateIssue)} description={headCoordinateHelpId}
            onChange={nextValue=>setHeadCoordinateDraft({frame,value:nextValue})}/>
          <div className="ui-action-row sprite-head-actions"><button type="button" disabled={hasCalculatedHeadCoordinate || !!headCoordinateIssue} aria-describedby={headCoordinateHelpId} onClick={applyHeadCoordinate}>머리 기준 적용</button>
          {headCoordinateDraft?.frame===frame && <button type="button" onClick={()=>setHeadCoordinateDraft(null)}>입력 취소</button>}</div>
        </div>
        <small id={headCoordinateHelpId}>{headCoordinateIssue || (fieldShadow ? "적용 후 변경사항을 저장하세요. 몬스터의 게임 배율은 유지됩니다." : original?.metadataSha256 ? "적용 후 게임 크기를 확인하고 변경사항을 저장하세요." : "적용하면 동료 신규 등록의 신체 기준 높이도 바뀝니다.")}</small>
      </>}
      {canvasIssue && (!hasDraft || !canvasIssue.includes("미반영 좌표")) && <p role="alert">{canvasIssue}</p>}
      {hasDraft && <div className="ui-action-row sprite-canvas-actions">
        <button type="button" data-variant="primary" disabled={missingTargets} aria-describedby={missingTargets ? targetHelpId : undefined} onClick={()=>apply(canvasOperation.apply)}>
          {target===frameTarget.all?"전체 "+rows.length+"개":showTargets?"선택 "+selection.length+"개":frame+"번 프레임"}에 반영</button>
        <button type="button" onClick={()=>apply(canvasOperation.discard)}>미반영 변경 취소</button>
      </div>}
      {(saveButton || (!hasDraft && canUndo)) && <div className="ui-action-row sprite-canvas-actions">
        {saveButton}
        {editingFront && front?.value!=null && <button type="button" onClick={()=>front.change(null)}>자동 계산으로 복원</button>}
        {!editingFront && !hasDraft && !headCoordinateDraft && canUndo && <button type="button" onClick={()=>apply(canvasOperation.undo)}>직전 좌표 반영 되돌리기</button>}
      </div>}
      {notice?.rows===rows && <p role="status">{notice.message}</p>}
    </fieldset>
    <GeneratorSectionCard title="GIF 범위 지정" summary={gifRange}>
    <div className="ui-action-row" role="group" aria-label="미리보기에서 GIF 범위 지정">
      <button type="button" disabled={playing || pendingFrameEdit} onClick={()=>onGifRange(gifEdge.first,frame)}>GIF 시작 지정</button>
      <button type="button" disabled={playing || pendingFrameEdit} onClick={()=>onGifRange(gifEdge.last,frame)}>GIF 끝 지정</button>
      <button type="button" onClick={()=>onGifRange(gifEdge.all)}>GIF 전체 범위</button>
    </div>
    </GeneratorSectionCard>
      <div className="ui-option-grid" role="group" aria-label="프레임 표시 옵션">
        <label><input type="checkbox" checked={guide} onChange={e=>setGuide(e.target.checked)}/>높이 기준선</label>
        <label><input type="checkbox" checked={tileGuide} onChange={e=>setTileGuide(e.target.checked)}/>바닥 타일 가이드선</label>
        <label><input type="checkbox" checked={shadow} onChange={e=>setShadow(e.target.checked)}/>바닥 그림자</label>
        <label><input type="checkbox" checked={baseline} onChange={e=>setBaseline(e.target.checked)}/>앵커 기준선</label>
        <label><input type="checkbox" checked={onion} onChange={e=>setOnion(e.target.checked)}/>이전 프레임 겹쳐보기</label>
      </div>
      {tileGuide && (renderer===false ? <p role="alert">바닥 타일 규격을 불러오지 못했습니다.</p> :
        <small>{Number(gameHeight)>0 && (reference?.height || Number(referenceHeight)>0)
          ? "바닥 타일 · "+(Number(gameHeight)>=120 ? "2×2" : "1×1")+" · "+(reference?.height ? "머리부터 앵커까지의 높이 기준" : "원본 높이 기준 · 머리 기준 미지정")
          : "바닥 타일을 보려면 머리 기준 또는 원본 높이와 게임 출력 높이를 지정하세요."}</small>)}
      <GeneratorSectionCard title="게임 출력 크기 검수" defaultOpen summary={(invalidReferenceHeight || invalidGameHeight) && "입력 확인 필요"}>
        <div className="ui-control-panel">
        <div className="ui-option-grid" role="group" aria-label="게임 출력 표시 옵션">
          <label><input type="checkbox" checked={gameSize} onChange={e=>setGameSize(e.target.checked)}/>게임 픽셀 크기로 표시</label>
          <label><input type="checkbox" checked={feet} onChange={e=>setFeet(e.target.checked)}/>등록된 양발 중심</label>
        </div>
        <div className="ui-action-row ui-field-row">
        <DecimalStepField label={fieldShadow ? "배율 기준 높이 (px)" : "원본 신체 높이 (px)"} min={0} positive increment={1} unit="px" required={false}
          value={fieldShadow ? referenceHeight : reference?.height ?? referenceHeight} readOnly={!!fieldShadow || !!reference} onChange={setReferenceHeight}
          invalid={invalidReferenceHeight} description={invalidReferenceHeight ? previewStatusId : undefined}/>
        {original?.runtimeDimensions?.profileHeightPercent != null ?
          <output>게임 출력 신체 높이 · {original.runtimeDimensions.gameBodyHeight}px (캐릭터 원장 {original.runtimeDimensions.profileHeightPercent}%)</output> :
          <><label>스프라이트 크기<select value={[40,80,120].includes(Number(gameHeight)) ? gameHeight : ""} onChange={e=>setGameHeight(e.target.value)}>
          <option value="" disabled>직접 입력</option>
          <option value="40">소형 · 40px</option>
          <option value="80">중형 · 80px</option>
          <option value="120">대형 · 120px</option>
        </select></label>
        <DecimalStepField label="게임 출력 신체 높이 (px)" min={0} positive increment={1} unit="px" required={false}
          value={gameHeight} onChange={setGameHeight} invalid={invalidGameHeight} description={invalidGameHeight ? previewStatusId : undefined}/></>}
        </div>
        {saveButton && <div className="ui-action-row">{saveButton}</div>}
        {fieldShadow && <fieldset className="ui-control-panel">
          <legend>야외필드 그림자</legend>
          <p>머리 기준은 검수용입니다. 게임 배율은 원본 기준 높이와 출현 체급으로 정합니다. 그림자의 중심은 배치 앵커입니다. 너비는 체급 높이의 배수입니다. 높이는 너비의 절반으로 자동 계산합니다.</p>
          <div className="ui-action-row ui-field-row">
            <label>유형<select value={fieldShadow.kind} onChange={e=>onShadowChange({...fieldShadow,kind:e.target.value})}>
              <option value={shadowKind.ground}>지상</option><option value={shadowKind.air}>비행</option>
            </select></label>
            <DecimalStepField label="그림자 너비" min={0.05} max={3} value={fieldShadow.width}
              increment={0.05} decimalPlaces={2} unit="배" onChange={width=>onShadowChange({...fieldShadow,width})}/>
            <DecimalStepField label="그림자 높이 (2:1)" readOnly value={normalizedShadow(fieldShadow)?.height ?? ""}
              min={0.025} max={1.5} increment={0.025} decimalPlaces={3} unit="배"/>
          </div>
          {!normalizedShadow(fieldShadow) && <p role="alert">너비는 0.05~3 사이로 입력하세요.</p>}
          {renderer===false && <p role="alert">필드 그림자를 불러오지 못했습니다. 페이지를 다시 열어 주세요.</p>}
          <div className="ui-action-row">{saveButton}<button type="button" onClick={()=>onShadowChange(original.runtimeDimensions.fieldShadow)}>저장한 그림자로 복원</button></div>
          <small>변경사항을 저장하세요. PNG와 GIF에는 그림자를 합성하지 않습니다.</small>
        </fieldset>}
        <p>높이 기준선은 앵커를 바닥으로 삼아 40·80·120px 높이를 표시합니다. {!fieldShadow && "머리 기준을 지정하거나 원본과 게임 출력 높이를 입력하세요."}</p>
        </div>
      </GeneratorSectionCard>
  </>;
}

function NewMonsterRegistration({measured,image,rows,frames,bounds,columns,disabled}){
  const [candidate,setCandidate]=useState(""),[displayName,setDisplayName]=useState("");
  const [monster,setMonster]=useState(""),[action,setAction]=useState(spriteAction.idle),[version,setVersion]=useState(sheetVersion.main),[source,setSource]=useState("");
  const [kind,setKind]=useState(registrationKind.monster),[referenceBodyHeight,setReferenceBodyHeight]=useState("");
  useEffect(()=>{setReferenceBodyHeight(measured);setReview(null);},[measured]);
  const [alignmentReviewed,setAlignmentReviewed]=useState(false);
  const [direction,setDirection]=useState(spriteDirection.down_left);
  const [frameCount,setFrameCount]=useState('');
  useEffect(()=>setAlignmentReviewed(false),[rows,frameCount,referenceBodyHeight,kind,monster,action]);
  const count=frameCount===''?rows.length:Number(frameCount);
  const selectedRows=useMemo(()=>rows.slice(0,count),[rows,count]);
  const [review,setReview]=useState(null),[busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const pending=useRef(false);
  const reasons=registrationIssues({rows:selectedRows,disabled,monster,version,source,action,kind,referenceBodyHeight,alignmentReviewed});
  if(version===sheetVersion.main && candidate && !candidateVersionPattern.test(candidate))reasons.push("채택할 테스트 회차를 확인하세요.");
  if(!Number.isInteger(count)||count<1||count>rows.length)reasons.push('등록 프레임 수를 확인하세요.');
  const currentReview=isRegistrationCurrent(review,selectedRows,columns,reasons);
  useEffect(()=>{
    if(review && !currentReview && !busy){
      setReview(null);
      setNotice("편집 내용이 변경되었습니다. 신규 등록 내용을 다시 검토하세요.");
    }
  },[review,currentReview,busy]);
  async function prepare(){
    if(busy || reasons.length)return;
    setNotice("");setBusy(true);
    try{
      const preview=await managementCommand(managementServiceIds.characterAnimation,managementCommandIds.sheetRegister,
        kind===registrationKind.companion?{companionPreview:monster,action}:{monsterPreview:monster,action});
      if(preview.requiresNewProfile&&!displayName.trim())throw new Error("신규 동료의 표시 이름을 입력하세요.");
      setReview({...preview,rows:selectedRows,columns});
    }
    catch(problem){setNotice('바인딩 조회 실패 · '+requestErrorMessage(problem));}finally{setBusy(false);}
  }
  async function register(){
    if(pending.current || !currentReview)return;
    pending.current=true;setBusy(true);setNotice("");
    const request={monster,action,version,source:source.trim(),payload:{
      image,columns:Number(columns),frames:selectedRows.map(row=>Object.fromEntries(fields.map(key=>[key,Number(row[key])]))),
      sourceFrames:(bounds || frames.map(({rect})=>[rect.x,rect.y,rect.width,rect.height])).slice(0,count)
    }};
    if(version===sheetVersion.main&&candidate)request.candidateVersion=candidate;
    if(kind===registrationKind.monster){request.direction=direction;request.expectedMetadataSha256=review.metadataSha256;}
    if(review.requiresNewProfile)request.newProfileName=displayName.trim();
    if(kind===registrationKind.companion){delete request.monster;request.companion=monster;request.referenceBodyHeight=Number(referenceBodyHeight);request.expectedBinding=review.binding;request.alignmentReviewed=alignmentReviewed;}
    try{
      const record=await managementCommand(managementServiceIds.characterAnimation,managementCommandIds.sheetRegister,request);
      if(!record?.path)throw new Error("등록 결과를 확인할 수 없습니다.");
      if(record.confirmed===false){
        setCandidate(record.version);
        setNotice(record.version+" 테스트본 저장 · "+record.path+" · 현재 게임 연결은 유지됩니다.");
      }else{
        setCandidate("");
        setNotice(record.version+" 확정 요청 접수 · "+record.path+" · DB 반영과 원장 발행 상태를 확인하세요.");
      }
    }
    catch(problem){setNotice("등록 결과를 확인하세요. "+requestErrorMessage(problem));}
    finally{pending.current=false;setBusy(false);setReview(null);}
  }
  function invalidate(setter,value){setter(value);setReview(null);setNotice("");}
  return <GeneratorSectionCard title="스프라이트 시트 등록" summary={busy ? "등록 중" : `${rows.length}프레임`}>
    <fieldset className="ui-control-panel" disabled={busy}><legend className="generator-visually-hidden">몬스터 등록 정보</legend>
    <p>테스트는 동작별로 다음 회차를 저장합니다. 확정하면 기존 원본을 보관하고 신규는 main, 기존은 등록 버전을 유지합니다.</p>
    <div className="ui-action-row ui-field-row"><label>대상<select value={kind} onChange={e=>{invalidate(setKind,e.target.value);setAction(spriteAction.idle);}}><option value={registrationKind.monster}>몬스터</option><option value={registrationKind.companion}>동료</option></select></label><label>대상 ID<input value={monster} onChange={e=>invalidate(setMonster,e.target.value)} placeholder={kind===registrationKind.companion?'mire':'slime'}/></label>
    <label>동작<select value={action} onChange={e=>invalidate(setAction,e.target.value)}><option value={spriteAction.idle}>대기</option><option value={spriteAction.walk}>걷기</option><option value={spriteAction.ready}>전투 준비</option><option value={spriteAction.attack}>공격</option>{kind===registrationKind.monster&&<option value={spriteAction.hurt}>피격</option>}</select></label>
    {kind===registrationKind.monster&&<label>원본 방향<select value={direction} onChange={e=>invalidate(setDirection,e.target.value)}><option value={spriteDirection.down_left}>왼쪽</option><option value={spriteDirection.down_right}>오른쪽 (등록 시 왼쪽으로 반전)</option></select></label>}
    <label>등록 프레임 수<input type="number" min="1" max={rows.length} value={frameCount} placeholder={String(rows.length)} onChange={e=>invalidate(setFrameCount,e.target.value)}/></label>
    <label>저장 방식<select value={version} onChange={e=>invalidate(setVersion,e.target.value)}>
      <option value={sheetVersion.main}>채택 (신규 main)</option><option value={sheetVersion.test}>테스트본 저장 (자동 번호)</option>
    </select></label>
    {version===sheetVersion.main&&<label>채택 회차<input value={candidate} placeholder="직접 확정 시 비움" onChange={e=>invalidate(setCandidate,e.target.value.trim())}/></label>}
    {kind===registrationKind.companion&&action===spriteAction.idle&&<label>신규 동료 표시 이름<input value={displayName} onChange={e=>invalidate(setDisplayName,e.target.value)}/></label>}
    <label>출처<input value={source} onChange={e=>invalidate(setSource,e.target.value)}/></label>{kind===registrationKind.companion&&<label>신체 기준 높이 (px)<input type="number" min="1" value={referenceBodyHeight} onChange={e=>invalidate(setReferenceBodyHeight,e.target.value)}/></label>}</div>
    <div className="ui-option-grid">{kind===registrationKind.companion&&<label><input type="checkbox" checked={alignmentReviewed} onChange={e=>invalidate(setAlignmentReviewed,e.target.checked)}/>프레임 앵커와 신체 기준 높이를 검수했습니다</label>}</div>
    {busy ? <p role="status">시트 등록 정보를 처리하고 있습니다.</p> : currentReview ?
      <section className="ui-control-panel sprite-update-review" aria-label="시트 등록 검토">
        <p>{monster} · {action} · {version}{kind===registrationKind.monster&&' · '+direction} · {selectedRows.length}프레임 · 출력 {columns}열 · 출처 {source.trim()}</p>{version===sheetVersion.main&&review.metadataSha256&&<p>기존 몬스터 v1 교체 · {review.metadataSha256.slice(0,12)}</p>}
        {version===sheetVersion.main&&candidate&&<p>{candidate}와 현재 입력이 일치할 때만 확정합니다.</p>}
        {version===sheetVersion.main&&review.binding&&<p>교체할 바인딩: {review.binding[3]} · {review.displayVersion ?? review.binding[4]} · {review.binding[5]} → {`character.${monster}.${action} · ${version}`}</p>}
        <div className="ui-action-row">
          <button type="button" data-variant="primary" onClick={register}>{version===sheetVersion.test?"테스트본 저장":"채택하기"}</button>
          <button type="button" onClick={()=>setReview(null)}>검토 취소</button>
        </div>
      </section> : <ActionButton onClick={prepare} reasons={reasons}>등록 검토</ActionButton>}
    {notice && <p role="status">{notice}</p>}
    </fieldset>
  </GeneratorSectionCard>;
}

function OptimizationPreview({result,fps}){
  const canvas=useRef(null),[playing,setPlaying]=useState(true),[frame,setFrame]=useState(0);
  const frames=result.coordinates.frames;
  useEffect(()=>{setFrame(0);setPlaying(true);},[result.id]);
  useEffect(()=>{if(!playing)return;const timer=setInterval(()=>setFrame(i=>(i+1)%frames.length),1000/Number(fps));return ()=>clearInterval(timer);},[playing,frames.length,fps]);
  useEffect(()=>{let active=true;const img=new Image();img.onload=()=>{if(!active||!canvas.current)return;const rect=frames[frame].rect,ctx=canvas.current.getContext('2d');canvas.current.width=rect.width;canvas.current.height=rect.height;ctx.clearRect(0,0,rect.width,rect.height);ctx.drawImage(img,rect.x,rect.y,rect.width,rect.height,0,0,rect.width,rect.height);};img.src='data:image/png;base64,'+result.image;return ()=>{active=false;};},[result.image,frames,frame]);
  return <section className="ui-control-panel" aria-label="최적화 후보 미리보기"><h3>최적화 후보 미리보기</h3><canvas ref={canvas} aria-label={`최적화 후보 ${frame+1}/${frames.length}프레임`} style={{maxWidth:'100%',background:'#888'}}/><div className="ui-action-row"><button type="button" onClick={()=>setPlaying(!playing)}>{playing?'일시 정지':'재생'}</button><span>{frame+1} / {frames.length} · {fps}fps</span></div></section>;
}

function FrameEditor({image,frames,initialColumns=4,bounds,original,onSaved}){
  const [rows,setRows]=useState(()=>frames.map(({rect,anchor})=>({...rect,anchorX:anchor.x,anchorY:anchor.y})));
  const [markers,setMarkers]=useState(()=>original?.animation?.markers ?? []);
  const [checkingSave,setCheckingSave]=useState(false);
  const previewSectionRef=useRef(null),exportSectionRef=useRef(null),coordinateCardRef=useRef(null);
  const [coordinateCardOpen,setCoordinateCardOpen]=useState(false);
  function focusEditorSection(currentSectionRef){
    currentSectionRef.current?.focus({preventScroll:true});
    currentSectionRef.current?.scrollIntoView({block:"start"});
  }
  function openCoordinateTable(){
    setCoordinateCardOpen(true);
    requestAnimationFrame(()=>focusEditorSection({current:coordinateCardRef.current?.querySelector("summary")}));
  }
  const [columns,setColumns]=useState(initialColumns),[busy,setBusy]=useState(false);
  const [measured,setMeasured]=useState("");
  const canRegisterMonster=!original?.metadataSha256;
  const [operation,setOperation]=useState(sheetOperation.sheet);
  const [optBasis,setOptBasis]=useState("height"),[optSize,setOptSize]=useState(256),[optPadding,setOptPadding]=useState(2);
  const [result,setResult]=useState(null),[error,setError]=useState("");
  const [first,setFirst]=useState(1),[last,setLast]=useState(rows.length),[fps,setFps]=useState(()=>original?.animation?.fps ?? 6);
  const rangeErrorId=useId(),outputColumnsErrorId=useId(),frameErrorId=useId(),sheetSizeErrorId=useId(),gifSizeErrorId=useId(),busyId=useId();
  const frameFieldIssues=rows.map(spriteFrameFieldIssues);
  const frameIssues=frameFieldIssues.map(issue=>Object.values(issue).join(" "));
  const alignedAnchorErrorId=useId(),alignedSizeErrorId=useId();
  const firstNonIntegerAnchor=rows.findIndex(row=>!Number.isInteger(Number(row.anchorX)) || !Number.isInteger(Number(row.anchorY)));
  const sourceFrameCount=original?.animation?.frames?.length || original?.layout?.frame_count || original?.layout?.columns*original?.layout?.rows;
  const sourceCountErrorId=useId();
  const sourceCountError=original?.metadataSha256 && sourceFrameCount!==rows.length
    ? Number.isInteger(sourceFrameCount)
      ? `원본 ${sourceFrameCount}프레임 · 현재 ${rows.length}프레임입니다. 원본 갱신에는 같은 프레임 수가 필요합니다.`
      : "원본 프레임 수를 확인할 수 없어 갱신할 수 없습니다."
    : "";
  const hasFrameIssues=frameIssues.some(Boolean);
  const invalidFrameCount=frameIssues.filter(Boolean).length;
  const editedFrameCount=rows.filter((currentFrameRow,currentFrameIndex)=>{
    const initialFrameRecord=frames[currentFrameIndex];
    return !initialFrameRecord || fields.some(currentFieldName=>{
      const initialFieldValue=currentFieldName===anchorField.anchorX ? initialFrameRecord.anchor.x :
        currentFieldName===anchorField.anchorY ? initialFrameRecord.anchor.y : initialFrameRecord.rect[currentFieldName];
      return Number(currentFrameRow[currentFieldName])!==initialFieldValue;
    });
  }).length;
  function focusFirstInvalidCoordinate(){
    setCoordinateCardOpen(true);
    requestAnimationFrame(()=>frameTableRef.current?.querySelector('input[aria-invalid="true"]')?.focus());
  }
  const invalidOutputColumns=invalidSpriteGridCount(columns);
  const rangeIssues=spriteFrameRangeIssues(first,last,rows.length);
  const invalidRange=rangeIssues.first || rangeIssues.last;
  const gifFrameError=!invalidRange && frameIssues.slice(Number(first)-1,Number(last)).some(Boolean);
  const sheetSizeIssues=spriteOutputSizeIssues(rows,columns);
  const reuseImage=canReuseBaselineImage(original,rows,columns);
  const reviewSizeIssues=reuseImage ? [] : sheetSizeIssues;
  const alignedSizeError=firstNonIntegerAnchor<0 && !sheetSizeIssues.length && alignedSpriteSizeExceeded(rows,columns)
    ? "앵커 정렬 후 출력 시트가 50,331,648픽셀을 초과합니다. 프레임 크기나 앵커 위치, 출력 열 수를 조정하세요." : "";
  const gifSizeIssues=invalidRange ? [] : spriteOutputSizeIssues(rows.slice(Number(first)-1,Number(last)),4,true);
  const [fieldShadow,setFieldShadow]=useState(original?.runtimeDimensions?.fieldShadow ?? null);
  const savedFront=original?.runtimeDimensions?.frontDistance??null;
  const [frontValue,setFrontValue]=useState(savedFront);
  const frontInvalid=frontValue!=null && (String(frontValue).trim()==="" || !Number.isFinite(Number(frontValue)) || Number(frontValue)<0 || Number(frontValue)>3840);
  const frontDistance=frontValue==null?null:Number(frontValue);
  const frontDirty=frontInvalid||frontDistance!==savedFront;
  const front=original?.source!==sheetSourceId.baseline && original?.runtimeDimensions?.sourceSha256 && original?.animation?.frames &&
    !original.path.startsWith("assets/sprites/effects/") ? {
      value:frontValue,invalid:frontInvalid,dirty:frontDirty,
      change:value=>{setFrontValue(value);setReview(null);}
    }:null;
  const [battleShadow,setBattleShadow]=useState(original?.runtimeDimensions?.battleShadow ?? null);
  const savedHeight=original?.runtimeDimensions?.gameBodyHeight ?? original?.animation?.gameBodyHeight ?? "";
  const [gameHeight,setGameHeight]=useState(savedHeight);
  const canvasIssueId=useId();
  const [headCoordinateDraft,setHeadCoordinateDraft]=useState(null);
  const [canvasEditIssue,setCanvasIssue]=useState("");
  const canvasIssue=canvasEditIssue || (headCoordinateDraft ? "입력한 머리끝 Y를 적용하거나 입력을 취소한 뒤 저장하세요." : "");
  const [review,setReview]=useState(null),[restoredFeet,setRestoredFeet]=useState({});
  const canvas=useRef(null),frameTableRef=useRef(null),reviewRef=useRef(null),reviewTrigger=useRef(null),saving=useRef(null),exportRequest=useRef(null),exportFocus=useRef(false),exportErrorRef=useRef(null),exportResultRef=useRef(null);
  useEffect(()=>()=>{const request=exportRequest.current,saveRequest=saving.current;exportRequest.current=null;saving.current=null;request?.abort();saveRequest?.abort();},[]);
  useEffect(()=>{if(busy || (!error && !result) || !exportFocus.current)return;exportFocus.current=false;const frame=requestAnimationFrame(()=>restoreLostFocus(document,visibleFocusTarget(error ? exportErrorRef.current : exportResultRef.current)));return ()=>cancelAnimationFrame(frame);},[busy,error,result]);
  useEffect(()=>{if(review && (document.activeElement===reviewTrigger.current || document.activeElement===document.body))reviewRef.current?.focus();},[review]);
  function clearGifResult(){
    if(result?.gif)setResult(null);
    setError("");
  }
  function markGifRange(edge,frame){
    const [nextFirst,nextLast]=markedGifRange(first,last,rows.length,edge,frame);
    if(nextFirst===Number(first) && nextLast===Number(last))return;
    setFirst(nextFirst);
    setLast(nextLast);
    clearGifResult();
  }
  function readBodyReference(){
    if(!original?.metadataSha256)return null;
    const reference=canvas.current?.spriteEditorState?.bodyReference;
    return reference?{frame:reference.frame,headY:reference.headY}:null;
  }
  function editRows(next){
    setRows(next);
    setReview(null);setResult(null);setError("");
  }
  function update(index,field,value){
    editRows(rows.map((row,i)=>i===index?{...row,[field]:value}:row));
  }
  async function exportSheet(event,direct=false){
    event.preventDefault();if(exportRequest.current || saving.current)return;
    const controller=new AbortController();let timedOut=false;exportRequest.current=controller;exportFocus.current=event.currentTarget.contains(document.activeElement);
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    const action=direct?sheetOperation.review:event.nativeEvent.submitter?.value;
    setOperation(action || sheetOperation.sheet);
    setBusy(true);setError("");
    if(action!==sheetOperation.review)setResult(null);
    try{
      const gif=action===sheetOperation.gif;
      if((gif ? rows.slice(Number(first)-1,Number(last)) : rows).some(spriteFrameIssue))throw new Error("프레임 크롭과 앵커 입력을 확인하세요.");
      if(!gif && invalidOutputColumns)throw new Error("출력 열 수는 1~128의 정수여야 합니다.");
      if(gif && invalidSpriteFrameRange(first,last,rows.length))throw new Error("GIF 시작·끝 프레임은 시트 범위 안의 정수여야 합니다.");
      const sizeIssues=gif ? gifSizeIssues : action===sheetOperation.review ? reviewSizeIssues : sheetSizeIssues;
      if(sizeIssues.length)throw new Error(sizeIssues.join(" "));
      const start=gif?Number(first)-1:0,end=gif?Number(last):rows.length;
      if(!Number.isInteger(start)||!Number.isInteger(end)||start<0||end<=start||end>rows.length){
        throw new Error("GIF 시작·끝 프레임은 시트 범위 안의 정수여야 합니다.");
      }
      const payload={image,columns:gif?4:Number(columns),
        frames:rows.slice(start,end).map(row=>Object.fromEntries(fields.map(key=>[key,Number(row[key])]))),
        sourceFrames:bounds?bounds.slice(start,end):frames.slice(start,end).map(({rect})=>[rect.x,rect.y,rect.width,rect.height]),
        fps:Number(fps)
      };
      if(action===sheetOperation.optimize)payload.optimize={basis:optBasis,size:Number(optSize),padding:Number(optPadding)};
      if(action===sheetOperation.aligned){
        if(firstNonIntegerAnchor>=0)throw new Error("앵커 정렬 시트를 내보내려면 앵커 좌표를 정수 픽셀로 입력하세요.");
        if(alignedSizeError)throw new Error(alignedSizeError);
        payload.alignAnchors=true;
      }
      if(action===sheetOperation.review){
        reviewTrigger.current=document.activeElement;
        const registered=original.animation?.frames;
        if(sourceCountError)throw new Error(sourceCountError);
        const changed=registered?registered.filter(({rect,anchor},i)=>{
          const next=payload.frames[i];
          return ["x","y","width","height"].some(key=>rect[key]!==next[key]) || anchor.x!==next.anchorX || anchor.y!==next.anchorY;
        }).length:sourceFrameCount;
        const height=Number(gameHeight);
        const heightChanged=height!==Number(savedHeight);
        if(heightChanged && (!Number.isFinite(height) || height<=0))throw new Error(gameHeightError);
        if(fieldShadow && !normalizedShadow(fieldShadow))throw new Error("야외필드 그림자 범위를 확인하세요.");
        if(battleShadow && !normalizedBattleSpriteShadow(battleShadow))throw new Error("전투 그림자 범위를 확인하세요.");
        if(frontInvalid)throw new Error("전면 거리를 0~3840px로 입력하세요.");
        const draft={frontDistance:frontDirty?frontDistance:undefined,payload,changed,markers:structuredClone(markers),fieldShadow:normalizedShadow(fieldShadow),battleShadow:normalizedBattleSpriteShadow(battleShadow),gameBodyHeight:heightChanged ? height : undefined,bodyReference:readBodyReference()};
        if(direct)await save(draft);
        else {exportFocus.current=false;setReview(draft);}
        return;
      }
      const sheetExportCommand = gif ? managementCommandIds.sheetGif : managementCommandIds.sheetExport;
      const pendingSheetExport = managementCommand(
        managementServiceIds.characterAnimation, sheetExportCommand, payload, {signal: controller.signal},
      );
      const record = await untilAborted(pendingSheetExport, controller.signal);
      if (exportRequest.current !== controller) return;
      const hasExportFiles = gif ? record.gif : record.image && record.coordinates;
      if (!record.id || !hasExportFiles) throw new Error("내보내기 결과를 확인할 수 없습니다.");
      setResult({...record,aligned:action===sheetOperation.aligned,optimizePayload:action===sheetOperation.optimize?payload:null});
    }catch(problem){if(exportRequest.current===controller && (!controller.signal.aborted || timedOut))setError(timedOut ? "내보내기 응답 시간이 초과됐습니다. 다시 시도하세요." : requestErrorMessage(problem));}
    finally{clearTimeout(timeout);if(exportRequest.current===controller){exportRequest.current=null;setBusy(false);}}
  }
  async function save(review){
    if(saving.current || !review)return;
    const controller=new AbortController();saving.current=controller;
    let requested=false;
    if(reviewRef.current)exportFocus.current=reviewRef.current.contains(document.activeElement);
    setBusy(true);setError("");
    try{
      const request={path:original.path,metadataSha256:original.metadataSha256,payload:review.payload,confirm:true};
      if(original.source!==sheetSourceId.baseline)request.markers=review.markers;
      if(JSON.stringify(review.bodyReference)!==JSON.stringify(readBodyReference())){
        throw new Error("머리 기준이 바뀌었습니다. 원본 갱신 내용을 다시 검토하세요.");
      }
      if(review.fieldShadow){
        request.fieldShadow=review.fieldShadow;
        request.sourceSha256=original.runtimeDimensions.sourceSha256;
      }
      if(review.frontDistance!==undefined){
        request.frontDistance=review.frontDistance;
        request.sourceSha256=original.runtimeDimensions.sourceSha256;
      }
      if(review.battleShadow){request.battleShadow=review.battleShadow;request.sourceSha256=original.runtimeDimensions.sourceSha256;}
      if(review.gameBodyHeight)request.gameBodyHeight=review.gameBodyHeight;
      if(review.bodyReference)request.bodyReference=review.bodyReference;
      if(review.optimized){request.expectedOptimizedSha256=review.expectedSha256;if(original.runtimeDimensions?.sourceSha256)request.sourceSha256=original.runtimeDimensions.sourceSha256;}
      if(original.source===sheetSourceId.baseline)request.source=sheetSourceId.baseline;
      requested=true;const record=await saveSheet(request,controller.signal,()=>setCheckingSave(true));
      if(saving.current!==controller)return;
      const expectedPath=original.source===sheetSourceId.baseline && original.path.endsWith("-v1.png")
        ? original.path.replace(/-v1[.]png$/,"-main.png").replace(/-[0-9]+frames-main[.]png$/,`-${review.payload.frames.length}frames-main.png`)
        : original.path;
      if(!record.id || record.path!==expectedPath)throw new Error("원본 갱신 결과를 확인할 수 없습니다.");
      onSaved(original.source===sheetSourceId.baseline?record:{...record,expectedMarkers:review.markers,previousHash:original.metadataSha256});
    }catch(problem){if(saving.current===controller && !controller.signal.aborted)setError((requested ? "원본 갱신 결과를 확인하지 못했습니다. 다시 요청하기 전에 원본과 갱신 기록을 확인하세요. · " : "")+requestErrorMessage(problem));}
    finally{if(saving.current===controller){saving.current=null;setCheckingSave(false);setBusy(false);setReview(null);}}
  }
  function reviewOptimized(){
    if(!result?.optimizePayload || !original?.metadataSha256 || original.source===sheetSourceId.baseline || sourceCountError)return;
    reviewTrigger.current=document.activeElement;
    if(frontInvalid){setError("전면 거리를 확인하세요.");return;}
    setReview({frontDistance:frontDirty?frontDistance:undefined,payload:result.optimizePayload,changed:rows.length,markers:structuredClone(markers),fieldShadow:normalizedShadow(fieldShadow),battleShadow:normalizedBattleSpriteShadow(battleShadow),bodyReference:readBodyReference(),optimized:true,expectedSha256:result.coordinates.sha256});
  }
  const markerDirty=!sameMarkers(markers,original?.animation?.markers);
  const assetSave=original?.metadataSha256 && original.source!==sheetSourceId.baseline;
  const saveButton=original?.metadataSha256 && <button title={reviewSizeIssues.join(" ") || undefined} type={assetSave?"button":"submit"} value={sheetOperation.review} data-variant="primary"
    disabled={busy || !!canvasIssue || Boolean(sourceCountError) || invalidOutputColumns || hasFrameIssues || reviewSizeIssues.length>0}
    aria-describedby={[canvasIssue && canvasIssueId,sourceCountError && sourceCountErrorId,invalidOutputColumns && outputColumnsErrorId,hasFrameIssues && frameErrorId,reviewSizeIssues.length>0 && sheetSizeErrorId].filter(Boolean).join(" ") || undefined}
    onClick={assetSave ? event=>exportSheet(event,true) : undefined}>
    {checkingSave ? "저장 결과 확인 중…" : busy && operation===sheetOperation.review ? "원본 갱신 중…" : assetSave ? "변경사항 저장" : "원본 갱신 검토"}
  </button>;
  const feedback=busy
    ? <p id={busyId} role="status">{operation===sheetOperation.review?"원본 갱신을 처리하고 있습니다.":"내보내는 중입니다."}</p>
    : error && <p ref={exportErrorRef} tabIndex={-1} role="alert">{error}</p>;
  const reviewPanel=review && <section ref={reviewRef} className="sprite-update-review ui-control-panel" tabIndex={-1} aria-label="원본 갱신 검토">
      <h3>{review.optimized ? "최적화 결과로 원본 교체" : "원본 갱신 검토"}</h3>
      <p className="sprite-source-path">저장 대상 · {original.path}</p>
      {review.optimized && <p>최적화 결과로 교체 · 프레임 크기 {result?.coordinates?.frames?.[0]?.rect?.width} × {result?.coordinates?.frames?.[0]?.rect?.height}px · 머리와 신체 높이 기준은 함께 변환됩니다.</p>}<p>좌표 변경 {review.changed} / {rows.length}프레임 · 출력 {columns}열</p>
      {review.bodyReference && <p>기준 프레임 앵커 · X {review.payload.frames[review.bodyReference.frame-1].anchorX} · Y {review.payload.frames[review.bodyReference.frame-1].anchorY}</p>}
      {review.fieldShadow && <p>그림자 · {review.fieldShadow.kind===shadowKind.air ? "비행" : "지상"} · 배치 앵커 중심 · 너비 {review.fieldShadow.width}배 · 높이 {review.fieldShadow.height}배</p>}
      {review.battleShadow && <p>이 스프라이트의 전투 그림자 · 너비 {review.battleShadow.width}배 · 높이 {review.battleShadow.height}배 · 불투명도 {review.battleShadow.opacity}</p>}
      {review.frontDistance!==undefined && <p>전면 기준선 · {review.frontDistance==null?"자동 계산":review.frontDistance+"px"}</p>}
      {review.gameBodyHeight && <p>게임 출력 신체 높이 · {review.gameBodyHeight}px</p>}
      {review.bodyReference && <p>머리 기준 · {review.bodyReference.frame}번 프레임 · Y {review.bodyReference.headY}px</p>}
      <p>{original.source===sheetSourceId.baseline?"베이스라인 이미지·좌표맵·YAML 파일을 갱신":"등록 이미지·좌표맵·등록부와 잠금 해시를 갱신하고 에셋 워커에 DB 반영을 요청"}합니다.</p>
      <div className="ui-action-row generation-review-actions"><button type="button" data-variant="primary" onClick={()=>save(review)}>원본에 저장</button>
      <button type="button" onClick={()=>{const focused=document.activeElement;setReview(null);requestAnimationFrame(()=>{if((document.activeElement===document.body || document.activeElement===focused) && reviewTrigger.current?.isConnected)reviewTrigger.current.focus();});}}>검토 취소</button></div></section>;
  const output=result && <section className="ui-control-panel ui-export-result" ref={exportResultRef} tabIndex={-1} aria-label="내보내기 결과">
    <div className="ui-action-row">
      <strong role="status">{result.gif?"GIF":result.aligned?"앵커 정렬 시트":"시트와 좌표맵"} 내보내기 완료</strong>
      <JobIdentifier compact id={result.id}/>
    </div>
    {result.gif && <small>{result.frameCount}프레임 · 프레임당 {result.durationMs}ms</small>}
    {result.optimizePayload && <>
      <OptimizationPreview result={result} fps={result.optimizePayload.fps}/>
      {original?.metadataSha256 && original.source!==sheetSourceId.baseline && <div className="ui-action-row">
        <button type="button" onClick={reviewOptimized} disabled={!!sourceCountError} aria-expanded={!!review?.optimized}>최적화 결과로 교체 검토</button>
      </div>}
      {review?.optimized && reviewPanel}
    </>}
    <div className="ui-action-row">
      {result.gif ? <a download="preview.gif" href={"data:image/gif;base64,"+result.gif}>GIF 다운로드</a> : <>
        <a href={"data:image/png;base64,"+result.image} download="sprite-sheet.png">시트 PNG 다운로드</a>
        <a href={"data:application/json;charset=utf-8,"+encodeURIComponent(JSON.stringify(result.coordinates,null,2))} download="coordinates.json">좌표맵 JSON 다운로드</a>
      </>}
    </div>
  </section>;
  return <form noValidate onSubmit={event=>canvasIssue ? event.preventDefault() : exportSheet(event)} className="sprite-edit-form"><fieldset disabled={busy} aria-describedby={busy ? busyId : undefined}><legend className="generator-visually-hidden">시트 편집과 내보내기</legend>
    <h2>크롭과 앵커 편집</h2>
    <div className="ui-action-row" role="group" aria-label="편집 영역 이동">
      <button type="button" onClick={()=>focusEditorSection(previewSectionRef)}>미리보기로 이동</button>
      <button type="button" onClick={openCoordinateTable}>좌표표 열기</button>
      <button type="button" onClick={()=>focusEditorSection(exportSectionRef)}>내보내기로 이동</button>
    </div>
    {assetSave && <p>어느 곳에서든 ‘변경사항 저장’을 누르면 현재 시트에 반영한 모든 편집 내용이 함께 저장됩니다.</p>}
    <div className="ui-control-panel">
    {hasFrameIssues && <div className="ui-action-row">
      <span id={frameErrorId} role="alert">{invalidFrameCount}개 프레임의 크롭과 앵커 입력을 확인하세요.</span>
      <button type="button" onClick={focusFirstInvalidCoordinate}>첫 오류로 이동</button>
    </div>}
    <GeneratorSectionCard title="등록 프레임 좌표" cardRef={coordinateCardRef} open={coordinateCardOpen} onOpenChange={setCoordinateCardOpen}
      summary={rows.length+"프레임 · 좌표 변경 "+editedFrameCount+"개"+(hasFrameIssues ? " · 입력 확인 필요 "+invalidFrameCount+"개" : "")}>
    <p>크롭 좌표와 크기는 정수로 입력하세요. 앵커는 소수를 직접 입력할 수 있습니다. 모든 증감 버튼은 1px씩 조정합니다.</p>
    <div ref={frameTableRef} className="sprite-frame-table"><ResultTable hideTitle table={{title:"등록 프레임 좌표",columns:["프레임",...labels],
      rows:rows.map((row,i)=>[i+1,...fields.map((field,j)=>{
        const {min,max,step}=spriteFrameInputs[field];
        return <DecimalStepField tableCell label={(i+1)+"번 "+labels[j]} min={min} max={max} increment={1} inputStep={step}
          invalid={!!frameFieldIssues[i][field]} description={frameFieldIssues[i][field] ? `${frameErrorId}-${i}-${field}` : undefined}
          value={row[field]} onChange={value=>update(i,field,value)}/>;
      })])}}/></div>
    {frameFieldIssues.map((issues,i)=>Object.entries(issues).map(([field,issue])=><p id={`${frameErrorId}-${i}-${field}`} key={`${i}-${field}`}>{i+1}번 {labels[fields.indexOf(field)]}: {issue}</p>))}
    {saveButton && <div className="ui-action-row">{saveButton}</div>}
    </GeneratorSectionCard>
    {original?.source!==sheetSourceId.baseline && <GeneratorSectionCard title="스프라이트 최적화">
      <div className="ui-control-panel"><p>모든 프레임에 같은 크롭과 배율을 적용합니다. 투명 배경 시트만 사용하세요. 결과는 별도 후보로 저장됩니다.</p>
        <p>세로 기준 권장 크기는 캐릭터 256px, 몬스터 소형 128px · 중형 256px · 대형 384px · 초대형 512px입니다. 여백이 포함된 크기입니다.</p>
        <div className="ui-action-row ui-field-row"><label>크기 기준<select value={optBasis} onChange={e=>{setOptBasis(e.target.value);setResult(null);setReview(null);}}><option value="height">세로</option><option value="width">가로</option><option value="longest">가장 긴 변</option></select></label>
        <label>최대 크기<select value={optSize} onChange={e=>{setOptSize(Number(e.target.value));setResult(null);setReview(null);}}><option value={128}>128px</option><option value={256}>256px</option><option value={384}>384px</option><option value={512}>512px</option></select></label>
        <DecimalStepField label="여백" min={0} max={20} unit="px" increment={1} inputStep={1} value={optPadding} onChange={value=>{setOptPadding(value);setResult(null);setReview(null);}}/></div>
        <button type="submit" value={sheetOperation.optimize} disabled={hasFrameIssues || invalidOutputColumns || optPadding==="" || !Number.isInteger(Number(optPadding)) || Number(optPadding)<0 || Number(optPadding)>20}>최적화 후보 내보내기</button>
      </div>
    </GeneratorSectionCard>}
    {assetSave && original.animation?.clips?.filter(clip=>markerActions.includes(clip.action)).map(clip=>{
      const kind=clip.action===spriteAction.hurt?markerType.hurtStart:markerType.hit;
      const selected=markers.filter(item=>item.clipId===clip.clipId && item.type===kind).map(item=>item.frameIndex+1).sort((a,b)=>a-b);
      return <fieldset className="ui-control-panel" key={clip.clipId}>
        <legend>프레임 마커 · {clip.action} · {clip.direction}</legend>
        <small>{kind===markerType.hit?'명중 프레임은 여러 개 선택할 수 있습니다.':'피격 시작 프레임은 하나만 선택할 수 있습니다.'}</small>
        <div className="ui-option-grid">{clip.frames.map((frame,index)=>
          <label key={index}><input type="checkbox" checked={selected.includes(index+1)} onChange={event=>{
            const checked=event.target.checked;
            setMarkers(previous=>toggleMarker(previous,clip.clipId,index,kind,checked));
            setReview(null);
          }}/>{index+1}번 · {kind===markerType.hit?'명중':'피격 시작'}</label>)}</div>
        <div className="ui-action-row sprite-distance-state">
          <span role="status">{selected.length?selected.join(', ')+'번 선택':'선택 없음'}{markerDirty?' · 마커 미저장':''}</span>
          {saveButton}
        </div>
        <small>마커와 반영한 캔버스 편집을 함께 저장합니다.</small>
        {markerDirty && busy && <span role="status">저장 처리 중…</span>}
        {markerDirty && error && <small>{error}</small>}
      </fieldset>;
    })}
    {original?.animation?.animationId && original.animation.version && <SpriteAnchorRestore saveButton={saveButton} original={original} rows={rows}
      onRestore={snapshot=>{editRows(snapshot.rows);setRestoredFeet(snapshot.feet);}}/>}
    <h2 ref={previewSectionRef} tabIndex={-1} className="ui-focus-target">프레임 미리보기</h2>
    <SpritePreview front={front} headCoordinateDraft={headCoordinateDraft} setHeadCoordinateDraft={setHeadCoordinateDraft} saveButton={saveButton} onMeasured={setMeasured} fieldShadow={fieldShadow} onShadowChange={value=>{setFieldShadow(value);setReview(null);}} gifRange={invalidRange ? "GIF 범위 확인 필요" : `GIF ${first}–${last} · ${Number(last)-Number(first)+1}프레임`} onGifRange={markGifRange}
      gameHeight={gameHeight} setGameHeight={value=>{setGameHeight(value);setReview(null);}} restoredFeet={restoredFeet} canvas={canvas} onReferenceEdit={()=>{setReview(null);setResult(null);}} canvasIssue={canvasIssue} setCanvasIssue={setCanvasIssue} onEdit={editRows} rows={rows} image={image} bounds={bounds} fps={fps} original={original}/></div>
    {battleShadow && <fieldset className="ui-control-panel"><legend>이 스프라이트의 전투 그림자</legend><p>시트별 속성입니다. 전투에서 이 시트가 표시될 때 적용되며 크기는 전투자 높이의 배수입니다.</p><div className="ui-action-row ui-field-row">{[['width','너비',0.05,3],['height','높이',0.01,1.5],['opacity','불투명도',0,1]].map(([key,label,min,max])=><DecimalStepField key={key} label={label} min={min} max={max} increment={0.01} inputStep={0.01} decimalPlaces={2} value={battleShadow[key]} onChange={value=>{setBattleShadow(previous=>({...previous,[key]:value}));setReview(null);}}/>)}</div>{!normalizedBattleSpriteShadow(battleShadow)&&<p role="alert">너비 0.05~3, 높이 0.01~1.5, 불투명도 0~1을 입력하세요.</p>}<div className="ui-action-row">{saveButton}<button type="button" onClick={()=>{setBattleShadow(original.runtimeDimensions.battleShadow);setReview(null);}}>저장값으로 복원</button></div><p>변경사항을 저장하면 이 시트의 출처와 등록 해시가 함께 갱신됩니다.</p></fieldset>}
    <section className="sprite-export ui-control-panel"><h2 ref={exportSectionRef} tabIndex={-1} className="ui-focus-target">{original?.metadataSha256?"저장 및 내보내기":"파일 내보내기"}</h2>
    <div className="ui-action-row"><button type="button" onClick={()=>focusEditorSection(previewSectionRef)}>미리보기로 돌아가기</button></div>
    <fieldset className="ui-control-panel"><legend>시트 배치</legend>
    <div className="ui-action-row ui-field-row"><DecimalStepField label="출력 열 수" min={1} max={128} increment={1} inputStep={1}
      value={columns} invalid={invalidOutputColumns} description={invalidOutputColumns ? outputColumnsErrorId : undefined}
      onChange={value=>{setColumns(value);setReview(null);if(result && !result.gif)setResult(null);}}>
      {invalidOutputColumns && <small id={outputColumnsErrorId}>1~128의 정수를 입력하세요.</small>}
    </DecimalStepField>
      {!invalidOutputColumns && <p role="status">{rows.length}프레임 · {columns}열 × {Math.ceil(rows.length/Number(columns))}행 · 빈칸 {(Number(columns)-rows.length%Number(columns))%Number(columns)}개</p>}
    </div>
    <small>열 수는 {original?.metadataSha256?"원본과 PNG 시트에":"PNG 시트에"} 적용됩니다. GIF 재생 순서는 유지됩니다.</small>
    {original?.metadataSha256 && <div className="ui-control-panel">
      <p>좌표 변경 {editedFrameCount} / {rows.length}프레임{markerDirty ? " · 마커 변경" : ""}{frontDirty ? " · 전면 거리 변경" : ""}</p>
      <small className="sprite-source-path">저장 대상 · {original.path}</small>
      {checkingSave && <p role="status">저장 응답이 지연되어 갱신 이력을 확인하고 있습니다. 저장 요청은 다시 보내지 않습니다.</p>}
      <div className="ui-action-row">{saveButton}</div>
      {!review?.optimized && reviewPanel}
    </div>}
    </fieldset>
    {sheetSizeIssues.length>0 && <p id={sheetSizeErrorId}>{sheetSizeIssues.join(" ")}</p>}
    {canvasIssue && <p id={canvasIssueId}>{canvasIssue}</p>}
    {operation!==sheetOperation.gif && operation!==sheetOperation.sheet && operation!==sheetOperation.aligned && feedback}
    {sourceCountError && <p id={sourceCountErrorId}>{sourceCountError}</p>}
    <fieldset className="ui-control-panel"><legend>PNG 시트와 좌표맵</legend>
    <p>원본은 유지됩니다. 앵커 정렬을 선택하면 각 프레임에 투명 여백을 더해 앵커 위치를 맞춥니다.</p>
    <div className="ui-action-row"><button disabled={!!canvasIssue || invalidOutputColumns || hasFrameIssues || sheetSizeIssues.length>0} aria-describedby={[canvasIssue && canvasIssueId,invalidOutputColumns && outputColumnsErrorId,hasFrameIssues && frameErrorId,sheetSizeIssues.length>0 && sheetSizeErrorId].filter(Boolean).join(" ") || undefined}>기본 시트 내보내기</button>
    <button value={sheetOperation.aligned} disabled={!!canvasIssue || Boolean(alignedSizeError) || firstNonIntegerAnchor>=0 || invalidOutputColumns || hasFrameIssues || sheetSizeIssues.length>0} aria-describedby={[canvasIssue && canvasIssueId,invalidOutputColumns && outputColumnsErrorId,hasFrameIssues && frameErrorId,sheetSizeIssues.length>0 && sheetSizeErrorId,firstNonIntegerAnchor>=0 && alignedAnchorErrorId,alignedSizeError && alignedSizeErrorId].filter(Boolean).join(" ") || undefined}>앵커 정렬 시트 내보내기</button>
    </div>
    {alignedSizeError && <p id={alignedSizeErrorId}>{alignedSizeError}</p>}
    {firstNonIntegerAnchor>=0 && <p id={alignedAnchorErrorId}>앵커 정렬에는 정수 좌표가 필요합니다. {firstNonIntegerAnchor+1}번 프레임에 소수 앵커가 있습니다. 정밀도를 유지하려면 시트와 좌표맵을 함께 내보내세요.</p>}
    {(operation===sheetOperation.sheet || operation===sheetOperation.aligned) && feedback}
    {!result?.gif && output}
    </fieldset>
    <fieldset className="ui-control-panel"><legend>GIF 내보내기</legend>
      <div className="ui-action-row ui-field-row">
      <DecimalStepField label="시작 프레임" min={1} max={rows.length} increment={1} inputStep={1}
        value={first} onChange={value=>{setFirst(value);clearGifResult();}}
        invalid={rangeIssues.first} description={rangeIssues.first ? rangeErrorId : undefined}/>
      <DecimalStepField label="끝 프레임" min={1} max={rows.length} increment={1} inputStep={1}
        value={last} onChange={value=>{setLast(value);clearGifResult();}}
        invalid={rangeIssues.last} description={rangeIssues.last ? rangeErrorId : undefined}/>
      <label>재생 속도 (FPS)<select value={fps} onChange={e=>{setFps(e.target.value);clearGifResult();}}>
        {[4,6,8,12,16,24,30].map(rate=><option key={rate}>{rate}</option>)}</select></label>
      </div>
      {invalidRange
        ? <p id={rangeErrorId} role="alert">1~{rows.length} 사이의 정수를 입력하세요. 시작 프레임은 끝 프레임보다 클 수 없습니다.</p>
        : <p role="status">{Number(last)-Number(first)+1}프레임 · {fps} FPS · 약 {((Number(last)-Number(first)+1)/Number(fps)).toFixed(2)}초</p>}
      {gifFrameError && <p>선택 범위의 등록 프레임 좌표를 확인하세요.</p>}
      {gifSizeIssues.length>0 && <p id={gifSizeErrorId}>{gifSizeIssues.join(" ")}</p>}
      <div className="ui-action-row"><button value={sheetOperation.gif} disabled={!!canvasIssue || invalidRange || gifSizeIssues.length>0 || gifFrameError} aria-describedby={[canvasIssue && canvasIssueId,invalidRange && rangeErrorId,gifSizeIssues.length>0 && gifSizeErrorId,gifFrameError && frameErrorId].filter(Boolean).join(" ") || undefined}>선택 범위 GIF 내보내기</button>
        <button type="button" onClick={()=>markGifRange(gifEdge.all)} disabled={Number(first)===1 && Number(last)===rows.length}>전체 범위로 재설정</button></div>
      {operation===sheetOperation.gif && feedback}
      {result?.gif && output}
    </fieldset>
    {canRegisterMonster && <NewMonsterRegistration measured={measured} image={image} rows={rows} frames={frames} bounds={bounds} columns={columns} disabled={busy || !!canvasIssue || invalidOutputColumns || hasFrameIssues || sheetSizeIssues.length>0}/>}
    </section></fieldset>
  </form>;
}

export function gridEdges(size,count){
  return Array.from({length:count+1},(_,index)=>{
    const boundary=size*index/count,lower=Math.floor(boundary);
    // Match the Python editor's round-to-even rule for half-pixel boundaries.
    return boundary-lower===0.5?lower+(lower%2):Math.round(boundary);
  });
}

function SpriteChangeConfirmation({label,children,busy=false,onConfirm,onCancel,confirmLabel,returnFocus,descriptionId,restoreOnConfirm=false,scrollIntoView=false}){
  const container=useRef(null),trigger=useRef(null);
  useEffect(()=>{
    trigger.current=returnFocus || document.activeElement;
    const panel=container.current;
    panel?.focus({preventScroll:true});
    if(scrollIntoView)panel?.scrollIntoView({block:"center",inline:"nearest"});
  },[]);
  function finish(action){
    const focused=document.activeElement;action();
    requestAnimationFrame(()=>{if((document.activeElement===document.body || document.activeElement===focused) && trigger.current?.isConnected)trigger.current.focus();});
  }
  return <section ref={container} tabIndex={-1} className="ui-focus-target ui-control-panel" aria-label={label}><p id={descriptionId}>{children}</p>
    <div className="ui-action-row">
    <button type="button" disabled={busy} onClick={restoreOnConfirm ? ()=>finish(onConfirm) : onConfirm}>{confirmLabel}</button><button type="button" disabled={busy} onClick={()=>finish(onCancel)}>편집 유지</button></div></section>;
}

export function GridReplaceConfirmation({dimensions,onConfirm,onCancel,returnFocus,descriptionId}){
  return <SpriteChangeConfirmation restoreOnConfirm label="프레임 재분할 확인" onConfirm={onConfirm} onCancel={onCancel} returnFocus={returnFocus} descriptionId={descriptionId} confirmLabel="편집 버리고 다시 나누기">{dimensions}로 다시 나누면 현재 프레임 편집 내용이 사라집니다. GIF 범위는 새 시트의 첫 프레임부터 마지막 프레임까지로 설정됩니다.</SpriteChangeConfirmation>;
}

function GridEditor({sheetImage,detail,size,onSaved,onGridCreated}){
  const [columns,setColumns]=useState(detail.layout?.columns ?? 4),[rows,setRows]=useState(detail.layout?.rows ?? 2);
  const [grid,setGrid]=useState(null),[pending,setPending]=useState(null),[error,setError]=useState("");
  const changeTrigger=useRef(null),columnsError=useId(),rowsError=useId(),confirmId=useId();
  const invalidColumns=invalidSpriteGridCount(columns),invalidRows=invalidSpriteGridCount(rows);
  const invalidGrid=!invalidColumns && !invalidRows && size && invalidSpriteGrid(columns,rows,size);
  function split(event){
    event.preventDefault();
    const cols=Number(columns),lines=Number(rows);
    if(invalidSpriteGrid(columns,rows,size)){
      setError("최대 128프레임이며 각 셀은 최소 1픽셀이어야 합니다.");return;
    }
    const xs=gridEdges(size.width,cols),ys=gridEdges(size.height,lines);
    const frames=[];
    for(let row=0;row<lines;row++){
      for(let col=0;col<cols;col++){
        const width=xs[col+1]-xs[col],height=ys[row+1]-ys[row];
        frames.push({rect:{x:xs[col],y:ys[row],width,height},anchor:{x:Math.floor(width/2),y:height-1}});
      }
    }
    if(!detail.metadataSha256 && detail.source!==sheetSourceId.baseline){
      try{measureGrid(sheetImage.current,frames);}
      catch{setError("실루엣을 읽을 수 없습니다. 원본 PNG의 크기와 로딩 상태를 확인하세요.");return;}
    }
    const next={original:{...detail,estimatedHeadY:frames[0].headY},key:cols+"x"+lines,frames,columns:cols,revision:(grid?.revision ?? -1)+1};
    if(grid){changeTrigger.current=document.activeElement;setPending(next);}else{setGrid(next);onGridCreated();}
    setError("");
  }
  return <><form onSubmit={split}><fieldset className="ui-control-panel" disabled={!!pending} aria-describedby={pending?confirmId:undefined}><legend>원본 시트 분할</legend>
    <div className="ui-action-row ui-field-row">
    <DecimalStepField label="원본 열" min={1} max={128} increment={1} inputStep={1} value={columns} onChange={setColumns}
      invalid={invalidColumns} description={invalidColumns ? columnsError : undefined}>
      {invalidColumns && <small id={columnsError}>1~128의 정수를 입력하세요.</small>}
    </DecimalStepField>
    <DecimalStepField label="원본 행" min={1} max={128} increment={1} inputStep={1} value={rows} onChange={setRows}
      invalid={invalidRows} description={invalidRows ? rowsError : undefined}>
      {invalidRows && <small id={rowsError}>1~128의 정수를 입력하세요.</small>}
    </DecimalStepField>
    </div>
    <ActionButton variant="primary" type="submit" reasons={[!size && "원본 이미지가 열리면 나눌 수 있습니다.",(invalidColumns || invalidRows) && "원본 열과 행을 확인하세요.",invalidGrid && "최대 128프레임이며 각 셀은 최소 1픽셀이어야 합니다."]}>
      {invalidGrid || invalidColumns || invalidRows ? "프레임" : Number(columns)*Number(rows)+"개 프레임으로"} {grid ? "다시 나누기" : "나누기"}
    </ActionButton>
    {error && <p role="alert">{error}</p>}</fieldset></form>
    {pending && <GridReplaceConfirmation dimensions={pending.key} returnFocus={changeTrigger.current} descriptionId={confirmId} onConfirm={()=>{setGrid(pending);setPending(null);}} onCancel={()=>setPending(null)}/>}
    {grid && !detail.metadataSha256 && detail.source!==sheetSourceId.baseline && <p>투명 시트는 발밑을 앵커로, 첫 프레임 실루엣 상단을 머리 기준으로 추정합니다. 무기·장식·그림자가 있으면 직접 조정하세요. 빈 셀과 불투명 셀은 하단 중앙을 사용합니다.</p>}
    {grid && <FrameEditor key={grid.key+"/"+grid.revision} frames={grid.frames} initialColumns={grid.columns} image={detail.image} original={grid.original} onSaved={onSaved}/>}</>;
}

function Sheet({path,selectedSheetTitle,source,focusFrom,region,onPublished}){
  const [waiting,setWaiting]=useState(false);
  const [saved,setSaved]=useState(null);
  const [detail,setDetail]=useState(null),[error,setError]=useState("");
  const [revision,retry]=useState(0);
  const retryButton=useRef(null);
  useEffect(()=>{
    if(focusFrom && (document.activeElement===focusFrom || document.activeElement===document.body)){
      region.current?.focus({preventScroll:true});
      region.current?.scrollIntoView({block:"start"});
    }
  },[]);
  useEffect(()=>{
    let active=true,timedOut=false;
    const controller=new AbortController();
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setError("");
    setWaiting(false);
    const load=()=>managementCommand(managementServiceIds.characterAnimation,managementCommandIds.sheetImage,{path:saved?.path ?? path,source},{signal:controller.signal});
    untilAborted(readSavedSheet(load,saved,controller.signal,undefined,{onWait:()=>setWaiting(true)}),controller.signal).then(record=>{
      if(record?.path!==(saved?.path ?? path) || typeof record.image!=="string" || !record.image)throw new Error("선택한 시트 원본을 확인할 수 없습니다.");
      if(active){setDetail({...record,source});if(saved)onPublished(saved,source,record,path);}
    }).catch(problem=>{if(active)setError(timedOut ? "시트 조회 시간이 초과됐습니다." : requestErrorMessage(problem));}).finally(()=>clearTimeout(timeout));
    return ()=>{active=false;clearTimeout(timeout);controller.abort();};
  },[path,source,saved,revision,onPublished]);
  return <section ref={region} tabIndex={-1} className="ui-focus-target" aria-label="원본 시트" aria-busy={!detail && !error}>{saved && <p role="status">{detail?"저장 확인 완료":error?"저장 확인 필요":"저장 요청 접수 · 원본 확인 중"} · {saved.path}</p>}
    {saved && <div className="ui-action-row"><JobIdentifier compact label="갱신 기록 ID" id={saved.id}/></div>}
    {error?<div><p role="alert">{error}</p><button ref={retryButton} type="button" onClick={()=>{if(document.activeElement===retryButton.current)region.current?.focus();retry(value=>value+1);}}>원본 시트 다시 불러오기</button></div>:detail?<SheetView selectedSheetTitle={selectedSheetTitle} path={path} detail={detail} onSaved={record=>{
      setDetail(null);setSaved(record);
    }}/>:<p role="status">{waiting?"원장 반영 대기 중 · 자동으로 다시 조회합니다.":"원본 시트를 불러오는 중…"}</p>}</section>;
}

function AutoCrop({image,size,onApply,originalFrameCount,hasFrameEditor,initialCropPadding=30}){
  const [padding,setPadding]=useState(initialCropPadding),[busy,setBusy]=useState(false);
  const [candidate,setCandidate]=useState(null),[error,setError]=useState("");
  const [replacePending,setReplacePending]=useState(false);
  const request=useRef(null),detectButton=useRef(null),paddingErrorId=useId(),busyId=useId();
  const replaceCropTrigger=useRef(null),replaceCropDescriptionId=useId();
  function applyCropCandidate(event){
    const cropActionOrigin=event.currentTarget;
    try{onApply(confirmCropCandidate(candidate,image,padding),cropActionOrigin);}
    catch(problem){
      setError(requestErrorMessage(problem));
      if(document.activeElement===cropActionOrigin)requestAnimationFrame(()=>restoreLostFocus(document,visibleFocusTarget(detectButton.current)));
    }finally{setReplacePending(false);setCandidate(null);}
  }
  const invalidPadding=String(padding).trim()==="" || !Number.isInteger(Number(padding)) || Number(padding)<0 || Number(padding)>500;
  useEffect(()=>()=>request.current?.abort(),[]);
  async function detect(event){
    event.preventDefault();if(request.current || !size || invalidPadding)return;
    const restoreFocus=document.activeElement===detectButton.current;
    const controller=new AbortController();request.current=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setBusy(true);setCandidate(null);setError("");
    try{
      const result=await untilAborted(managementCommand(managementServiceIds.characterAnimation,managementCommandIds.sheetAuto,{image,padding:Number(padding)},{signal:controller.signal}),controller.signal);
      if(!controller.signal.aborted)setCandidate(cropCandidate(image,Number(padding),result,size));
    }catch(problem){if(!controller.signal.aborted || timedOut)setError(timedOut ? "크롭 후보 검출 시간이 초과됐습니다. 다시 시도하세요." : requestErrorMessage(problem));}
    finally{clearTimeout(timeout);if(request.current===controller)request.current=null;if(!controller.signal.aborted || timedOut){setBusy(false);if(restoreFocus)requestAnimationFrame(()=>{if(document.activeElement===document.body && detectButton.current?.isConnected && !detectButton.current.disabled)detectButton.current.focus();});}}
  }
  return <GeneratorSectionCard title="자동 크롭" summary={invalidPadding && "입력 확인 필요"}><form onSubmit={detect}><fieldset className="ui-control-panel" disabled={busy || replacePending} aria-describedby={busy?busyId:replacePending?replaceCropDescriptionId:undefined}><legend className="generator-visually-hidden">자동 크롭 입력</legend>
    <div className="ui-action-row ui-field-row"><DecimalStepField label="상하좌우 최소 여백 (px)" min={0} max={500} unit="px" increment={1} inputStep={1}
      invalid={invalidPadding} description={invalidPadding ? paddingErrorId : undefined} value={padding}
      onChange={value=>{setPadding(value);setCandidate(null);setError("");}}>
      {invalidPadding && <small id={paddingErrorId}>0~500의 정수를 입력하세요.</small>}
    </DecimalStepField></div>
    <ActionButton variant="primary" type="submit" buttonRef={detectButton} reasons={[!size && "원본 이미지가 열리면 크롭 후보를 검출할 수 있습니다.",invalidPadding && "최소 여백을 확인하세요."]}>크롭 후보 찾기</ActionButton></fieldset></form>
    {busy && <p id={busyId} role="status">크롭 후보를 검출하고 있습니다.</p>}
    {error && <p role="alert">{error}</p>}
    {candidate && <><svg viewBox={`0 0 ${size.width} ${size.height}`} style={{width:"100%",maxWidth:size.width}} aria-label="크롭 후보 영역">
      <image href={"data:image/png;base64,"+image} width={size.width} height={size.height}/>
      {candidate.result.frames.map(({x,y,width,height},i)=><g key={i}><rect x={x} y={y} width={width} height={height} fill="none" stroke="red" strokeWidth="2"/>
        <text x={Math.max(0,x)+3} y={Math.max(0,y)+14} fill="red">{i+1}</text></g>)}</svg>
      <p>{candidate.result.frames.length}개 후보 · 적용해도 원본 파일은 바뀌지 않습니다.</p>
      {originalFrameCount>0 && candidate.result.frames.length!==originalFrameCount && <p>등록 원본은 {originalFrameCount}프레임입니다. 후보 {candidate.result.frames.length}개를 적용하면 새 시트로 내보낼 수 있습니다. 원본을 갱신하려면 기존 프레임 수를 유지하세요.</p>}
      <div className="ui-action-row"><button type="button" disabled={replacePending} aria-describedby={replacePending ? replaceCropDescriptionId : undefined} onClick={event=>{
        if(hasFrameEditor){replaceCropTrigger.current=event.currentTarget;setReplacePending(true);}
        else applyCropCandidate(event);
      }}>{hasFrameEditor ? "크롭 교체 검토" : "검출한 프레임 사용"}</button>
      <button type="button" disabled={replacePending} aria-describedby={replacePending ? replaceCropDescriptionId : undefined} onClick={event=>{const focused=document.activeElement===event.currentTarget;setCandidate(null);if(focused)requestAnimationFrame(()=>{if(document.activeElement===document.body && detectButton.current?.isConnected && !detectButton.current.disabled)detectButton.current.focus();});}}>후보 닫기</button></div>
      {replacePending && <SpriteChangeConfirmation label="자동 크롭 교체 확인" confirmLabel="편집 버리고 크롭 적용"
        returnFocus={replaceCropTrigger.current} descriptionId={replaceCropDescriptionId}
        onConfirm={applyCropCandidate} onCancel={()=>setReplacePending(false)}>
        후보 {candidate.result.frames.length}개로 교체하면 저장하지 않은 프레임 편집이 사라집니다. 원본 파일은 바뀌지 않습니다.
      </SpriteChangeConfirmation>}</>}
  </GeneratorSectionCard>;
}

function SheetView({path,selectedSheetTitle,detail,onSaved}){
  const sheetImage=useRef(null);
  const [size,setSize]=useState(null),[imageError,setImageError]=useState(false);
  const [detected,setDetected]=useState(null),[revision,setRevision]=useState(0);
  const [hasGridFrames,setHasGridFrames]=useState(false);
  const editorRegion=useRef(null);
  const frames=detected?.frames || detail.animation?.frames;
  const isMonsterAttackSheet=path.startsWith("assets/sprites/monsters/attack-v1/");
  function apply(result,origin){
    const restore=document.activeElement===origin;
    const next=result.frames.map(({x,y,width,height,anchorX,anchorY})=>({rect:{x,y,width,height},anchor:{x:anchorX,y:anchorY}}));
    setDetected({frames:next,columns:result.columns,bounds:result.sourceFrames});setRevision(n=>n+1);
    if(restore)requestAnimationFrame(()=>{if(editorRegion.current?.isConnected && (document.activeElement===document.body || document.activeElement===origin))editorRegion.current.focus();});
  }
  return <section className="sprite-sheet-view">
    <div><h2>{selectedSheetTitle || sheetTitle(path)}</h2>{path.includes("/") && <p className="sprite-source-path">{path}</p>}</div>
    <div className="ui-control-panel">
    <GeneratorSectionCard title="원본 시트 이미지" summary={imageError ? "불러오기 실패" : size ? `${size.width} × ${size.height} px`+(detail.layout ? ` · ${detail.layout.columns}열 × ${detail.layout.rows}행` : "") : "불러오는 중…"}>
      <img ref={sheetImage} src={"data:image/png;base64,"+detail.image} onLoad={e=>{setImageError(false);setSize({width:e.target.naturalWidth,height:e.target.naturalHeight});}} onError={()=>{setSize(null);setImageError(true);}} alt="원본 스프라이트 시트" style={{display:"block",maxWidth:"100%",height:"auto"}}/>
    </GeneratorSectionCard>
    {imageError && <p role="alert">원본 이미지를 표시할 수 없습니다. 파일을 확인하거나 다른 시트를 선택하세요.</p>}
    {isMonsterAttackSheet && <p>공격은 4열 × 2행, 6fps의 8프레임입니다. 5번째 프레임이 타격 자세입니다. 실루엣 둘레에 4px를 남기고 공통 앵커 미리보기에서 지상형의 발밑, 비행형의 몸통 아래 기준선을 맞추세요.</p>}
    <AutoCrop image={detail.image} size={size} onApply={apply} hasFrameEditor={hasGridFrames || Boolean(frames?.length)} originalFrameCount={detail.animation?.frames?.length} initialCropPadding={isMonsterAttackSheet?4:30}/>
    </div>
    <section ref={editorRegion} tabIndex={-1} className="ui-focus-target" aria-label="프레임 편집">{frames?.length>0?<FrameEditor key={revision} frames={frames} image={detail.image} initialColumns={detected?.columns ?? detail.layout?.columns ?? (isMonsterAttackSheet ? 4 : packedSpriteColumnCount(frames))} bounds={detected?.bounds} original={detail} onSaved={onSaved}/>:<GridEditor sheetImage={sheetImage} detail={detail} size={size} onSaved={onSaved} onGridCreated={()=>setHasGridFrames(true)}/>}</section>
  </section>;
}

async function readLocalSheet(file){
  if(file.size>64_000_000)throw new Error("PNG 시트는 64MB 이하여야 합니다.");
  const header=new Uint8Array(await file.slice(0,24).arrayBuffer());
  if(header.length!==24 || ![137,80,78,71,13,10,26,10].every((v,i)=>header[i]===v)){
    throw new Error("PNG 시트를 선택하세요.");
  }
  const view=new DataView(header.buffer),width=view.getUint32(16),height=view.getUint32(20);
  if(!width || !height || width*height>50_331_648)throw new Error("50,331,648픽셀 이하의 PNG가 필요합니다.");
  const bitmap=await createImageBitmap(file);
  bitmap.close();
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve({image:reader.result.split(",")[1],path:file.name});
    reader.onerror=()=>reject(new Error("PNG 시트를 읽을 수 없습니다."));
    reader.readAsDataURL(file);
  });
}

export function LocalSheetReplaceConfirmation({name,busy,onConfirm,onCancel,returnFocus,descriptionId}){
  return <SpriteChangeConfirmation label="로컬 시트 교체 확인" busy={busy} onConfirm={onConfirm} onCancel={onCancel} returnFocus={returnFocus} descriptionId={descriptionId} confirmLabel="편집 버리고 파일 열기">{name} 파일로 교체하면 현재 프레임 편집 내용이 사라집니다.</SpriteChangeConfirmation>;
}

function LocalSheet(){
  const busyId=useId(),confirmId=useId();
  const [file,setFile]=useState(null),[detail,setDetail]=useState(null);
  const [busy,setBusy]=useState(false),[error,setError]=useState(""),[revision,setRevision]=useState(0);
  const [pending,setPending]=useState(null);
  const changeTrigger=useRef(null),loadRequest=useRef(null),restoreLoadFocus=useRef(false),loadErrorRef=useRef(null),loadButtonRef=useRef(null);
  useEffect(()=>()=>{const request=loadRequest.current;loadRequest.current=null;request?.abort();},[]);
  useEffect(()=>{if(busy || !restoreLoadFocus.current)return;restoreLoadFocus.current=false;const frame=requestAnimationFrame(()=>restoreLostFocus(document,visibleFocusTarget(error ? loadErrorRef.current : loadButtonRef.current)));return ()=>cancelAnimationFrame(frame);},[busy,error,revision]);
  async function load(target=file,focused=false){
    if(loadRequest.current)return;
    const controller=new AbortController();let timedOut=false;loadRequest.current=controller;restoreLoadFocus.current=focused;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setBusy(true);setError("");
    try{
      const result=await untilAborted(readLocalSheet(target),controller.signal);
      if(loadRequest.current===controller){setDetail(result);setRevision(n=>n+1);setPending(null);}
    }catch(problem){if(loadRequest.current===controller && (!controller.signal.aborted || timedOut))setError(timedOut ? "로컬 시트 확인 시간이 초과됐습니다. 다시 시도하세요." : problem?.message ? requestErrorMessage(problem) : "PNG 시트를 읽을 수 없습니다. 다시 시도하세요.");}
    finally{clearTimeout(timeout);if(loadRequest.current===controller){loadRequest.current=null;setBusy(false);}}
  }
  return <GeneratorSectionCard className="sprite-local-sheet" title="로컬 PNG 편집" summary={error && "파일 오류"}>
    <fieldset className="ui-control-panel" disabled={busy || !!pending} aria-describedby={busy?busyId:pending?confirmId:undefined}><legend className="generator-visually-hidden">로컬 시트 파일</legend><label>시트 PNG<input type="file" accept="image/png" onChange={e=>{
      setFile(e.target.files[0] || null);setError("");
    }}/></label>
    <ActionButton buttonRef={loadButtonRef} type="button" reasons={[!file && "열려면 PNG 시트 파일을 선택하세요."]} onClick={event=>{if(detail){changeTrigger.current=document.activeElement;setPending(file);}else load(file,document.activeElement===event.currentTarget);}}>{busy ? "시트 확인 중…" : detail?"PNG 교체 검토":"선택한 PNG 열기"}</ActionButton></fieldset>
    {busy && <p id={busyId} role="status">로컬 시트 파일을 확인하고 있습니다.</p>}
    {pending && <LocalSheetReplaceConfirmation name={pending.name} busy={busy} returnFocus={changeTrigger.current} descriptionId={confirmId} onConfirm={event=>load(pending,document.activeElement===event.currentTarget)} onCancel={()=>{setPending(null);setError("");}}/>}
    {error && <p ref={loadErrorRef} tabIndex={-1} role="alert">{error}{detail && " 기존 편집 내용은 유지됩니다."}</p>}
    {detail && <SheetView key={revision} path={detail.path} detail={detail}/>}
  </GeneratorSectionCard>;
}

export function SheetSourceChangeConfirmation({change,onConfirm,onCancel,returnFocus,descriptionId}){
  const label=change.path;
  return <SpriteChangeConfirmation scrollIntoView label="편집 원본 변경 확인" onConfirm={onConfirm} onCancel={onCancel} returnFocus={returnFocus} descriptionId={descriptionId} confirmLabel="편집 버리고 시트 열기">{label} · 계속하면 저장하지 않은 프레임 편집 내용이 사라집니다.</SpriteChangeConfirmation>;
}

export default function SpriteSheetEditor(){
  const [publishedSheet,setPublishedSheet]=useState(null);
  usePageTitle("스프라이트 시트 편집기");
  const [link]=useState(()=>linkedSpriteSheet(location.search));
  const [category,setCategory]=useState(()=>sheetCategory(link.path,link.source));
  const source=sheetSource(category);
  const [query,setQuery]=useState(link.animation || "");
  const [pageSize,setPageSize]=useState(10);
  const [request,setRequest]=useState(()=>link.animation ? {category:sheetCategoryId.character,query:link.animation,linked:true}
    : link.path || link.error ? null : {category,query:""});
  const [items,setItems]=useState(null),[selection,select]=useState(link.path ? {path:link.path,source:link.source} : null);
  const [searchRevision,setSearchRevision]=useState(0);
  const handlePublished=React.useCallback((saved,savedSource,record,oldPath)=>{
    if(savedSource===sheetSourceId.baseline && oldPath!==record.path)select({path:record.path,source:savedSource});
    setItems(rows=>refreshSheetHash(rows?.map(item=>item.sheetSource===savedSource && item.path===oldPath ? {...item,path:record.path} : item) ?? rows,savedSource,record));
    if(savedSource===sheetSourceId.assets)setPublishedSheet(saved);
  },[]);
  const selectedSheetItem=items?.find(item=>item.path===selection?.path && item.sheetSource===selection?.source);
  const selectedSheetTitle=selection && (selectedSheetItem?.displayLabel || sheetTitle(selection.path,selectedSheetItem?.label));
  const selected=selection?.source===source ? selection.path : "";
  const [error,setError]=useState(link.error || ""),[searchBusy,setSearchBusy]=useState(Boolean(request));
  const [linkNotice,setLinkNotice]=useState("");
  const [pendingChange,setPendingChange]=useState(null),[resultsOpen,setResultsOpen]=useState(true);
  const changeDescriptionId=useId(),searchStatusId=useId();
  const changeTrigger=useRef(null),searchRef=useRef(null),selectionFocus=useRef(null),sheetRegion=useRef(null);
  useEffect(()=>{
    if(!request)return;
    let active=true,timedOut=false;
    const controller=new AbortController();
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setSearchBusy(true);
    untilAborted(managementCommand(managementServiceIds.characterAnimation,managementCommandIds.sheetSearch,{source:sheetSource(request.category),query:request.query},{signal:controller.signal}),controller.signal).then(result=>{
      if(!active)return;
      if(!Array.isArray(result?.items) || result.items.some(item=>!item || typeof item.path!=="string" || !item.path || typeof item.label!=="string"))throw new Error("스프라이트 검색 결과 형식을 확인할 수 없습니다.");
      const resultSource=sheetSource(request.category);
      const candidates=resultSource===sheetSourceId.assets ? preferRegisteredMonsterIdle(result.items) : result.items;
      const match=request.linked && findLinkedSprite(candidates,request.query);
      const candidate=request.linked && (match || candidates[0]?.path);
      const resultCategory=candidate ? sheetCategory(candidate,resultSource) : request.category;
      const results=candidates.filter(item=>sheetCategory(item.path,resultSource)===resultCategory);
      if(resultCategory===sheetCategoryId.monster || resultCategory===sheetCategoryId.monsterBattle)results.sort((a,b)=>Number(b.path.includes("/registered/"))-Number(a.path.includes("/registered/")));
      setItems(results.map(item=>({...item,sheetSource:resultSource})));
      setSearchRevision(value=>value+1);
      if(request.linked){
        setCategory(resultCategory);
        if(match){select({path:match,source:resultSource});setResultsOpen(false);}
        else setLinkNotice(result.items.length ? "동작 ID에 연결된 시트를 하나로 확인할 수 없습니다. 검색 결과에서 원본을 선택하세요." : "동작 ID에 연결된 시트가 없습니다. 검색어를 바꾸고 원본 검색을 눌러 주세요.");
      }
    }).catch(problem=>{if(active)setError(timedOut ? "스프라이트 검색 시간이 초과됐습니다." : requestErrorMessage(problem));}).finally(()=>{clearTimeout(timeout);if(active)setSearchBusy(false);});
    return ()=>{active=false;clearTimeout(timeout);controller.abort();};
  },[request]);
  function returnToSheet(){
    setResultsOpen(false);
    const target=sheetRegion.current;
    target?.focus({preventScroll:true});
    requestAnimationFrame(()=>{
      if(target?.isConnected && document.activeElement===target)target.scrollIntoView({block:"start"});
    });
  }
  function applyChange(change){
    if(change.kind===sheetChange.select){
      setLinkNotice("");
      if(change.path===selected){
        returnToSheet();
        return;
      }
      selectionFocus.current=document.activeElement;select({path:change.path,source});setResultsOpen(false);return;
    }
    if(change.reset){setQuery("");searchRef.current?.focus();}
    setResultsOpen(true);if(change.category!==category)setItems(null);setCategory(change.category);setSearchBusy(true);setError("");setLinkNotice("");setRequest({category:change.category,query:change.query});
  }
  function requestChange(change){
    if(change.kind===sheetChange.select && selection && change.path!==selected){
      changeTrigger.current=document.activeElement;
      setPendingChange({...change,resultsOpen});
      setResultsOpen(false);
    }else applyChange(change);
  }
  function search(nextCategory){
    requestChange({kind:sheetChange.search,category:nextCategory,query});
  }
  return <article className="generator-page-common sprite-editor-page">
    <header className="generator-page-header">
      <nav aria-label="도구 탐색"><ConversationLink/> <a href="/management/frame/sprite-palette-tool/" target="_blank" rel="noopener noreferrer">팔레트 · 배경 제거 (새 탭)</a></nav>
      <div className="generator-page-identity"><h1>스프라이트 시트 편집기</h1>
        <p>시트를 선택해 크롭과 앵커를 편집하고, 원본을 갱신하거나 파일로 내보내세요.</p>
      </div>
    </header>
    <GeneratorChangelog generator="sprite-sheet-editor" card title="생성기 변경이력"/>
    <GeneratorUsage generator="sprite-sheet-editor" title="사용설명서"/>
    <MonsterBattlePlayer publishedSheet={publishedSheet}/>
    <MotionLab publishedSheet={publishedSheet}/>
    <LocalSheet/>
    <section className="sprite-browser" aria-label="원본 선택">
    <h2>원본 선택</h2>
    <form className="sprite-search" aria-busy={searchBusy} onSubmit={event=>{event.preventDefault();search(category);}}>
      <GalleryToolbar
        filter={<label>검색 원본<select value={category} disabled={!!pendingChange} aria-describedby={pendingChange?changeDescriptionId:undefined} onChange={event=>search(event.target.value)}>
          {Object.entries(sheetCategoryNames).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>}
        search={<label>스프라이트 검색<input type="search" ref={searchRef} value={query} placeholder="이름 또는 경로" disabled={!!pendingChange} aria-describedby={pendingChange?changeDescriptionId:undefined} onChange={event=>setQuery(event.target.value)}/></label>}
        actions={<>
          <GalleryIconButton type="submit" icon={SEARCH_ICON} label="원본 검색" disabled={!!pendingChange} aria-describedby={pendingChange?changeDescriptionId:searchBusy?searchStatusId:undefined}/>
          {(query || request?.query) && <GalleryIconButton icon="clear" label="검색 초기화" disabled={!!pendingChange} aria-describedby={pendingChange?changeDescriptionId:undefined}
            onClick={()=>requestChange({kind:sheetChange.search,category,query:"",reset:true})}/>}
        </>}
        pageSize={<label>페이지 크기<select value={pageSize} disabled={!!pendingChange} onChange={event=>setPageSize(Number(event.target.value))}>
          {[10,20,40].map(size=><option key={size} value={size}>{size}개</option>)}</select></label>}/>
    </form>
    {selection && !pendingChange && <div className="ui-action-row">
      <button type="button" onClick={returnToSheet}>편집으로 돌아가기</button>
      <span className="sprite-source-path">편집 중 · {selectedSheetTitle} · {selection.path}</span>
    </div>}
    {request && query!==request.query && <p role="status">검색어가 변경되었습니다. {items?.length === 0 ? "이전 검색 조건에 일치하는 시트가 없었습니다." : items?.length ? "아래 결과는 이전 검색 조건입니다." : "표시된 검색 결과가 없습니다."} 원본 검색을 눌러 적용하세요.</p>}
    {linkNotice && <p role="status">{linkNotice}</p>}
    {error && <div role="alert"><p>{error}</p>{request && <button type="button" disabled={!!pendingChange} aria-describedby={pendingChange?changeDescriptionId:undefined} onClick={event=>{if(document.activeElement===event.currentTarget)searchRef.current?.focus();setSearchBusy(true);setError("");setRequest({...request});}}>이전 조건으로 다시 검색</button>}</div>}
    {searchBusy && <p id={searchStatusId} role="status">스프라이트 검색 중…{items && (items.length ? " 이전 검색 결과를 표시합니다." : " 이전 검색 결과는 없습니다.")}</p>}
    {error && items && <p role="status">{items.length ? "이전 검색 결과를 표시합니다. 검색 결과를 다시 확인하세요." : "이전 검색 결과가 없습니다. 검색을 다시 시도하세요."}</p>}
    {!searchBusy && !error && !linkNotice && items?.length === 0 && query===request?.query && <p role="status">‘{sheetCategoryNames[category]}’에 일치하는 시트가 없습니다. 검색 원본이나 검색어를 바꿔 보세요.</p>}
    {items?.length > 0 && <GeneratorSectionCard title="검색 결과" open={resultsOpen} onOpenChange={setResultsOpen}
      summary={!resultsOpen && `${items.length}개 시트${items.some(item=>item.path===selected) ? " · 원본 선택됨" : ""}`}>
      <CardGallery key={JSON.stringify([category,request?.query,pageSize])} label="스프라이트 시트" showDetail pageSize={pageSize} showSearch={false} searchFocusRef={searchRef}
        items={items.map(item=>({...item,id:item.path,description:frameSizeLabel(item.frameSizes),label:item.displayLabel || sheetTitle(item.path,item.label)}))}
        renderLabel={(item,blocked)=><EditableLabel value={item.label} custom={!!item.displayLabel} disabled={blocked}
          onSave={async label=>{
            const result=await managementCommand(managementServiceIds.characterAnimation,managementCommandIds.sheetLabel,{
              source,path:item.path,sha256:item.sha256,previous:item.displayLabel || "",label
            });
            if(typeof result?.displayLabel!=="string")throw new Error("라벨 변경 결과를 확인할 수 없습니다.");
            setItems(rows=>rows?.map(row=>row.path===item.path ? {...row,displayLabel:result.displayLabel} : row) ?? null);
          }}/> } selected={selected}
        imageUrl={item=>sheetThumbnailUrl(source,item,searchRevision)}
        disabled={!!pendingChange || searchBusy} disabledReason={pendingChange ? "원본 변경을 확인하세요." : "검색 결과를 불러오는 중입니다."}
        onSelect={path=>requestChange({kind:sheetChange.select,path})}/>
    </GeneratorSectionCard>}
    {pendingChange && <SheetSourceChangeConfirmation change={pendingChange} returnFocus={changeTrigger.current} descriptionId={changeDescriptionId} onConfirm={()=>{const change=pendingChange;setPendingChange(null);applyChange(change);}} onCancel={()=>{setResultsOpen(pendingChange.resultsOpen);setPendingChange(null);}}/>}
    </section>
    {selection && <Sheet selectedSheetTitle={selectedSheetTitle} onPublished={handlePublished} key={selection.source+":"+selection.path} path={selection.path} source={selection.source} focusFrom={selectionFocus.current} region={sheetRegion}/>}
  </article>;
}
