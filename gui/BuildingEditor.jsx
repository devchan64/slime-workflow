import { buildingPreviewStatus } from './buildingPreviewStatus.mjs';
import {BUILDING_COMMAND_PREFIX, managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import {BUILDING_GRADIENT_DEFAULTS} from "./ui/map/vendor/field-renderer/field-renderer.mjs";
import React,{useEffect,useId,useRef,useState} from "react";
import BuildingImageReplacement from "./BuildingImageReplacement.jsx";
import BuildingReviewCandidate from "./BuildingReviewCandidate.jsx";
import ConversationLink from "./ConversationLink.jsx";
import {drawBuildingPreview} from "./drawBuildingPreview.js";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";
import ActionButton from "./ActionButton.jsx";
import {restoreLostFocus} from "./restoreLostFocus.mjs";
import RecoverableImage from "./RecoverableImage.jsx";
import {readLocalImageBase64} from "./readLocalImage.mjs";
import {imageRetryUrl} from "./imageRetryUrl.mjs";
import {DecimalStepField} from "./RatioField.jsx";
import ResultTable from "./ResultTable.jsx";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import CardGallery from "./CardGallery.jsx";

export {requestErrorMessage as buildingCatalogError};

const WARD_TOWER_TEXTURE = "ward-tower-v1";
const REGISTER_BUILDING = "register";
const RETIRE_BUILDING = "retire";
const buildingField = Object.freeze({
  anchorX: "anchorX",
  anchorY: "anchorY",
  displayWidthAdjustment: "displayWidthAdjustment",
  displayHeightAdjustment: "displayHeightAdjustment",
  shadowOffsetColumn: "shadowOffsetColumn",
  shadowOffsetRow: "shadowOffsetRow",
  shadowScaleX: "shadowScaleX",
  shadowScaleY: "shadowScaleY",
  shadowGradientStart: "shadowGradientStart",
  shadowOpacity: "shadowOpacity",
  shadowLength: "shadowLength",
  shadowShape: "shadowShape",
});
const sizeAdjustments = [buildingField.displayWidthAdjustment, buildingField.displayHeightAdjustment];

const SHADOW_OFFSET_PREFIX = "shadowOffset";
const SHADOW_SCALE_PREFIX = "shadowScale";

function fieldUnit(key, step) {
  if (step === 1) return "px";
  if (key.startsWith(SHADOW_OFFSET_PREFIX)) return "타일";
  if (key.startsWith(SHADOW_SCALE_PREFIX) || key === buildingField.shadowGradientStart) return "배";
  return "";
}

const fields=[
  [buildingField.anchorX,"앵커 X",0,16,0.01],[buildingField.anchorY,"앵커 Y",0,16,0.01],
  [buildingField.displayWidthAdjustment,"가로 크기 보정 (px)",-2048,2048,1],
  [buildingField.displayHeightAdjustment,"세로 크기 보정 (px)",-2048,2048,1],
  [buildingField.shadowOffsetColumn,"그림자 열 이동",-4,4,0.1],[buildingField.shadowOffsetRow,"그림자 행 이동",-4,4,0.1],
  [buildingField.shadowScaleX,"그림자 열 배율",0.1,4,0.1],[buildingField.shadowScaleY,"그림자 행 배율",0.1,4,0.1],
  [buildingField.shadowGradientStart,"그림자 시작 배율",0,1.5,0.01],[buildingField.shadowOpacity,"그림자 최대 농도 (0~1)",0,1,0.01],
  [buildingField.shadowLength,"그림자 길이 (px)",0,256,1],
];

const anchorKeys=[buildingField.anchorX,buildingField.anchorY];
const roundedAnchor=value=>Math.round((Number(value)+Number.EPSILON)*100)/100;
const excessAnchorPrecision=value=>Number(value)!==Number(Number(value).toFixed(2));

function savedProperty(key,value,expected){
  const n=Number(value);
  return anchorKeys.includes(key) && n===roundedAnchor(expected[key]) ? expected[key] : n;
}

const propertyLabels={...Object.fromEntries(fields.map(([key,label])=>[key,label])),shadowOffsetColumn:"그림자 열 이동 (타일)",shadowOffsetRow:"그림자 행 이동 (타일)",shadowShape:"그림자 형태"};
function displayProperty(key,value){
  if(key===buildingField.shadowShape)return {circle:"원형",rectangle:"사각형"}[value] ?? value;
  return value==null || value==="" ? "미입력" : String(value);
}
function propertyChanges(original,values){
  return Object.entries(propertyLabels).filter(([key])=>buildingPropertiesChanged({[key]:original[key]},values))
    .map(([key,label])=>[label,displayProperty(key,original[key]),displayProperty(key,values[key])]);
}

function BuildingSaveCheck({request,onDismiss}){
  const [message,setMessage]=useState(""),[checking,setChecking]=useState(false),[differences,setDifferences]=useState([]);
  const pending=useRef(null);
  useEffect(()=>()=>{pending.current?.abort();pending.current=null;},[]);
  async function check(){
    if(pending.current)return;
    const controller=new AbortController();
    pending.current=controller;
    const timer=setTimeout(()=>controller.abort(),30000);
    setChecking(true);setMessage("");setDifferences([]);
    try{
      const catalog=await managementCommand(managementServiceIds.mapAssets,managementCommandIds.buildingList,{},{signal:controller.signal});
      if(pending.current!==controller)return;
      if(!validBuildingCatalog(catalog))throw new Error("건물 목록 응답을 확인할 수 없습니다.");
      const building=catalog.assets.find(asset=>asset.texture===request.texture);
      if(!building)throw new Error("현재 목록에 해당 건물이 없습니다.");
      const actual={displayWidthAdjustment:0,displayHeightAdjustment:0,shadowShape:"circle",shadowOffsetColumn:0,shadowOffsetRow:0,shadowScaleX:1,shadowScaleY:1,...BUILDING_GRADIENT_DEFAULTS,...building.properties};
      const rows=propertyChanges(request.properties,actual);
      setDifferences(rows);
      const matches=rows.length===0;
      setMessage(matches ? "현재 저장된 속성이 요청값과 일치합니다." : "현재 저장된 속성이 요청값과 다릅니다.");
    }catch(problem){if(pending.current===controller)setMessage(controller.signal.aborted ? "조회 시간이 초과됐습니다. 다시 확인하세요." : requestErrorMessage(problem));}
    finally{clearTimeout(timer);if(pending.current===controller){pending.current=null;setChecking(false);}}
  }
  return <section><p>{request.texture} · 표시 속성 저장 결과 미확인</p>
    <div className="ui-action-row"><button type="button" disabled={checking} onClick={check}>저장된 속성과 비교</button>
    <button type="button" onClick={onDismiss}>{request.texture} 확인 안내 닫기</button></div>
    <p role="status">{checking ? "현재 저장된 속성을 확인하고 있습니다." : message}</p>
    {differences.length>0 && <ResultTable table={{title:"저장 요청과 현재 속성",columns:["항목","요청값","현재 저장값"],rows:differences}}/>}</section>;
}

export function buildingImageUrl(building, generation){
  const buildingImagePath="/management/assistant/building-image/"+encodeURIComponent(building.texture);
  // 이전 게이트웨이에서도 ID만 사용하던 캐시와 분리한다.
  return buildingImagePath+(building.imageSha256 ? "?sha256="+encodeURIComponent(building.imageSha256) : "?generation="+generation);
}

export function validBuildingCatalog(result){
  if(!Number.isInteger(result?.generation) || result.generation<0 || !Array.isArray(result.assets))return false;
  const ids=new Set();
  return result.assets.every(row=>{
    if(!row || typeof row.texture!=="string" || !row.texture || ids.has(row.texture) || !Number.isFinite(row.width) || row.width<=0 || !Number.isFinite(row.height) || row.height<=0 || !row.properties || typeof row.properties!=="object" || Array.isArray(row.properties) || !Array.isArray(row.maps))return false;
    ids.add(row.texture);
    if(!Number.isFinite(row.properties.anchorX) || !Number.isFinite(row.properties.anchorY) || fields.some(([key])=>row.properties[key]!=null && !Number.isFinite(row.properties[key])) || (row.properties.shadowShape!=null && !["circle","rectangle"].includes(row.properties.shadowShape)))return false;
    return row.maps.every(map=>map && typeof map.map==="string" && typeof map.name==="string" && typeof map.facing==="string" && Number.isInteger(map.width) && map.width>0 && Number.isInteger(map.height) && map.height>0 && Number.isFinite(map.contentWidth) && map.contentWidth>0 && map.contentWidth<=1);
  });
}

export function validBuildingChange(result,texture,generation,action,properties){
  return Boolean(result && result.saved===true && result.asset===texture && Number.isSafeInteger(result.generation) && result.generation>generation &&
    (action ? result.action===action : result.properties && Object.entries(properties).every(([key,value])=>result.properties[key]===value)));
}

export function invalidBuildingSizeFields(building,properties){
  const invalid={width:null,height:null};
  for(const usage of building.maps){
    const width=usage.tower?building.width*112/207:(usage.width+usage.height)*40*1.04/usage.contentWidth;
    if(invalid.width===null && width+Number(properties.displayWidthAdjustment)<=0)invalid.width=usage.map;
    if(invalid.height===null && width*building.height/building.width+Number(properties.displayHeightAdjustment)<=0)invalid.height=usage.map;
  }
  return invalid;
}

export function buildingPropertiesChanged(original,values){
  return Object.entries(original).some(([key,value])=>{
    const current=values[key];
    if(typeof value!=="number")return current!==value;
    return current==null || String(current).trim()==="" || !Number.isFinite(Number(current)) || Number(current)!==value;
  });
}

export function BuildingProperties({building,generation,busy,disabledReason,setBusy,onSaved,onDirtyChange,onSaveUncertain,editTarget,placement=0,onPlacementChange}){
  const expected={displayWidthAdjustment:0,displayHeightAdjustment:0,...building.properties};
  const original={shadowShape:"circle",shadowOffsetColumn:0,shadowOffsetRow:0,shadowScaleX:1,shadowScaleY:1,...BUILDING_GRADIENT_DEFAULTS,...expected,anchorX:roundedAnchor(expected.anchorX),anchorY:roundedAnchor(expected.anchorY)};
  const [values,edit]=useState(original),[error,setError]=useState("");
  const sizeErrorId=useId(),fieldErrorId=useId(),disabledHelp=useId();
  function fieldMinimum(key, minimum) {
    if (building.texture === WARD_TOWER_TEXTURE && sizeAdjustments.includes(key)) return -138;
    return minimum;
  }
  const fieldIssues=Object.fromEntries(fields.map(([key,,min,max,step])=>{const raw=values[key],n=Number(raw);return [key,raw==null || String(raw).trim()==="" || !Number.isFinite(n) || n<fieldMinimum(key,min) || n>max || (step===1 && !Number.isInteger(n)) || (anchorKeys.includes(key) && excessAnchorPrecision(n))];}));
  const invalidSizes=invalidBuildingSizeFields(building,{displayWidthAdjustment:Number(values.displayWidthAdjustment),displayHeightAdjustment:Number(values.displayHeightAdjustment)});
  const widthSizeError=!fieldIssues.displayWidthAdjustment && invalidSizes.width!==null ? invalidSizes.width+"에서 표시 너비가 0 이하입니다." : "";
  const heightSizeError=!fieldIssues.displayHeightAdjustment && invalidSizes.height!==null ? invalidSizes.height+"에서 표시 높이가 0 이하입니다." : "";
  const sizeError=widthSizeError || heightSizeError;
  const [tileOverlay,setTileOverlay]=useState(true);
  const [previewStatus,setPreviewStatus]=useState(buildingPreviewStatus.loading),[previewRevision,retryPreview]=useState(0);
  const canvas=useRef(null),previewRetryButton=useRef(null),previewInvalid=useRef(null),restorePreviewFocus=useRef(false),firstField=useRef(null),restoreCancelFocus=useRef(false),saving=useRef(null),saveButton=useRef(null),saveErrorRef=useRef(null),restoreSaveFocus=useRef(false);
  useEffect(()=>()=>{const request=saving.current;saving.current=null;request?.abort();},[]);
  useEffect(()=>{if(!busy && error && restoreSaveFocus.current){restoreSaveFocus.current=false;restoreLostFocus(document,saveErrorRef.current);}},[busy,error]);
  useEffect(()=>{
    const url=buildingImageUrl(building,generation);
    if(Object.values(fieldIssues).some(Boolean) || sizeError){
      canvas.current.getContext("2d").clearRect(0,0,canvas.current.width,canvas.current.height);setPreviewStatus(buildingPreviewStatus.invalid);return;
    }
    return drawBuildingPreview(canvas.current,previewRevision ? imageRetryUrl(url,previewRevision) : url,building.maps[placement],{...values,anchorX:savedProperty(buildingField.anchorX,values.anchorX,expected),anchorY:savedProperty(buildingField.anchorY,values.anchorY,expected)},setPreviewStatus,{showTileOverlay:tileOverlay});
  },[building,generation,placement,values,previewRevision,tileOverlay]);
  useEffect(()=>{
    if(previewStatus===buildingPreviewStatus.loading || !restorePreviewFocus.current)return;
    restorePreviewFocus.current=false;
    restoreLostFocus(document,(previewStatus===buildingPreviewStatus.imageError ? previewRetryButton : previewStatus===buildingPreviewStatus.invalid ? previewInvalid : canvas).current);
  },[previewStatus]);
  const changed=buildingPropertiesChanged(original,values);
  useEffect(()=>{onDirtyChange(changed);},[changed,onDirtyChange]);
  useEffect(()=>{
    if(changed || !restoreCancelFocus.current)return;
    restoreCancelFocus.current=false;
    restoreLostFocus(document,firstField.current);
  },[changed]);
  function rememberField(event){
    if(!editTarget)return;
    const target=event.target;
    const field=target.matches("input,select") ? target : target.closest(".number-control")?.querySelector("input");
    if(field)editTarget.current=field;
  }
  async function save(event){
    event.preventDefault();
    if(!changed || busy || saving.current || Object.values(fieldIssues).some(Boolean) || sizeError)return;
    const properties={shadowShape:values.shadowShape};
    for(const [key] of fields)properties[key]=savedProperty(key,values[key],expected);
    restoreSaveFocus.current=document.activeElement===saveButton.current;
    const controller=new AbortController();saving.current=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setBusy(true);setError("");
    try{
      const result=await untilAborted(managementCommand(managementServiceIds.mapAssets,managementCommandIds.buildingSave,{texture:building.texture,generation,expected,properties},{signal:controller.signal}),controller.signal);
      if(saving.current!==controller)return;
      if(!validBuildingChange(result,building.texture,generation,null,properties))throw new Error("저장 응답의 대상이나 속성을 확인할 수 없습니다.");
      onSaved(building.texture);
    }catch(problem){if(saving.current===controller && (!controller.signal.aborted || timedOut)){setError("저장 결과를 확인하지 못했습니다. ‘저장된 속성과 비교’를 눌러 실제 속성을 확인하세요. · "+(timedOut ? "응답 시간이 초과됐습니다." : requestErrorMessage(problem)));onSaveUncertain?.(building.texture,properties);}}
    finally{clearTimeout(timeout);if(saving.current===controller){saving.current=null;setBusy(false);}}
  }
  return <form className="building-properties-form" onSubmit={save}>{busy && disabledReason && <p id={disabledHelp}>{disabledReason}</p>}<fieldset disabled={busy} aria-describedby={busy && disabledReason ? disabledHelp : undefined}><legend>건물 표시 속성</legend>
    {building.maps.length>0 && <label>미리보기 맵 배치<select value={placement} onChange={e=>onPlacementChange(Number(e.target.value))}>
      {building.maps.map((item,i)=><option key={i} value={i}>{item.map} · {item.name} · {item.width}×{item.height} · {item.facing}</option>)}</select></label>}
    {building.maps.length>0 && <label><input type="checkbox" checked={tileOverlay} onChange={event=>setTileOverlay(event.target.checked)}/> 바닥 타일 격자 오버레이</label>}
    <div className="building-edit-layout">
    <div className="building-preview-panel">
    <canvas ref={canvas} tabIndex={-1} width="480" height="360" aria-label="건물 타일 배치 미리보기" style={{maxWidth:"100%",height:"auto"}}/>
    {previewStatus===buildingPreviewStatus.loading && <p role="status">건물 미리보기를 불러오는 중입니다.</p>}
    {previewStatus===buildingPreviewStatus.invalid && <p ref={previewInvalid} tabIndex={-1} role="status">입력값과 표시 크기를 확인하면 미리보기를 볼 수 있습니다.</p>}
    {previewStatus===buildingPreviewStatus.imageError && <p role="alert">건물 이미지를 불러오지 못했습니다. <button ref={previewRetryButton} type="button" onClick={()=>{restorePreviewFocus.current=document.activeElement===previewRetryButton.current;retryPreview(value=>value+1);}}>미리보기 다시 불러오기</button></p>}
    {previewStatus===buildingPreviewStatus.ready && <p>{!building.maps.length ? "등록된 맵 배치가 없어 원본 이미지를 표시합니다." : tileOverlay ? "노란 윤곽은 점유 타일, 빨간 십자는 앵커, 점선은 주변 타일입니다." : "바닥 타일 격자가 꺼져 있습니다. 빨간 십자는 앵커입니다."}</p>}
    </div>
    <div className="ui-option-grid building-property-blocks" onFocusCapture={rememberField} onClickCapture={rememberField}>{fields.map(([key,label,min,max,step])=>{
      const minimum=fieldMinimum(key,min);
      const sizeError=key===buildingField.displayWidthAdjustment ? widthSizeError : key===buildingField.displayHeightAdjustment ? heightSizeError : "";
      const invalid=Boolean(fieldIssues[key] || sizeError);
      const description=[fieldIssues[key] && `${fieldErrorId}-${key}`,sizeError && `${sizeErrorId}-${key}`].filter(Boolean).join(" ") || undefined;
      const onChange=value=>edit({...values,[key]:value});
      const message=fieldIssues[key] && <small id={`${fieldErrorId}-${key}`}>{anchorKeys.includes(key) && excessAnchorPrecision(values[key]) ? "소수점 이하 두 자리까지 입력하세요." : `${minimum}~${max}${step===1 ? "의 정수" : " 사이"}로 입력하세요.`}</small>;
      const precision=step===1 ? 0 : anchorKeys.includes(key) ? 2 : undefined;
      return <DecimalStepField key={key} label={label} value={values[key]} onChange={onChange}
        decimalPlaces={precision} inputStep={precision===undefined ? "any" : step} inputRef={key===buildingField.anchorX ? firstField : undefined} min={minimum} max={max} increment={step}
        unit={fieldUnit(key, step)}
        invalid={invalid} description={description}>{message}</DecimalStepField>;
    })}
    <label>그림자 형태<select value={values.shadowShape} onChange={e=>edit({...values,shadowShape:e.target.value})}>
      <option value="circle">원형</option><option value="rectangle">사각형</option></select></label></div>
    </div>
    {widthSizeError && <p id={`${sizeErrorId}-displayWidthAdjustment`} role="alert">{widthSizeError}</p>}
    {heightSizeError && <p id={`${sizeErrorId}-displayHeightAdjustment`} role="alert">{heightSizeError}</p>}
    <p className="building-shadow-help">시작 배율까지 최대 농도를 유지하고, 지정한 길이만큼 상하좌우로 번집니다.</p>
    <div className="building-edit-actions">
      <div className="building-control-row" role="group" aria-label="층별 그림자 길이 추천">
        <span>층별 권장 길이</span>
        <button type="button" onClick={()=>edit({...values,shadowLength:30})}>1층 · 30px</button>
        <button type="button" onClick={()=>edit({...values,shadowLength:40})}>2층 · 40px</button>
      </div>
      <div className="building-control-row">
      <button type="button" onClick={()=>edit({...values,...BUILDING_GRADIENT_DEFAULTS})}>그라데이션 초기화</button>
      <button type="button" onClick={()=>edit({...values,displayWidthAdjustment:0,displayHeightAdjustment:0})}>크기 보정 초기화</button>
      {changed && <button type="button" onClick={event=>{restoreCancelFocus.current=document.activeElement===event.currentTarget;edit(original);}}>편집 취소</button>}
      </div>
      {changed && <><p>{building.maps.length ? `이 에셋의 표시 속성을 사용하는 배치 ${building.maps.length}곳에 변경이 적용됩니다.` : "등록된 맵 배치가 없는 에셋의 표시 속성을 저장합니다."}</p><ResultTable table={{title:"저장할 표시 속성",summary:building.texture,columns:["항목","기존 값","편집값"],rows:propertyChanges(original,values)}}/></>}
      <ActionButton variant="primary" type="submit" buttonRef={saveButton} reasons={[!changed && "변경한 속성이 없습니다.",Object.values(fieldIssues).some(Boolean) && "범위를 벗어난 속성을 수정하세요.",sizeError && "표시 크기 보정을 수정하세요."]}>표시 속성 저장</ActionButton>
      {error && <p ref={saveErrorRef} tabIndex={-1} role="alert">{error}</p>}
    </div>
  </fieldset></form>;
}

export async function buildingCommand(action, payload, {signal, onDispatch} = {}) {
  const buildingCommandName = BUILDING_COMMAND_PREFIX + action;
  const serializedBuildingRequest = new TextEncoder().encode(JSON.stringify(payload));
  const buildingRequestController = new AbortController();
  const abortBuildingRequest = () => buildingRequestController.abort();
  if (signal?.aborted) abortBuildingRequest();
  else signal?.addEventListener("abort", abortBuildingRequest, {once: true});

  let requestTimedOut = false;
  let requestWasDispatched = false;
  const buildingRequestTimer = setTimeout(() => {
    requestTimedOut = true;
    abortBuildingRequest();
  }, 30000);

  try {
    const requestAbortSignal = buildingRequestController.signal;
    const buildingRequestDigest = await untilAborted(crypto.subtle.digest("SHA-256", serializedBuildingRequest), requestAbortSignal);
    if (requestAbortSignal.aborted) throw new DOMException("건물 요청이 중단됐습니다.", "AbortError");
    const requestDigestHex = Array.from(new Uint8Array(buildingRequestDigest), digestByteValue =>
      digestByteValue.toString(16).padStart(2, "0")).join("");
    const requestId = buildingCommandName + "-" + requestDigestHex;

    // 전송 이후의 시간 초과는 서버가 요청을 접수했을 수 있어 즉시 재시도하지 않는다.
    requestWasDispatched = true;
    onDispatch?.();
    return await untilAborted(managementCommand(managementServiceIds.mapAssets, buildingCommandName,
      {...payload, requestId}, {signal: requestAbortSignal}), requestAbortSignal);
  } catch (buildingRequestError) {
    if (!requestTimedOut) throw buildingRequestError;
    throw new Error(requestWasDispatched ? "건물 요청 응답 시간이 초과됐습니다." : "건물 요청 준비 시간이 초과됐습니다. 다시 시도하세요.");
  } finally {
    clearTimeout(buildingRequestTimer);
    signal?.removeEventListener("abort", abortBuildingRequest);
  }
}

export function BuildingRegistration({generation,busy,disabledReason,setBusy,onRegistered}){
  const [error,setError]=useState(""),[fileError,setFileError]=useState("");
  const [anchors,setAnchors]=useState({x:"0.5",y:"1"});
  const invalidAnchor=value=>value.trim()==="" || !Number.isFinite(Number(value)) || Number(value)<0 || Number(value)>16 || excessAnchorPrecision(value);
  const anchorErrorId=useId(),hasAnchorError=Object.values(anchors).some(invalidAnchor);
  const idHelp=useId(),imageHelp=useId(),fileErrorId=useId(),disabledHelp=useId(),submitting=useRef(false),prepareRequest=useRef(null);
  const submitButton=useRef(null),errorRef=useRef(null),restoreSubmitFocus=useRef(false);
  useEffect(()=>()=>{prepareRequest.current?.abort();},[]);
  useEffect(()=>{if(!busy && error && restoreSubmitFocus.current){restoreSubmitFocus.current=false;restoreLostFocus(document,errorRef.current);}},[busy,error]);
  async function submit(event){
    event.preventDefault();
    const form=event.currentTarget,fields=new FormData(form),file=fields.get("image");
    if(busy || submitting.current || hasAnchorError)return;
    if(!file?.size || file.size>16*1024*1024){setFileError("16MiB 이하의 PNG를 선택하세요.");return;}
    submitting.current=true;
    restoreSubmitFocus.current=document.activeElement===submitButton.current;
    const controller=new AbortController();prepareRequest.current=controller;
    let requested=false;
    setBusy(true);setError("");setFileError("");
    try{
      const imageBase64=await readLocalImageBase64(file,{signal:controller.signal});
      const texture=fields.get("texture").trim();
      const result=await buildingCommand(REGISTER_BUILDING,{texture,generation,imageBase64,properties:{anchorX:Number(fields.get("x")),anchorY:Number(fields.get("y"))}},{signal:controller.signal,onDispatch:()=>{requested=true;}});
      if(!validBuildingChange(result,texture,generation,REGISTER_BUILDING))throw new Error("등록 응답의 대상을 확인할 수 없습니다.");
      onRegistered(texture);
    }catch(problem){if(problem?.name!=="AbortError")setError((requested ? "등록 결과를 확인하지 못했습니다. 다시 등록하기 전에 건물 목록에서 처리 여부를 확인하세요. · " : "")+requestErrorMessage(problem));}
    finally{if(prepareRequest.current===controller)prepareRequest.current=null;submitting.current=false;setBusy(false);}
  }
  const summary=hasAnchorError ? "입력 확인 필요" : error || fileError ? "등록 확인 필요" : submitting.current && busy ? "등록 처리 중" : "";
  return <GeneratorSectionCard title="건물 등록" summary={summary} onOpenChange={open=>{if(!open)restoreSubmitFocus.current=false;}}>{busy && disabledReason && <p id={disabledHelp}>{disabledReason}</p>}<form className="building-registration-form" onSubmit={submit}><fieldset disabled={busy} aria-describedby={busy && disabledReason ? disabledHelp : undefined}>
    <label>건물 ID<input name="texture" required pattern="town-[a-z0-9\x2d]+-v[1-9][0-9]*" placeholder="town-iseulon-house-v1" aria-describedby={idHelp}/></label>
    <small id={idHelp}>town-으로 시작하고 -v1처럼 양의 버전 번호로 끝나는 영문 소문자·숫자·하이픈 ID를 입력하세요.</small>
    <label>투명 PNG<input name="image" required type="file" accept="image/png" aria-invalid={fileError ? true : undefined} aria-describedby={[imageHelp,fileError ? fileErrorId : null].filter(Boolean).join(" ")} onChange={()=>setFileError("")}/></label>
    <small id={imageHelp}>투명 PNG · 최대 16MiB</small>
    {fileError && <p id={fileErrorId} role="alert">{fileError}</p>}
    <div className="ui-option-grid building-property-blocks">{[["x","앵커 X"],["y","앵커 Y"]].map(([name,label])=>{
      const invalid=invalidAnchor(anchors[name]);
      return <DecimalStepField key={name} name={name} label={label} min={0} max={16} increment={0.01} inputStep={0.01} decimalPlaces={2}
        value={anchors[name]} onChange={value=>setAnchors(previous=>({...previous,[name]:value}))}
        invalid={invalid} description={invalid ? anchorErrorId+name : undefined}>
        {invalid && <small id={anchorErrorId+name}>0~16 범위에서 소수점 이하 두 자리까지 입력하세요.</small>}
      </DecimalStepField>;
    })}
    </div>
    <button ref={submitButton} type="submit">건물 등록</button>{error && <p ref={errorRef} tabIndex={-1} role="alert">{error}</p>}
  </fieldset></form></GeneratorSectionCard>;
}

export function BuildingAssetList({assets,selected,disabled,disabledReason,onSelect,generation,revealSelection}){
  const items=assets.map(asset=>{
    const names=[...new Set((asset.maps || []).map(usage=>usage.name).filter(Boolean))];
    const buildingMapNames=[...new Set((asset.maps || []).map(usage=>usage.map).filter(Boolean))].join(", ");
    const buildingDisplayName=names[0] || asset.texture;
    return {id:asset.texture,imageSrc:buildingImageUrl(asset,generation),label:buildingDisplayName,names,description:buildingMapNames,
      detailActionLabel:buildingMapNames ? [buildingDisplayName,buildingMapNames,asset.texture].join(" · ") : undefined};
  });
  function searchItems(items,query){
    const term=query.trim().toLocaleLowerCase();
    if(!term)return items;
    return items.flatMap(item=>{
      const names=item.names.filter(name=>name.toLocaleLowerCase().includes(term));
      if(!names.length && !item.description.toLocaleLowerCase().includes(term) && !item.id.toLocaleLowerCase().includes(term))return [];
      const aliases=names.filter(name=>name!==item.label);
      const matchedName=names.find(name=>name.toLocaleLowerCase()===term) || names[0];
      return [{...item,matchedName,description:[item.description,...aliases].filter(Boolean).join(" · ")}];
    });
  }
  return <CardGallery items={items} selected={selected} onSelect={onSelect} imageUrl={item=>item.imageSrc} searchItems={searchItems} label="건물" assetSearchMode showDetail pageSize={10} pageSizeOptions={[10,20,40]} placeholder="건물 이름 또는 ID 검색" disabled={disabled} disabledReason={disabledReason} revealSelection={revealSelection}/>;
}

export default function BuildingEditor(){
  const busyId=useId(),dirtyId=useId(),loadingId=useId();
  const [catalog,setCatalog]=useState(null),[selected,setSelected]=useState("");
  const [revealSelection,setRevealSelection]=useState("");
  const registeredSelection=useRef("");
  const [error,setError]=useState(""),[revision,reload]=useState(0);
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const [uncertainSaves,setUncertainSaves]=useState([]);
  const [uncertainRetirements,setUncertainRetirements]=useState([]);
  const [dirty,setDirty]=useState(false);
  const [loading,setLoading]=useState(true),[checkedAt,setCheckedAt]=useState(null),[catalogVersion,setCatalogVersion]=useState(0);
  const reloadButton=useRef(null),listHeading=useRef(null),catalogError=useRef(null),restoreCatalogFocus=useRef(false),retiring=useRef(null),retireButton=useRef(null),restoreRetireFocus=useRef(false);
  const editTarget=useRef(null),detailHeading=useRef(null),selectedCard=useRef(null),focusDetail=useRef(false);
  const [previewIndex,setPreviewIndex]=useState(0);
  const [detailOpen,setDetailOpen]=useState(false);
  function focusBuildingDetail(){
    detailHeading.current?.focus({preventScroll:true});
    detailHeading.current?.scrollIntoView({block:"start"});
  }
  function openBuilding(id,event,item){
    const asset=catalog.assets.find(row=>row.texture===id);
    setPreviewIndex(Math.max(0,asset.maps.findIndex(usage=>usage.name===item.matchedName)));
    selectedCard.current=event.currentTarget;
    if(selected===id && detailOpen)focusBuildingDetail();
    else {focusDetail.current=true;setSelected(id);setDetailOpen(true);}
  }
  useEffect(()=>{
    if(focusDetail.current){focusDetail.current=false;focusBuildingDetail();}
  },[selected,detailOpen]);
  useEffect(()=>{document.title="건물 에셋 관리";},[]);
  useEffect(()=>()=>{const request=retiring.current;retiring.current=null;request?.abort();},[]);
  useEffect(()=>{if(!busy && error && restoreRetireFocus.current){restoreRetireFocus.current=false;restoreLostFocus(document,catalogError.current);}},[busy,error]);
  function renderSaveCheck(item){
    return <BuildingSaveCheck key={item.texture+"/"+item.sequence} request={item} onDismiss={event=>dismissUncertainty(event,setUncertainSaves,item)}/>;
  }
  function dismissUncertainty(event,setItems,id){
    if(document.activeElement===event.currentTarget)listHeading.current?.focus();
    setItems(items=>items.filter(item=>item!==id));
  }
  function refreshCatalog(restore=false){restoreCatalogFocus.current=restore;setLoading(true);reload(value=>value+1);}
  useEffect(()=>{
    if(loading || !restoreCatalogFocus.current)return;
    restoreCatalogFocus.current=false;
    restoreLostFocus(document,(error ? catalogError : listHeading).current);
  },[loading,error,catalog]);
  useEffect(()=>{
    let active=true,timedOut=false;
    const controller=new AbortController();
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setLoading(true);setError("");
    untilAborted(managementCommand(managementServiceIds.mapAssets,managementCommandIds.buildingList,{},{signal:controller.signal}),controller.signal).then(result=>{
      if(!validBuildingCatalog(result))throw new Error("건물 목록 응답을 확인할 수 없습니다.");
      if(active){
        setPreviewIndex(0);setCatalog(result);setCatalogVersion(value=>value+1);setCheckedAt(new Date());
        if(registeredSelection.current){if(result.assets.some(item=>item.texture===registeredSelection.current))setRevealSelection(registeredSelection.current);registeredSelection.current="";}
      }
    }).catch(problem=>{if(active)setError(timedOut ? "건물 목록 조회 시간이 초과됐습니다. 다시 읽어 주세요." : requestErrorMessage(problem));}).finally(()=>{clearTimeout(timeout);if(active)setLoading(false);});
    return ()=>{active=false;clearTimeout(timeout);controller.abort();};
  },[revision]);
  const unavailable=loading || Boolean(error);
  const building=catalog?.assets.find(item=>item.texture===selected);
  async function retire(){
    if(busy || retiring.current || dirty || unavailable || !building || building.texture===WARD_TOWER_TEXTURE || building.maps.length)return;
    const wasFocused=document.activeElement===retireButton.current;
    if(!window.confirm(building.texture+"을 건물 목록과 공용 속성에서 삭제할까요? 이미지 원본과 등록 이력은 보존됩니다."))return;
    restoreRetireFocus.current=wasFocused;
    const controller=new AbortController();retiring.current=controller;
    setBusy(true);setError("");
    try{
      const result=await buildingCommand(RETIRE_BUILDING,{texture:building.texture,generation:catalog.generation},{signal:controller.signal});
      if(retiring.current!==controller)return;
      if(!validBuildingChange(result,building.texture,catalog.generation,RETIRE_BUILDING))throw new Error("삭제 응답의 대상을 확인할 수 없습니다.");
      restoreRetireFocus.current=false;setNotice(building.texture+" 삭제 완료");refreshCatalog(document.activeElement===document.body);
    }catch(problem){if(retiring.current===controller && !controller.signal.aborted){setUncertainRetirements(items=>items.includes(building.texture) ? items : [...items,building.texture]);setError("삭제 결과를 확인하지 못했습니다. 다시 요청하기 전에 건물 목록을 다시 읽어 확인하세요. · "+requestErrorMessage(problem));}}
    finally{if(retiring.current===controller){retiring.current=null;setBusy(false);}}
  }
  const selectedImageUrl=building && buildingImageUrl(building,catalog.generation);
  return <article className="building-editor-page"><ConversationLink/><h1>건물 에셋 관리</h1><BuildingReviewCandidate/>
    <div className="ui-action-row"><h2 ref={listHeading} tabIndex={-1}>건물 목록</h2>
    <button ref={reloadButton} type="button" disabled={busy || dirty || loading} aria-describedby={[busy && busyId,dirty && dirtyId,loading && loadingId].filter(Boolean).join(" ") || undefined} onClick={()=>refreshCatalog(document.activeElement===reloadButton.current)}>{loading ? "건물 목록 조회 중…" : "건물 목록 다시 읽기"}</button></div>
    {busy && <p id={busyId} role="status">건물 요청을 처리하고 있습니다.</p>}
    {dirty && <div><p id={dirtyId} role="status">저장하지 않은 건물 속성이 있습니다. 저장하거나 편집을 취소한 뒤 목록을 다시 읽거나 다른 건물을 선택하세요.</p>
      <button type="button" disabled={busy || unavailable} onClick={()=>{
        const field=editTarget.current;
        if(field?.isConnected)field.focus();
        else detailHeading.current?.focus();
      }}>편집으로 돌아가기</button></div>}
    {notice && <p role="status">{notice}</p>}
    {uncertainSaves.filter(item=>item.texture!==building?.texture).map(renderSaveCheck)}
    {uncertainRetirements.map(id=><div key={id}><p role="status">{id} 삭제 결과를 확인하지 못했습니다. 목록을 다시 읽고 해당 건물의 삭제 여부를 확인하세요.</p><button type="button" onClick={event=>dismissUncertainty(event,setUncertainRetirements,id)}>{id} 삭제 확인 안내 닫기</button></div>)}
    {checkedAt && <p>마지막 조회 성공 · {checkedAt.toLocaleString("ko-KR")}</p>}
    {error && <p ref={catalogError} tabIndex={-1} role="alert">{error}{catalog && (catalog.assets.length ? " 아래는 마지막 조회 결과이며, 다시 확인하기 전에는 변경할 수 없습니다." : " 마지막 조회에서 등록된 건물이 없었습니다. 다시 확인하기 전에는 변경할 수 없습니다.")}</p>}
    {loading && <p id={loadingId} role="status">{catalog ? (catalog.assets.length ? "목록 조회 중입니다. 아래는 마지막 조회 결과입니다." : "목록 조회 중입니다. 마지막 조회에서 등록된 건물이 없었습니다.") : "건물 목록을 읽고 있습니다."}</p>}
    {catalog ? <><p>건물 {catalog.assets.length}종 · DB 세대 {catalog.generation}</p>
      <BuildingRegistration generation={catalog.generation} busy={busy || dirty || unavailable} disabledReason={busy ? "건물 요청이 끝날 때까지 기다리세요." : dirty ? "변경한 건물 속성을 저장하거나 편집을 취소하세요." : loading ? "건물 목록 확인이 끝날 때까지 기다리세요." : error ? "건물 목록을 다시 확인한 뒤 등록하세요." : ""} setBusy={setBusy} onRegistered={id=>{
        setNotice(id+" 등록 완료");setSelected(id);setDetailOpen(true);registeredSelection.current=id;refreshCatalog(document.activeElement===document.body);
      }}/>
      {!catalog.assets.length && !unavailable && <p>등록된 건물이 없습니다.</p>}
      {selected && !building && <p role="status">선택한 건물을 현재 목록에서 찾지 못했습니다. 다른 건물을 선택하세요.</p>}
      <BuildingAssetList assets={catalog.assets} selected={selected} disabled={busy || dirty || loading} disabledReason={busy ? "건물 요청이 끝날 때까지 기다리세요." : dirty ? "변경한 건물 속성을 저장하거나 편집을 취소하세요." : loading ? "건물 목록 확인이 끝날 때까지 기다리세요." : ""} onSelect={openBuilding} generation={catalog.generation} revealSelection={revealSelection}/>
    </> : null}
    {building && detailOpen && <section className="building-detail"><div className="ui-action-row"><h2 id="building-detail-title" ref={detailHeading} tabIndex={-1}>{building.maps[previewIndex]?.name || building.texture}</h2>
      <button type="button" onClick={()=>{
        const card=selectedCard.current;
        if(card?.isConnected && !card.disabled && card.getAttribute("aria-pressed")==="true")card.focus();
        else listHeading.current?.focus();
        if(!dirty && !busy)setDetailOpen(false);
      }}>건물 목록으로</button></div>
      <GeneratorSectionCard key={"original:"+selected} title="원본 이미지" summary={building.width+"×"+building.height+" px"}>
        <RecoverableImage key={selected+":"+catalogVersion} src={selectedImageUrl} name={selected}/>
      </GeneratorSectionCard>
      <p>{building.texture} · 앵커 X {roundedAnchor(building.properties.anchorX)} · Y {roundedAnchor(building.properties.anchorY)}</p>
      {building.texture!==WARD_TOWER_TEXTURE && <BuildingImageReplacement key={"replace:"+selected+":"+catalogVersion}
        building={building} generation={catalog.generation} selectedImageUrl={selectedImageUrl} setBusy={setBusy}
        disabledReason={busy ? "건물 요청이 끝날 때까지 기다리세요." : dirty ? "표시 속성을 저장하거나 편집을 취소하세요." :
          unavailable || !building.imageSha256 ? "건물 목록을 다시 읽어 원본을 확인하세요." : ""}
        onReplaced={replacementResult=>{
          setNotice(selected+" 이미지 교체 완료 · 백업 ID "+replacementResult.backupId);
          refreshCatalog(document.activeElement===document.body);
        }}/>}
      <BuildingProperties key={building.texture+"/"+catalogVersion} building={building} generation={catalog.generation} busy={busy || unavailable} disabledReason={busy ? "건물 요청이 끝날 때까지 기다리세요." : loading ? "건물 목록 확인이 끝날 때까지 기다리세요." : error ? "건물 목록을 다시 확인한 뒤 속성을 편집하세요." : ""} setBusy={setBusy} onDirtyChange={setDirty} editTarget={editTarget} placement={previewIndex} onPlacementChange={setPreviewIndex}
        onSaveUncertain={(texture,properties)=>setUncertainSaves(items=>[...items.filter(item=>item.texture!==texture),{texture,properties,sequence:(items.find(item=>item.texture===texture)?.sequence ?? 0)+1}])}
        onSaved={id=>{setDirty(false);setNotice(id+" 표시 속성을 저장했습니다.");refreshCatalog(document.activeElement===document.body);}}/>
      {uncertainSaves.filter(item=>item.texture===building.texture).map(renderSaveCheck)}
      <GeneratorSectionCard key={"maps:"+selected} title="사용 맵" summary={`배치 ${building.maps.length}곳`}>
        <CardGallery label="사용 맵 배치" external={{emptyMessage:"사용 맵 없음"}}
          items={building.maps.map((usage,index)=>({id:`${usage.map} · 배치 ${index+1}`,label:usage.name,description:`${usage.width}×${usage.height} · ${usage.facing}`,index}))}
          selected={building.maps[previewIndex] && `${building.maps[previewIndex].map} · 배치 ${previewIndex+1}`}
          imageUrl={()=>selectedImageUrl} onSelect={(_id,_event,item)=>setPreviewIndex(item.index)}/>
      </GeneratorSectionCard>
      <ActionButton buttonRef={retireButton} reasons={[
        busy && "건물 요청이 끝날 때까지 기다리세요.",
        dirty && "저장하지 않은 건물 속성을 저장하거나 편집을 취소하세요.",
        loading && "건물 목록 확인이 끝날 때까지 기다리세요.",
        error && "건물 목록을 다시 확인한 후 삭제할 수 있습니다.",
        building.texture===WARD_TOWER_TEXTURE && "보호된 건물은 삭제할 수 없습니다.",
        building.maps.length>0 && "사용 중인 맵의 건물 배치를 먼저 제거하세요."
      ]} onClick={retire}>선택 건물 삭제</ActionButton>
    </section>}
  </article>;
}
