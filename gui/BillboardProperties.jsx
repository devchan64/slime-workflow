import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import {BILLBOARD_GRADIENT_DEFAULTS} from "./ui/map/vendor/field-renderer/field-renderer.mjs";
import {
  anchorFields, billboardShapeLabels, billboardEditValue, billboardField, billboardNumberInput, footprintFields, gradientFields,
  offsetFields, scaleFields, shadowScaleMinimum, isTileAnchorMode, isNumericBillboardField,
} from "./billboardNumberInput.mjs";
import BillboardHistory from "./BillboardHistory.jsx";
import BillboardGroundPreview from "./BillboardGroundPreview.jsx";
import {DecimalStepField} from "./RatioField.jsx";
import ActionButton from "./ActionButton.jsx";
import BillboardCrop from "./BillboardCrop.jsx";
import React,{useEffect,useId,useRef,useState} from "react";
import {managementCommand,untilAborted} from "./managementCommand.js";
import {billboardPreviewError, requestErrorMessage} from "./requestError.mjs";
import ResultTable from "./ResultTable.jsx";
import {billboardSaveNotice, isCompletedBillboardReceipt, receiptLabel} from "./billboardSaveNotice.mjs";

export const billboardPropertyLabels={anchorX:"앵커 X",anchorY:"앵커 Y",displayHeight:"표시 높이",billboardPlacementAnchor:"배치 기준",groundFootprintColumns:"점유 열",groundFootprintRows:"점유 행",
  shadowShape:"그림자 형태",shadowOffsetColumn:"그림자 열 이동",shadowOffsetRow:"그림자 행 이동",shadowScaleX:"그림자 가로 배율",shadowScaleY:"그림자 세로 배율",
  shadowGradientStart:"그림자 시작 배율",shadowLengthRatio:"그림자 길이",shadowOpacity:"그림자 최대 농도",
  billboardBlocksMovement:"통행 차단"};
const labels=billboardPropertyLabels;
const SHADOW_PREFIX = "shadow";
export function invalidDisplayHeight(value){return value!=="" && (!Number.isFinite(Number(value)) || Number(value)<0.005 || Number(value)>1024);}
export function invalidFootprint(value){return value!=="" && (!Number.isInteger(Number(value)) || Number(value)<1 || Number(value)>8);}
export function invalidShadowOffset(value){return value!=="" && (!Number.isFinite(Number(value)) || Number(value)<-4 || Number(value)>4);}
export {shadowScaleMinimum};
export function invalidShadowScale(value,key,version){return value!=="" && (!Number.isFinite(Number(value)) || Number(value)<shadowScaleMinimum(key,version) || Number(value)>4);}
export function invalidBillboardAnchor(value,automatic){return value!=="" && (!Number.isFinite(Number(value)) || Number(value)<(automatic ? -16 : 0) || Number(value)>(automatic ? 16 : 1));}
export {billboardPreviewError};

export function validBillboardReview(result,texture){
  const object=value=>value && typeof value==="object" && !Array.isArray(value);
  return Boolean(result && typeof result.token==="string" && result.token && /^[a-f0-9]{64}$/.test(result.review_sha256 || "") && Array.isArray(result.changes) && result.changes.length===1 && result.changes[0]?.texture===texture && object(result.changes[0].before) && object(result.changes[0].after) && Array.isArray(result.maps) && result.maps.every(map=>typeof map==="string") && Array.isArray(result.map_warnings) && result.map_warnings.every(warning=>warning && typeof warning.map==="string" && typeof warning.message==="string") && typeof result.note==="string");
}

export function BillboardMapReview({preview}){
  return <div className="billboard-map-review"><ResultTable table={{
    title:"빌보드 배치 참조",
    columns:["맵 경로","배치 검토 결과"],
    rows:preview.maps.map(path=>{
      const warnings=preview.map_warnings.filter(warning=>warning.map===path);
      return [path,warnings.length ? warnings.map(warning=>warning.message).join(" ") : "배치 경고 없음"];
    }),
    emptyMessage:"이 빌보드를 참조하는 맵이 없습니다."
  }}/></div>;
}

