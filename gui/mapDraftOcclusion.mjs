const requiredReviewAngles = [0,90,180,270];

function indexReviewLayers(rotationReviewFrame) {
  const indexedReviewLayers = new Map();
  const uncertainLayerIds = new Set([
    ...rotationReviewFrame.missingSourceIds, ...rotationReviewFrame.unavailableLayerIds,
    ...rotationReviewFrame.captureLayerErrors.map(layerCaptureError=>layerCaptureError.id),
  ]);
  for(const currentReviewLayer of [...rotationReviewFrame.measuredLayerRecords,...rotationReviewFrame.roadCoverRecords]){
    const {kind,id,incomplete,coveredRatio}=currentReviewLayer;
    const currentLayerKey=JSON.stringify([kind,id]);
    if(incomplete || !Number.isFinite(coveredRatio) || indexedReviewLayers.has(currentLayerKey))uncertainLayerIds.add(id);
    indexedReviewLayers.set(currentLayerKey,currentReviewLayer);
  }
  return {indexedReviewLayers,uncertainLayerIds};
}

function describeLayerCover(currentReviewLayer){
  if(!currentReviewLayer)return '표시 없음';
  const {position,coveredRatio,coveringLayerAreas,approximate}=currentReviewLayer;
  const layerCoverPercent=Number.isFinite(coveredRatio)?(coveredRatio*100).toFixed(1)+'%':'미판정';
  const foregroundLayerNames=coveringLayerAreas.map(coveringLayerRecord=>coveringLayerRecord.id);
  const includesEstimatedPlate=approximate || coveringLayerAreas.some(coveringLayerRecord=>coveringLayerRecord.approximate);
  return '('+position.column+', '+position.row+') '+layerCoverPercent+
    (foregroundLayerNames.length?' · 앞쪽 '+foregroundLayerNames.join(', '):'')+(includesEstimatedPlate?' · 명패 근사':'');
}

// 누락이나 중복 ID가 있으면 수치가 줄어도 해소로 단정하지 않는다.
export function compareDraftOcclusion(originalReviewFrames,draftReviewFrames,expectedMapId){
  return requiredReviewAngles.map(currentReviewAngle=>{
    const originalReviewFrame=originalReviewFrames.find(reviewFrameEntry=>reviewFrameEntry.angle===currentReviewAngle);
    const draftReviewFrame=draftReviewFrames.find(reviewFrameEntry=>reviewFrameEntry.angle===currentReviewAngle);
    if(!originalReviewFrame || !draftReviewFrame || [originalReviewFrame,draftReviewFrame].some(reviewFrameEntry=>reviewFrameEntry.map!==expectedMapId)
      || originalReviewFrame.scale!==draftReviewFrame.scale || originalReviewFrame.character.column!==draftReviewFrame.character.column
      || originalReviewFrame.character.row!==draftReviewFrame.character.row)throw Error('지도·시점·관찰 칸·배율이 일치하지 않습니다.');
    const originalLayerIndex=indexReviewLayers(originalReviewFrame);
    const draftLayerIndex=indexReviewLayers(draftReviewFrame);
    const uncertainLayerIds=[...new Set([...originalLayerIndex.uncertainLayerIds,...draftLayerIndex.uncertainLayerIds])];
    const changedLayerRows=[];
    for(const currentLayerKey of new Set([...originalLayerIndex.indexedReviewLayers.keys(),...draftLayerIndex.indexedReviewLayers.keys()])){
      const originalLayerRecord=originalLayerIndex.indexedReviewLayers.get(currentLayerKey);
      const draftLayerRecord=draftLayerIndex.indexedReviewLayers.get(currentLayerKey);
      const previousCoverRatio=originalLayerRecord?.coveredRatio??0;
      const nextCoverRatio=draftLayerRecord?.coveredRatio??0;
      if(!previousCoverRatio && !nextCoverRatio)continue;
      const beforeLayerText=describeLayerCover(originalLayerRecord);
      const afterLayerText=describeLayerCover(draftLayerRecord);
      if(beforeLayerText===afterLayerText)continue;
      const {id,kind}=draftLayerRecord??originalLayerRecord;
      const coverChangeLabel=uncertainLayerIds.length?'미판정':!draftLayerRecord?'표시 제외':
        nextCoverRatio>previousCoverRatio?(previousCoverRatio?'증가':'신규'):
        nextCoverRatio<previousCoverRatio?(nextCoverRatio?'감소':'해소'):'변경';
      changedLayerRows.push({id,kind,beforeLayerText,afterLayerText,coverChangeLabel});
    }
    return {currentReviewAngle,uncertainLayerIds,changedLayerRows};
  });
}

// 검증된 초안이 화면에 열린 상태에서 시작한다. 원본 측정이 실패하거나 취소되어도 초안을 다시 그린다.
export async function inspectDraftOcclusion(originalMapRender,draftMapRender,applyMapPreview,inspectReviewFrames){
  const draftReviewFrames=await inspectReviewFrames(false);
  try{
    await applyMapPreview(originalMapRender);
    const originalReviewFrames=await inspectReviewFrames(true);
    return compareDraftOcclusion(originalReviewFrames,draftReviewFrames,draftMapRender.id);
  }finally{
    await applyMapPreview(draftMapRender);
  }
}
