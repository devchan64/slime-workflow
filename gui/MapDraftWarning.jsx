import React,{useRef,useState} from 'react';
import ActionButton from './ActionButton.jsx';
import {inspectDraftOcclusion} from './mapDraftOcclusion.mjs';

export default function MapDraftWarning({originalMapRender,draftMapRender,applyMapPreview,currentComponentView,saveBlockReason,saveReviewedDraft}){
  const reviewDialogRef=useRef(null);
  const cancelReviewRef=useRef(false);
  const [reviewProgressText,setReviewProgressText]=useState('');
  const [reviewErrorText,setReviewErrorText]=useState('');
  const [reviewRotationRows,setReviewRotationRows]=useState([]);
  const [allowUncheckedSave,setAllowUncheckedSave]=useState(false);
  async function startDraftInspection(){
    const activeReviewDialog=reviewDialogRef.current;
    if(reviewProgressText || window.mapReviewBrushActive || window.mapReviewBrushBusy || window.mapReviewBrushQueue?.length){
      setReviewErrorText('진행 중인 편집이 끝나면 다시 검사하세요.');
      return;
    }
    if(!activeReviewDialog.open)activeReviewDialog.showModal();
    cancelReviewRef.current=false;
    setReviewRotationRows([]);
    setAllowUncheckedSave(false);
    setReviewErrorText('');
    setReviewProgressText('초안 검사 준비 중');
    try{
      const inspectReviewFrames=checkingOriginalMap=>currentComponentView.inspectMapRotations(async currentReviewAngle=>{
        setReviewProgressText((checkingOriginalMap?'원본':'초안')+' '+currentReviewAngle+'° 가림 계산 중');
        await new Promise(resolveReviewFrame=>requestAnimationFrame(()=>requestAnimationFrame(resolveReviewFrame)));
        if(cancelReviewRef.current || !activeReviewDialog.isConnected)throw Error('검사를 취소했습니다.');
      });
      const inspectedRotationRows=await inspectDraftOcclusion(originalMapRender,draftMapRender,applyMapPreview,inspectReviewFrames);
      setReviewRotationRows(inspectedRotationRows);
    }catch(reviewCaptureError){
      setReviewErrorText(reviewCaptureError.message);
    }finally{
      setReviewProgressText('');
    }
  }
  function closeDraftInspection(){
    if(reviewProgressText){cancelReviewRef.current=true;return;}
    reviewDialogRef.current.close();
  }
  const totalChangeCount=reviewRotationRows.reduce((totalLayerCount,currentRotationRow)=>totalLayerCount+currentRotationRow.changedLayerRows.length,0);
  const hasUncertainLayers=reviewRotationRows.some(currentRotationRow=>currentRotationRow.uncertainLayerIds.length);
  return <>
    <ActionButton onClick={startDraftInspection}>저장 전 네 방향 가림 비교</ActionButton>
    {saveBlockReason && <p>{saveBlockReason}</p>}
    {reviewErrorText && !reviewDialogRef.current?.open && <p role="alert">{reviewErrorText}</p>}
    <dialog ref={reviewDialogRef} aria-label="저장 전 가림 비교" onCancel={cancelDialogEvent=>{cancelDialogEvent.preventDefault();closeDraftInspection();}}>
      <h3>{draftMapRender.id} · 원본 → 초안</h3>
      {reviewProgressText && <p role="status">{reviewProgressText}</p>}
      {reviewErrorText && <p role="alert">{reviewErrorText} 초안 화면과 원본 상태를 확인하세요.</p>}
      {reviewRotationRows.length>0 && <>
        <p role={totalChangeCount || hasUncertainLayers?'alert':'status'}>가림 변화 {totalChangeCount}건{hasUncertainLayers?' · 미판정 포함':''} · 기존 겹침과 같은 수치는 위치나 앞쪽 대상이 바뀌면 표시합니다.</p>
        <p>가려진 면적을 0.1% 단위로 비교합니다. 명패는 근사값입니다. 절벽과 움직이는 인물은 실제 화면도 확인하세요.</p>
        {reviewRotationRows.map(({currentReviewAngle,uncertainLayerIds,changedLayerRows})=>
          <details key={currentReviewAngle} open={!!(changedLayerRows.length || uncertainLayerIds.length)}>
            <summary>{currentReviewAngle}° · 변화 {changedLayerRows.length}건 · 미판정 {uncertainLayerIds.length}건</summary>
            {uncertainLayerIds.length>0 && <p>미판정 ID {uncertainLayerIds.join(', ')}</p>}
            <ol>{changedLayerRows.map(({id,kind,beforeLayerText,afterLayerText,coverChangeLabel})=>
              <li key={JSON.stringify([kind,id])}><strong>{coverChangeLabel} · {kind} {id}</strong> {beforeLayerText} → {afterLayerText}</li>)}</ol>
          </details>)}
      </>}
      <button type="button" onClick={closeDraftInspection}>{reviewProgressText?'검사 취소':'편집으로 돌아가기'}</button>
      {!reviewProgressText && reviewErrorText && <>
        <button type="button" onClick={startDraftInspection}>다시 검사</button>
        {!saveBlockReason && <label><input type="checkbox" checked={allowUncheckedSave} onChange={checkSaveEvent=>setAllowUncheckedSave(checkSaveEvent.target.checked)}/>가림 미확인 상태로 저장 진행</label>}
      </>}
      {!reviewProgressText && (reviewRotationRows.length>0 || allowUncheckedSave) &&
        <ActionButton reasons={[saveBlockReason]} onClick={saveClickEvent=>{closeDraftInspection();saveReviewedDraft(saveClickEvent);}}>검증된 초안 저장</ActionButton>}
    </dialog>
  </>;
}