function formatBillboardProperty(property, value) {
  if (property === billboardField.shadowShape) return billboardShapeLabels[value] ?? "기존 둥근 사각형";
  return String(value ?? "");
}

export function BillboardShapeField({value, onChange}) {
  return <label>그림자 형태
    <select value={value ?? ""} onChange={event => onChange(event.target.value)}>
      {value == null && <option value="" disabled>기존 둥근 사각형</option>}
      {Object.entries(billboardShapeLabels).map(([shape, label]) => <option key={shape} value={shape}>{label}</option>)}
    </select>
  </label>;
}

export function BillboardReviewSummary({result}){
  const change=result.changes[0];
  return <><p>에셋: {change.texture}</p><ResultTable table={{title:"속성 변경",summary:result.note,columns:["속성","기존","변경 후"],
    rows:Object.entries(change.after).filter(([key,value])=>value!==change.before[key])
      .map(([key,value])=>[labels[key] || key,formatBillboardProperty(key,change.before[key]),formatBillboardProperty(key,value)])}}/>
    <BillboardMapReview preview={result}/>
  </>;
}

export function BillboardNumericField({property,tileAnchor,shadowVersion,label,value,required,error,onChange}){
  const limits=billboardNumberInput(property,{tileAnchor,shadowVersion});
  if(limits.min!==undefined){
    const isFootprintField=limits.step===1;
    const increment=Object.hasOwn(BILLBOARD_GRADIENT_DEFAULTS,property) ? 0.01 : property.startsWith(SHADOW_PREFIX) ? 0.05 : property===billboardField.displayHeight || isFootprintField ? 1 : 0.01;
    const unit=isFootprintField ? "칸" : property===billboardField.displayHeight ? "px" : offsetFields.includes(property) ? "타일" : scaleFields.includes(property) || property===billboardField.shadowGradientStart || property===billboardField.shadowLengthRatio ? "배" : "";
    return <DecimalStepField label={label} value={value ?? ""} min={limits.min} max={limits.max}
      inputStep={limits.step} decimalPlaces={isFootprintField ? 0 : undefined} increment={increment} unit={unit} required={Boolean(required)} onChange={onChange}
      invalid={Boolean(error)} description={error?.[0]}>
      {error && <span id={error[0]}>{error[1]}</span>}
    </DecimalStepField>;
  }
  return <div><label>{label}<input type="number" {...limits} required={required} aria-invalid={error ? true : undefined} aria-describedby={error?.[0]} value={value ?? ""} onChange={event=>onChange(event.target.value)}/></label>{error && <span id={error[0]}>{error[1]}</span>}</div>;
}

