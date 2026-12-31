import React,{useState,useRef} from 'react';

import {fieldLayerKinds} from './ui/map/field-layer-capture.mjs';

const reviewLayerNames = Object.freeze({
  scenery:'소품',building:'건물',guard:'경비센터',road:'도로',roadImage:'도로 그림',exitMaterial:'출구 연결 재질',actor:'인물',
  exit:'출구',entrance:'입구',sign:'명패',
});

function formatLayerIdentity(currentLayerRecord) {
  return [reviewLayerNames[currentLayerRecord.kind],currentLayerRecord.id,currentLayerRecord.textureKey].filter(Boolean).join(' ');
}

function ActorContacts({contacts}){
  if(!contacts)return <p>인물 가림 기록이 없습니다. 검수 화면을 다시 불러오세요.</p>;
  return <details>
    <summary>인물을 직접 가린 전경 {contacts.length}건</summary>
    <ol>{contacts.map(({occluder,actor},index)=><li key={index}>{occluder} → {actor}</li>)}</ol>
  </details>;
}

function RotationReviewResult({rotationReviewRecord}) {
  const {angle,measuredLayerRecords,roadCoverRecords,missingSourceIds,unavailableLayerIds,captureLayerErrors}=rotationReviewRecord;
  const roadSurfaceCount=roadCoverRecords.filter(groundLayerRecord=>groundLayerRecord.kind===fieldLayerKinds.road).length;
  const roadImageCount=roadCoverRecords.filter(groundLayerRecord=>groundLayerRecord.kind===fieldLayerKinds.roadImage).length;
  const exitMaterialCount=roadCoverRecords.filter(groundLayerRecord=>groundLayerRecord.kind===fieldLayerKinds.exitMaterial).length;
  const allLayerRecords=[...measuredLayerRecords,...roadCoverRecords];
  const uncertainLayerIds=new Set([...missingSourceIds,...unavailableLayerIds,
    ...allLayerRecords.filter(currentLayerRecord=>currentLayerRecord.incomplete).map(currentLayerRecord=>currentLayerRecord.id)]);
  const coveredLayerRecords=allLayerRecords.filter(currentLayerRecord=>currentLayerRecord.coveredRatio>0)
    .sort((firstLayerRecord,secondLayerRecord)=>secondLayerRecord.coveredRatio-firstLayerRecord.coveredRatio);
  const [showLayerDetails,setShowLayerDetails]=useState(false);
  return <details onToggle={toggleLayerEvent=>setShowLayerDetails(toggleLayerEvent.currentTarget.open)}>
    <summary>{angle}° · 표시 {measuredLayerRecords.length}개 · 도로 {roadSurfaceCount}면 · 도로 그림 {roadImageCount}면 · 출구 연결 재질 {exitMaterialCount}면 · 겹침 {coveredLayerRecords.length}건 · 미판정 {uncertainLayerIds.size}개</summary>
    <ActorContacts contacts={rotationReviewRecord.actorContacts}/>
    {uncertainLayerIds.size>0 && <p>미판정 대상 또는 누락된 원본 {[...uncertainLayerIds].join(', ')}</p>}
    {captureLayerErrors.map((layerCaptureError,errorRecordIndex)=><p key={errorRecordIndex}>{layerCaptureError.id} · {layerCaptureError.reason}</p>)}
    <ol>{showLayerDetails && coveredLayerRecords.map((currentLayerRecord,layerRecordIndex)=>{
      const {position,coveredRatio,coveringLayerAreas,approximate,incomplete}=currentLayerRecord;
      const usesEstimatedPlate=approximate||coveringLayerAreas.some(currentCoverLayer=>currentCoverLayer.approximate);
      return <li key={layerRecordIndex}>
        {formatLayerIdentity(currentLayerRecord)} ({position?.column}, {position?.row}) · {(100*coveredRatio).toFixed(1)}%
        {incomplete?' 이상 · 미판정':''}{usesEstimatedPlate?' · 명패 근사':''} · 앞쪽 {coveringLayerAreas.map(formatLayerIdentity).join(', ')}
      </li>;
    })}</ol>
  </details>;
}

