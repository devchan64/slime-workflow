import { storyBattleResult, storyBinding, storyOp } from './storyIds.mjs';
// 같은 칸을 쓰는 목표도 원본 경로별로 편집한다. 맵 전환은 진행 입력을 만들지 않는다.
export function storyStepAnchor(currentStoryStep) {
  if (currentStoryStep?.op===storyOp.battle) return currentStoryStep.encounter+"-"+storyBinding.encounterPosition;
  return currentStoryStep?.at??currentStoryStep?.region;
}

// 승리한 전투만 복귀 지점으로 이동한다. 그 외 입력은 지도와 배우가 각자 위치를 결정한다.
export function battleReturnAnchor(step, input) {
  if (step?.op !== storyOp.battle || input.value !== storyBattleResult.victory) return undefined;
  return step.encounter + "-" + storyBinding.returnPosition;
}

export function currentStoryMapView(currentStoryResult,currentStoryHistory,selectedMapId) {
  const availableMapViews=currentStoryResult?.mapViews??[];
  if (!availableMapViews.length) return null;
  if (selectedMapId) return availableMapViews.find(item=>item.mapId===selectedMapId)??null;
  const indexedStorySteps=new Map(currentStoryResult.steps.map(item=>[item.id,item]));
  const currentStoryStep=indexedStorySteps.get(currentStoryResult.cursor);
  const recentLocationKeys=[storyStepAnchor(currentStoryStep),...[...currentStoryHistory].reverse().map(input=>{
    const previousStoryStep=indexedStorySteps.get(input.step);
    return battleReturnAnchor(previousStoryStep, input) ?? storyStepAnchor(previousStoryStep);
  }),currentStoryResult.header.entryRegion];
  for (const currentAnchorKey of recentLocationKeys) {
    const matchingMapView=availableMapViews.find(item=>currentAnchorKey&&Object.hasOwn(item.anchors,currentAnchorKey));
    if (matchingMapView) return matchingMapView;
  }
  return availableMapViews[0];
}

export function moveStoryReference(currentStoryField,currentMapView,currentAnchorKey,nextAnchorCell) {
  const currentBindingPath=currentMapView.references[currentAnchorKey];
  if (!currentBindingPath||!Array.isArray(nextAnchorCell)||nextAnchorCell.length!==2||
      !nextAnchorCell.every(value=>Number.isSafeInteger(value)&&value>=0)) throw Error("원본 지점과 좌표를 확인하세요.");
  const updatedStoryField=structuredClone(currentStoryField);
  if(currentBindingPath[0]===storyBinding.stages){
    updatedStoryField.bindings.stages[currentMapView.mapId].anchors[currentAnchorKey]=[...nextAnchorCell];
    return updatedStoryField;
  }
  const currentBindingEntry=currentBindingPath.reduce((item,key)=>item[key],updatedStoryField.bindings);
  const [nextColumnValue,nextRowValue]=nextAnchorCell;
  if (currentBindingPath[0]===storyBinding.regions&&currentBindingPath[2]===storyBinding.position) {
    const currentRegionData=updatedStoryField.bindings.regions[currentBindingPath[1]];
    for (const currentMarkerCell of currentRegionData.cells??[]) {
      currentMarkerCell.column+=nextColumnValue-currentBindingEntry.column;
      currentMarkerCell.row+=nextRowValue-currentBindingEntry.row;
      if (currentMarkerCell.column<0||currentMarkerCell.row<0) throw Error("이동한 영역이 맵 경계를 벗어납니다.");
    }
  }
  Object.assign(currentBindingEntry,{column:nextColumnValue,row:nextRowValue});
  return updatedStoryField;
}

export function bindStoryContact(currentStoryField,currentMapView,currentStepData,currentFacilityData,currentNpcId) {
  const currentBindingPath=currentMapView.references[currentStepData.at];
  if(currentStepData.op!==storyOp.interact||currentBindingPath?.[0]!==storyBinding.positions)
    throw Error("이 맵의 행동 위치를 선택하세요.");
  const updatedStoryField=structuredClone(currentStoryField);
  const currentFieldBindings=updatedStoryField.bindings;
  if(!currentFacilityData){
    delete currentFieldBindings.contacts?.[currentStepData.id];
    return updatedStoryField;
  }
  if(currentNpcId&&!currentFacilityData.npcs.some(item=>item.id===currentNpcId))throw Error("시설 소속 NPC를 선택하세요.");
  currentFieldBindings.contacts??={};
  currentFieldBindings.contacts[currentStepData.id]={facilityId:currentFacilityData.facilityId,...(currentNpcId?{npcId:currentNpcId}:{})};
  currentFieldBindings.positions[currentStepData.at]={mapId:currentMapView.mapId,...currentFacilityData.entrance};
  return updatedStoryField;
}

export function placeStoryActor(currentStoryField,currentMapView,currentActorName,currentActorDirection,currentActorCell,currentStorySteps) {
  const updatedStoryField=structuredClone(currentStoryField);
  const currentFieldBindings=updatedStoryField.bindings;
  currentFieldBindings.stages??={};
  const currentStageData=currentFieldBindings.stages[currentMapView.mapId]??={mapId:currentMapView.mapId,anchors:{},paths:{},cast:{}};
  const currentActorAnchor=currentStageData.cast[currentActorName]?.anchor??"actor-"+currentActorName;
  if(Object.hasOwn(currentMapView.references,currentActorAnchor)&&currentMapView.references[currentActorAnchor][0]!==storyBinding.stages)
    throw Error("배우 지점 이름이 기존 목표와 겹칩니다.");
  for(const [actorName,actorPose] of Object.entries(currentStageData.cast)){
    if(actorName!==currentActorName&&currentStageData.anchors[actorPose.anchor].join()===currentActorCell.join())
      throw Error("배우가 다른 배우와 겹칩니다.");
  }
  currentStageData.anchors[currentActorAnchor]=currentActorCell;
  currentStageData.cast[currentActorName]={anchor:currentActorAnchor,direction:currentActorDirection};
  for(const step of currentStorySteps){
    if(step.op===storyOp.moveActor&&step.actor===currentActorName&&currentFieldBindings.positions?.[step.at]?.mapId===currentMapView.mapId)
      currentStageData.paths[step.id]??=[];
  }
  return updatedStoryField;
}