export default function BillboardProperties({texture,detailRef,mapUsage,children,onCrop,onDirtyChange=()=>{},onSaveUncertain=()=>{},onSaveResolved=()=>{}}){
  const [requestId,setRequestId]=useState(""),[historyRefresh,setHistoryRefresh]=useState(0);
  const [source,setSource]=useState(null),[edits,setEdits]=useState({}),[review,setReview]=useState(null);
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState(""),[saveWarning,setSaveWarning]=useState("");
  const previewErrorTarget=useRef(null);
  const readRequest=useRef(null),saving=useRef(null),reviewRef=useRef(null),reviewTrigger=useRef(null),saveButton=useRef(null),restoreSaveFocus=useRef(false),loadButton=useRef(null),restoreLoadFocus=useRef(false),restoreReviewFocus=useRef(false);
  const placementReasonId=useId(),reloadReasonId=useId(),busyReasonId=useId(),heightErrorId=useId(),columnsErrorId=useId(),rowsErrorId=useId(),shadowColumnErrorId=useId(),shadowRowErrorId=useId(),scaleXErrorId=useId(),scaleYErrorId=useId(),anchorXErrorId=useId(),anchorYErrorId=useId(),emptyErrorId=useId();
  useEffect(()=>{
    if(!review || (document.activeElement!==reviewTrigger.current && document.activeElement!==document.body))return;
    reviewRef.current?.focus({preventScroll:true});
    reviewRef.current?.scrollIntoView({block:"start"});
  },[review]);
  useEffect(()=>{if(!busy && restoreLoadFocus.current){restoreLoadFocus.current=false;if(document.activeElement===document.body && loadButton.current && !loadButton.current.disabled)loadButton.current.focus({preventScroll:true});}},[busy,source,notice,edits]);
  useEffect(()=>{
    if(busy || !restoreReviewFocus.current)return;
    restoreReviewFocus.current=false;
    if(notice && (document.activeElement===document.body || document.activeElement===reviewTrigger.current)){
      previewErrorTarget.current?.focus({preventScroll:true});
      previewErrorTarget.current?.scrollIntoView({block:"center"});
    }
  },[busy,notice,review]);
  useEffect(()=>{if(!busy && restoreSaveFocus.current){restoreSaveFocus.current=false;if(review && document.activeElement===document.body && saveButton.current?.isConnected && !saveButton.current.disabled)saveButton.current.focus({preventScroll:true});}},[busy,review,notice,saveWarning]);
  useEffect(()=>()=>{const read=readRequest.current,save=saving.current;readRequest.current=null;saving.current=null;read?.abort();save?.abort();},[]);
  // 카드가 바뀌면 상위 컴포넌트의 texture 키로 새 편집기가 열린다.
  useEffect(()=>{void load();},[texture]);
  useEffect(()=>{
    const detail=detailRef?.current;
    if(source && detail && document.activeElement===detail)detail.scrollIntoView({block:"start"});
  },[source,detailRef]);
  async function read(command,payload){
    const controller=new AbortController();readRequest.current=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    try{return await untilAborted(managementCommand(managementServiceIds.hermesAgent,command,payload,{signal:controller.signal}),controller.signal);}
    catch(problem){if(timedOut)throw new Error("조회 시간이 초과됐습니다. 다시 시도하세요.");throw problem;}
    finally{clearTimeout(timeout);if(readRequest.current===controller)readRequest.current=null;}
  }
  async function load(){
    if(busy || readRequest.current)return;
    restoreLoadFocus.current=document.activeElement===loadButton.current;
    setBusy(true);setNotice("");setReview(null);
    try{
      const result=await read(managementCommandIds.hermesBillboardLoad,{texture});
      if(result.texture!==texture || !result.properties || !result.revision)throw new Error("선택한 에셋 속성을 확인할 수 없습니다.");
      setSource(result);setEdits({});onDirtyChange(false);
    }catch(problem){if(problem?.name!=="AbortError")setNotice(requestErrorMessage(problem)+(source ? " 마지막으로 불러온 속성을 표시합니다." : ""));}
    finally{setBusy(false);}
  }
  function edit(key,value){
    editFields({[key]:value});
  }
  function editFields(values){
    const next={...edits};
    for(const [key,value] of Object.entries(values)){
      const original=source?.properties?.[key];
      const numeric=isNumericBillboardField(key);
      const unchanged=numeric ? String(value).trim()!=="" && original!=null && Number.isFinite(Number(value)) && Number(value)===original : value===(key===billboardField.billboardBlocksMovement ? original ?? false : original ?? "");
      if(unchanged)delete next[key];else next[key]=value;
    }
    setEdits(next);onDirtyChange(Object.keys(next).length>0);setReview(null);setNotice("");
  }
  async function preview(event){
    event.preventDefault();if(busy)return;reviewTrigger.current=document.activeElement;restoreReviewFocus.current=true;setBusy(true);setNotice("");setReview(null);
    try{
      if(Object.entries(edits).some(([key,value])=>isNumericBillboardField(key) && String(value).trim()===""))throw new Error("비어 있는 숫자 속성을 입력하세요.");
      if(Object.hasOwn(edits,billboardField.displayHeight) && invalidDisplayHeight(edits.displayHeight))throw new Error("표시 높이는 0.005부터 1024까지 입력하세요. 저장 시 소수 둘째 자리로 반올림됩니다.");
      if(footprintFields.some(key=>Object.hasOwn(edits,key) && invalidFootprint(edits[key])))throw new Error("점유 열과 행은 각각 1부터 8까지의 정수여야 합니다.");
      if(offsetFields.some(key=>Object.hasOwn(edits,key) && invalidShadowOffset(edits[key])))throw new Error("그림자 열과 행 이동은 각각 -4부터 4까지여야 합니다.");
      if(scaleFields.some(key=>Object.hasOwn(edits,key) && invalidShadowScale(edits[key],key,source.initial ? 2 : source.properties.shadowSizeVersion)))throw new Error("그림자 배율의 입력 범위를 확인하세요.");
      if(gradientFields.some(key=>Object.hasOwn(edits,key) && gradientFieldError(key)))throw new Error("그림자 그라데이션 입력 범위를 확인하세요.");
      if(anchorFields.some(key=>Object.hasOwn(edits,key) && invalidBillboardAnchor(edits[key],source.initial || isTileAnchorMode(source.properties.billboardAnchorMode))))throw new Error("앵커 좌표의 입력 범위를 확인하세요.");
      const values=source.initial?{...source.properties}:{};
      for(const [key,raw] of Object.entries(edits)){
        const value = billboardEditValue(key, raw);
        if(value!==source.properties[key])values[key]=value;
      }
      if(!Object.keys(values).length)throw new Error("변경할 속성을 입력하세요.");
      const draft={revision:source.revision,changes:[{texture,values}]};
      const result=await read(managementCommandIds.hermesBillboardPreview,{draft});
      if(!validBillboardReview(result,texture))throw new Error("검토 결과가 선택한 에셋과 다르거나 형식이 올바르지 않습니다.");
      const {before,after}=result.changes[0];
      if(!source.initial && [...new Set([...Object.keys(before),...Object.keys(after)])].some(
        key=>!Object.hasOwn(values,key) && before[key]!==after[key]
      ))throw new Error("요청하지 않은 속성이 변경되어 저장을 중지했습니다.");
      setSaveWarning("");
      setReview({result,draft,id:crypto.randomUUID().replaceAll("-","")});
    }catch(problem){if(problem?.name!=="AbortError")setNotice(billboardPreviewError(problem));}
    finally{setBusy(false);}
  }
  async function save(){
    if(saving.current || !review)return;
    restoreSaveFocus.current=document.activeElement===saveButton.current;
    const controller=new AbortController();saving.current=controller;let timedOut=false;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setRequestId(review.id);setBusy(true);setNotice("");setSaveWarning("");
    try{
      const record=await untilAborted(managementCommand(managementServiceIds.hermesAgent,managementCommandIds.hermesBillboardSave,{request_id:review.id,draft:review.draft,
        token:review.result.token,review_sha256:review.result.review_sha256},{signal:controller.signal}),controller.signal);
      if(saving.current!==controller)return;
      if(!isCompletedBillboardReceipt(record, review.id, texture))throw new Error("저장 결과 확인 필요 · 접수 "+review.id);
      if(!record.saved){setReview(null);setHistoryRefresh(n=>n+1);setNotice("저장되지 않음 · 접수 "+review.id);return;}
      setReview(null);setSource(null);setEdits({});onDirtyChange(false);setNotice(billboardSaveNotice(record,review.id));setHistoryRefresh(n=>n+1);
    }catch(problem){if(saving.current===controller && (!controller.signal.aborted || timedOut)){const warning=`저장 결과를 확인하지 못했습니다. 다시 저장하기 전에 접수 ID ${review.id}를 기록하고 원본과 이력을 확인하세요. · ${timedOut ? "응답 시간이 초과됐습니다." : problem?.message ? requestErrorMessage(problem) : "오류 내용이 제공되지 않았습니다."}`;setSaveWarning(warning);onSaveUncertain({texture,requestId:review.id,message:warning});}}
    finally{clearTimeout(timeout);if(saving.current===controller){saving.current=null;setBusy(false);}}
  }
  async function checkReceipt(){
    if(!requestId || busy)return;
    setBusy(true);
    try{
      const result=await read(managementCommandIds.hermesBillboardReceipt,{request_id:requestId});
      const receiptIsComplete = isCompletedBillboardReceipt(result, requestId, texture);
      setNotice(receiptLabel(result)+" · 접수 "+requestId);
      if(receiptIsComplete){
        setSaveWarning("");onSaveResolved(requestId);setHistoryRefresh(n=>n+1);
        if(result.saved && review?.id===requestId){setReview(null);setSource(null);setEdits({});onDirtyChange(false);}
      }
    }catch(error){setNotice(requestErrorMessage(error));}
    finally{setBusy(false);}
  }
  const hasEdits=Object.keys(edits).length>0;
  const properties=source?{...BILLBOARD_GRADIENT_DEFAULTS,...source.properties,...edits}:{};
  const heightInvalid=Object.hasOwn(edits,billboardField.displayHeight) && invalidDisplayHeight(edits.displayHeight);
  const automaticPlacement=source?.initial || isTileAnchorMode(properties.billboardAnchorMode);
  const shadowVersion=source?.initial ? 2 : properties.shadowSizeVersion;
  function gradientFieldError(key){
    if(!Object.hasOwn(BILLBOARD_GRADIENT_DEFAULTS,key))return null;
    const {min,max}=billboardNumberInput(key);
    const value=Number(properties[key]);
    return Number.isFinite(value) && value>=min && value<=max ? null :
      [emptyErrorId+"-"+key, min+"부터 "+max+"까지 입력하세요."];
  }
  function fieldError(key) {
    const edited = Object.hasOwn(edits, key);
    const value = edits[key];
    if (edited && String(value).trim() === "") return [emptyErrorId + "-" + key, "값을 입력하세요."];
    if (key === billboardField.displayHeight && heightInvalid) {
      return [heightErrorId, "0.005부터 1024까지 입력하세요. 소수 둘째 자리로 반올림됩니다."];
    }
    if (edited && footprintFields.includes(key) && invalidFootprint(value)) {
      const id = key === billboardField.groundFootprintColumns ? columnsErrorId : rowsErrorId;
      return [id, "1부터 8까지의 정수여야 합니다."];
    }
    if (edited && offsetFields.includes(key) && invalidShadowOffset(value)) {
      const id = key === billboardField.shadowOffsetColumn ? shadowColumnErrorId : shadowRowErrorId;
      return [id, "-4부터 4까지 입력하세요."];
    }
    if (edited && scaleFields.includes(key) && invalidShadowScale(value, key, shadowVersion)) {
      const id = key === billboardField.shadowScaleX ? scaleXErrorId : scaleYErrorId;
      return [id, `${shadowScaleMinimum(key, shadowVersion)}부터 4까지 입력하세요.`];
    }
    if (edited && anchorFields.includes(key) && invalidBillboardAnchor(value, automaticPlacement)) {
      const id = key === billboardField.anchorX ? anchorXErrorId : anchorYErrorId;
      return [id, automaticPlacement ? "-16부터 16까지 입력하세요." : "0부터 1까지 입력하세요."];
    }
    return gradientFieldError(key);
  }
  const invalidNumericEdits=Object.keys(edits).some(key=>fieldError(key));
  return <section>
    {notice && !source && <p role="status">{notice}</p>}
    {requestId && <button type="button" disabled={busy} onClick={checkReceipt}>저장 결과 다시 확인</button>}
    {busy && <p id={busyReasonId} role="status">빌보드 요청을 처리하고 있습니다. 완료될 때까지 기다리세요.</p>}
    {source && <form className="billboard-properties-form" onSubmit={preview}><fieldset disabled={busy} aria-describedby={busy ? busyReasonId : undefined}><legend>빌보드 편집</legend>
      {source.initial && <p>최초 설정 초안 · 기본 점유 1×1, 표시 높이 128px입니다. 원본을 확인한 뒤 검토하세요.</p>}
      <div className="billboard-edit-layout">
        <BillboardGroundPreview source={source} edits={edits} invalidInputs={invalidNumericEdits} onFit={editFields}/>
        <div className="ui-option-grid billboard-properties-grid">
          {Object.keys(labels).filter(key=>key!==billboardField.billboardBlocksMovement).map(key=>key===billboardField.shadowShape ?
            <BillboardShapeField key={key} value={properties[key]} onChange={value=>edit(key,value)}/>
            : key===billboardField.billboardPlacementAnchor ?
            <div key={key} className="billboard-placement-field"><label>배치 기준<select disabled={automaticPlacement} aria-describedby={automaticPlacement ? placementReasonId : undefined} value={automaticPlacement?(Number(properties.anchorY)<0.5?"top":"bottom"):(properties.billboardPlacementAnchor ?? "")} onChange={e=>edit(billboardField.billboardPlacementAnchor,e.target.value)}>
        <option value="" disabled>미지정</option><option value="top">위쪽</option><option value="bottom">아래쪽</option></select></label>
              {automaticPlacement && <small id={placementReasonId}>앵커에 따라 자동 설정됩니다.</small>}
            </div>
            : <BillboardNumericField key={key} property={key} tileAnchor={automaticPlacement} shadowVersion={shadowVersion} label={labels[key]} value={properties[key]} required={key in edits} error={fieldError(key)} onChange={value=>edit(key,value)}/>)}
      <label className="billboard-checkbox"><input type="checkbox" checked={properties.billboardBlocksMovement ?? false} onChange={e=>edit(billboardField.billboardBlocksMovement,e.target.checked)}/>통행 차단</label></div>
      </div>
      {notice && <p ref={previewErrorTarget} tabIndex={-1} className="ui-focus-target" role="alert">{notice}</p>}
      {saveWarning && <p role="alert">{saveWarning}</p>}
      <div className="billboard-edit-actions">
        <button type="button" onClick={()=>editFields(BILLBOARD_GRADIENT_DEFAULTS)}>그라데이션 초기화</button>
        {hasEdits && <p id={reloadReasonId} role="status">변경 사항이 있습니다. <button type="button" disabled={busy} onClick={event=>{restoreLoadFocus.current=document.activeElement===event.currentTarget;setEdits({});onDirtyChange(false);setReview(null);setNotice("");}}>편집 취소</button></p>}
      <ActionButton variant="primary" type="submit" reasons={[!source.initial && !hasEdits && "변경한 속성이 없습니다.",invalidNumericEdits && "숫자 속성의 입력을 확인하세요."]}>속성 변경 검토</ActionButton></div>
      {review && <section ref={reviewRef} tabIndex={-1} className="ui-focus-target" aria-label="빌보드 속성 변경 확인">
        <div className="billboard-review-results" role="region" aria-label="변경 전후와 맵 검토 결과" tabIndex={0}>
          <BillboardReviewSummary result={review.result}/>
        </div>
        <div className="billboard-review-actions"><button ref={saveButton} data-variant="primary" type="button" disabled={Boolean(saveWarning)} onClick={save}>검토한 속성 저장</button><button type="button" onClick={()=>{const focused=document.activeElement;setReview(null);requestAnimationFrame(()=>{if((document.activeElement===document.body || document.activeElement===focused) && reviewTrigger.current?.isConnected)reviewTrigger.current.focus();});}}>검토 닫기</button></div></section>}
    </fieldset></form>}
    {(!busy || source) && <div className="action-button"><button data-variant={source ? undefined : "primary"} ref={loadButton} type="button" disabled={busy || hasEdits} aria-describedby={[busy && busyReasonId,hasEdits && reloadReasonId].filter(Boolean).join(" ") || undefined} onClick={load}>속성 다시 불러오기</button></div>}
    {mapUsage}
    <BillboardHistory texture={texture} labels={labels} refresh={historyRefresh}/>
    {children}
    {source && !source.initial && !hasEdits && <BillboardCrop key={source.revision} source={source} busy={busy} setBusy={setBusy}
      onSaved={({restoreFocus}={})=>{restoreLoadFocus.current=Boolean(restoreFocus);setSource(null);setReview(null);setNotice("원본 크롭 저장 완료");onCrop();}}/>}
  </section>;
}