export default function MapOcclusionReview({currentComponentView,currentMapDraft}) {
  const [lastMapReview,setLastMapReview]=useState(null);
  const rotationReviewRecords=lastMapReview?.draft===currentMapDraft ? lastMapReview?.records ?? [] : [];
  const [reviewFailureMessage,setReviewFailureMessage]=useState('');
  const reviewProgressDialog=useRef(null);
  const [isReviewRunning,setReviewRunning]=useState(false);
  const [currentReviewAngle,setCurrentReviewAngle]=useState(0);
  const [isPreviewMode,setPreviewMode]=useState(false);
  async function inspectCurrentMap(previewOnly){
    setPreviewMode(previewOnly);
    const activeReviewDialog=reviewProgressDialog.current;
    if(isReviewRunning || activeReviewDialog.open)return;
    activeReviewDialog.showModal();
    setReviewRunning(true);
    setCurrentReviewAngle(0);
    setLastMapReview(null);
    setReviewFailureMessage('');
    try {
      const rotationReviewRecords=await currentComponentView.inspectMapRotations(async nextReviewAngle=>{
        setCurrentReviewAngle(nextReviewAngle);
        // 먼저 진행 상태를 그리고 다음 프레임에서 한 방향만 계산한다.
        await new Promise(resolveReviewFrame=>requestAnimationFrame(()=>requestAnimationFrame(resolveReviewFrame)));
        if(!activeReviewDialog.open || !activeReviewDialog.isConnected)throw Error('가림 검사를 취소했습니다.');
      },{previewOnly});
      if(!activeReviewDialog.open || !activeReviewDialog.isConnected)throw Error('검사를 취소했습니다.');
      for(const rotationReviewRecord of rotationReviewRecords){
        if(previewOnly){
          if(!rotationReviewRecord.image)throw Error('네 방향 보기 기능을 새로 불러오세요.');
          continue;
        }
        const {measuredLayerRecords,roadCoverRecords,missingSourceIds,unavailableLayerIds,captureLayerErrors}=rotationReviewRecord;
        if(![measuredLayerRecords,roadCoverRecords,missingSourceIds,unavailableLayerIds,captureLayerErrors].every(Array.isArray)){
          throw Error(`검사 결과가 불완전합니다. 페이지를 새로 불러오세요. 받은 항목 ${Object.keys(rotationReviewRecord).join(", ")}`);
        }
      }
      setLastMapReview({draft:currentMapDraft,records:rotationReviewRecords});
      setReviewFailureMessage('');
    } catch (reviewCaptureError) {
      setLastMapReview(null);
      setReviewFailureMessage(reviewCaptureError.message);
    } finally {
      if(activeReviewDialog.open)activeReviewDialog.close();
      setReviewRunning(false);
    }
  }
  const firstReviewRecord=rotationReviewRecords[0];
  return <section className="ui-control-panel" aria-label="지도 가림 검사">
    <button type="button" disabled={isReviewRunning} onClick={()=>inspectCurrentMap(false)}>네 방향 가림 검사</button>
    <button type="button" disabled={isReviewRunning} onClick={()=>inspectCurrentMap(true)}>네 방향 전체 보기</button>
    <dialog ref={reviewProgressDialog} aria-label="가림 검사 진행">
      <p role="status">{currentReviewAngle}° {isPreviewMode?"지도 촬영 중":"가림 계산 중"}</p>
      <button type="button" onClick={()=>reviewProgressDialog.current.close()}>검사 취소</button>
    </dialog>
    {reviewFailureMessage && <p role="alert">{reviewFailureMessage}</p>}
    {firstReviewRecord?.image && <>
      <p role="status">{firstReviewRecord.map} · 관찰 칸 ({firstReviewRecord.character.column}, {firstReviewRecord.character.row}) · 촬영 시점의 전체 지도입니다. 게임의 배회 개체와 동행에 따라 가림이 달라질 수 있습니다.</p>
      <div className="map-rotation-frames">
        {rotationReviewRecords.map(({angle,image,map,scale,actorContacts})=><figure key={angle}>
          <figcaption>{angle}° · {Math.round(scale*100)}%</figcaption>
          <ActorContacts contacts={actorContacts}/>
          <img src={image} alt={map+' '+angle+'° 전체 지도'}/>
        </figure>)}
      </div>
    </>}
    {firstReviewRecord && !firstReviewRecord.image && <>
      <p role="status">{firstReviewRecord.map} · 관찰 칸 ({firstReviewRecord.character.column}, {firstReviewRecord.character.row}) · 배율 {Math.round(firstReviewRecord.scale*100)}% · 검사 시점의 계산 결과</p>
      <p>앞쪽 그림이 가린 면적순입니다. 명패는 사각형으로 추정하며 도로 그림과 출구에서 상하좌우로 이어지는 같은 바닥 그림은 별도로 셉니다. 통행·보호 여부는 따로 확인하세요. 절벽과 움직이는 효과는 화면에서 별도로 확인하세요.</p>
      {rotationReviewRecords.map(rotationReviewRecord=><RotationReviewResult key={rotationReviewRecord.angle} rotationReviewRecord={rotationReviewRecord}/>)}
    </>}
  </section>;
}
