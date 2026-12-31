import assert from 'node:assert/strict';
import {test} from 'node:test';
import {inspectFieldLayers} from '../../gui/ui/map/field-occlusion.mjs';

function createPixelLayer(displayLayerId, pixelAlphaList, layerOverrideValues = {}) {
  return {id: displayLayerId, kind:'sample', left: -2, top: 10, width: pixelAlphaList.length,
    height: 1, pixels: Uint8Array.from(pixelAlphaList), alpha: 1, ...layerOverrideValues};
}

test('투명 여백과 뒤쪽 건물은 제외하고 같은 깊이의 실제 표시 순서를 유지한다', () => {
  const {measuredLayerRecords: [measuredPropRecord]} = inspectFieldLayers([
    createPixelLayer('house', [255, 255, 255]),
    createPixelLayer('cart', [0, 255, 255], {target: true}),
    createPixelLayer('sign', [255, 0, 255]),
    createPixelLayer('exit', [255], {left: 1}),
  ]);
  assert.equal(measuredPropRecord.coveredRatio, .5);
  assert.deepEqual(measuredPropRecord.coveringLayerAreas, [{id: 'sign', kind:'sample', approximate:false, area: 1}]);
});

test('감쇠한 두 건물의 겹침과 배우 자체의 알파를 분리한다', () => {
  const {measuredLayerRecords: [measuredActorRecord]} = inspectFieldLayers([
    createPixelLayer('actor', [255], {target: true, alpha: .8}),
    createPixelLayer('inn', [255], {alpha: .5}),
    createPixelLayer('shop', [0, 255], {left: -3, alpha: .5}),
  ]);
  assert.equal(measuredActorRecord.coveredRatio, .75);
  assert.equal(measuredActorRecord.visiblePixelArea, .2);
  assert.deepEqual(measuredActorRecord.coveringLayerAreas, [{id:'shop', kind:'sample', approximate:false, area:.5}, {id:'inn', kind:'sample', approximate:false, area:.25}]);
});

test('누락된 그림 뒤와 빈 윤곽은 미판정으로 두고 숨겨진 표식은 제외한다', () => {
  const {measuredLayerRecords, unavailableLayerIds} = inspectFieldLayers([
    createPixelLayer('road', [255], {target: true}),
    {id:'missing'}, {id:'hidden', visible:false},
    createPixelLayer('exit', [255], {target: true}),
    createPixelLayer('empty', [0], {target: true}),
  ]);
  assert.deepEqual(unavailableLayerIds, ['missing']);
  assert.deepEqual(measuredLayerRecords.map(currentLayerRecord => currentLayerRecord.incomplete), [true,false,true]);
});

import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {inspectReviewScene,fieldLayerKinds} from '../../gui/ui/map/field-layer-capture.mjs';

test('실제 회전 검사 핸들러가 야외와 도시 모두 네 시점을 순회하고 실패한 경우도 복원한다', async () => {
  const mapReviewSource = readFileSync(new URL('../../gui/ui/map/block-map-review.js',import.meta.url),'utf8');
  const rotationHandlerSource = mapReviewSource.slice(mapReviewSource.indexOf(' async inspectMapRotations('),mapReviewSource.indexOf(' wallKeys:'));
  for (const isFieldMapReview of [true,false]) {
    const renderedQuarterTurns = [];
    const animationResetRequests = [];
    const reviewHandlerScope = {
      currentMapLoadController:new AbortController(), isFieldMapReview, currentMapRecord:{id:'sample'}, currentCharacterCell:{column:2,row:1},
      currentCameraRotation:2, currentScaleValue:1, currentOffsetX:17,currentOffsetY:23, currentFieldFrame:{}, QUARTER_TURN_DEGREES:90,
      createTownCamera:(_,currentRotationValue)=>({currentTownSurface:{},currentRotationValue}),
      createFieldReviewFrame:()=>({}), currentSharedFieldView:{inspectDisplayedLayers:()=>({})},
      renderSharedReviewMap:(_,options)=>{
        renderedQuarterTurns.push(reviewHandlerScope.currentCameraRotation);
        if(options?.resetReviewAnimations)animationResetRequests.push(reviewHandlerScope.currentCameraRotation);
        options?.actorContacts.push({actor:'hero',occluder:reviewHandlerScope.currentCameraRotation});
      },
    };
    const currentComponentView = runInNewContext('({'+rotationHandlerSource+'})',reviewHandlerScope);
    const records=await currentComponentView.inspectMapRotations();
    assert.deepEqual(Array.from(records,record=>record.actorContacts[0].occluder),[0,1,2,3]);
    assert.deepEqual(Array.from(records,rotationViewRecord=>rotationViewRecord.angle),[0,90,180,270]);
    assert.deepEqual(renderedQuarterTurns,[0,1,2,3,2]);
    reviewHandlerScope.currentCameraRotation=0;
    await currentComponentView.inspectMapRotations();
    assert.deepEqual(animationResetRequests,[0,0]);
    reviewHandlerScope.currentCameraRotation=2;
    await assert.rejects(currentComponentView.inspectMapRotations(async currentReviewAngle=>{
      if(currentReviewAngle===90)throw Error('cancelled');
    }),/cancelled/);
    assert.deepEqual(renderedQuarterTurns.slice(-2),[0,2]);
    const previewOptions={previewOnly:true};
    reviewHandlerScope.currentSharedFieldView.captureReviewFrame=async()=>{
      Object.assign(reviewHandlerScope,{currentScaleValue:.4,currentOffsetX:0,currentOffsetY:0});
      return 'frame-'+reviewHandlerScope.currentCameraRotation;
    };
    animationResetRequests.length=0;
    const previews=await currentComponentView.inspectMapRotations(undefined,previewOptions);
    assert.deepEqual(animationResetRequests,[]);
    assert.deepEqual(Array.from(previews,record=>record.actorContacts[0].occluder),[0,1,2,3]);
    assert.deepEqual(Array.from(previews,record=>record.image),['frame-0','frame-1','frame-2','frame-3']);
    assert.equal(reviewHandlerScope.currentOffsetX,17);
    assert.equal(reviewHandlerScope.currentOffsetY,23);
    assert.equal(reviewHandlerScope.currentScaleValue,1);
    reviewHandlerScope.currentSharedFieldView.captureReviewFrame=async()=>{throw Error('snapshot failed')};
    await assert.rejects(currentComponentView.inspectMapRotations(undefined,previewOptions),/snapshot failed/);
    assert.equal(reviewHandlerScope.currentCameraRotation,2);
    reviewHandlerScope.currentSharedFieldView.inspectDisplayedLayers=()=>{throw Error('missing frame')};
    await assert.rejects(()=>currentComponentView.inspectMapRotations(),/missing frame/);
    assert.deepEqual(renderedQuarterTurns.slice(-2),[0,2]);
    if(!isFieldMapReview)assert.equal(reviewHandlerScope.currentTownCamera.currentRotationValue,2);
  }
});

test('고리와 명패는 각 자식의 표시 여부를 따르고 프레임 누락을 가림 없음으로 세지 않는다', () => {
  const displayedRingSprite={visible:true,alpha:.4};
  const hiddenLabelContainer={visible:false,alpha:1};
  const exitMarkerContainer={visible:true,alpha:1,list:[displayedRingSprite,hiddenLabelContainer]};
  const registeredSceneLayers=new WeakMap([[exitMarkerContainer,{id:'south',kind:fieldLayerKinds.exit}]]);
  const reviewFieldScene={children:{list:[exitMarkerContainer],depthSort(){}}};
  assert.deepEqual(inspectReviewScene(reviewFieldScene,registeredSceneLayers,[]).unavailableLayerIds,['south']);
  exitMarkerContainer.alpha=0;
  assert.deepEqual(inspectReviewScene(reviewFieldScene,registeredSceneLayers,[]).unavailableLayerIds,[]);
});

test('도시 포장과 야외 흙길·돌길을 도로 검사에 포함하고 물과 잔디는 제외한다', () => {
  const fieldViewSource=readFileSync(new URL('../../gui/ui/map/field-map-view.js',import.meta.url),'utf8');
  const terrainSourceStart=fieldViewSource.indexOf('const reviewTerrain =');
  const terrainSourceEnd=fieldViewSource.indexOf('const connectedTerrain =');
  const roadSurfaceNames=runInNewContext(fieldViewSource.slice(terrainSourceStart,terrainSourceEnd)+'reviewRoadSurfaces');
  assert.deepEqual([...roadSurfaceNames].sort(),['dirt-road','paving','road','stone-road']);
});

test('같은 위치의 도로 윗면들은 서로 가리지 않고 앞쪽 물체에만 영향을 받는다', () => {
  const roadLayerRecords=[createPixelLayer('road',[255,255]),createPixelLayer('bridge',[255,255])];
  const frontLayerRecords=[createPixelLayer('tree',[255,0]),createPixelLayer('outside',[255,255],{top:11})];
  const {roadCoverRecords}=inspectFieldLayers(frontLayerRecords,roadLayerRecords);
  for(const [roadLayerIndex,currentRoadLayer] of roadLayerRecords.entries()){
    const {measuredLayerRecords}=inspectFieldLayers([{...currentRoadLayer,target:true},...frontLayerRecords]);
    assert.deepEqual(roadCoverRecords[roadLayerIndex],measuredLayerRecords[0]);
    assert.equal(roadCoverRecords[roadLayerIndex].coveredRatio,.5);
  }
});

test('돌담 모서리는 공용 렌더러가 반환한 회전별 이미지를 한 번만 검사한다', () => {
  const fieldViewSource=readFileSync(new URL('../../gui/ui/map/field-map-view.js',import.meta.url),'utf8');
  const decorationLoopSource=fieldViewSource.slice(fieldViewSource.indexOf('for(const object of scenery){'),
    fieldViewSource.indexOf('for(const currentBuildingRecord of currentMapRecord.buildings)'));
  for(const cameraQuarterTurns of [0,1,2,3]){
    const curvedWallImage={rotation:cameraQuarterTurns};
    const wallSourceRecord={id:'wall',position:{column:23,row:11}};
    const registeredWallLayers=[];
    runInNewContext(decorationLoopSource,{
      scenery:[wallSourceRecord],currentFieldScene:{},currentMapRecord:{},currentViewSettings:{rotation:cameraQuarterTurns},
      currentTileDimensions:{},options:{},fieldLayerKinds,
      currentProjectPosition:()=>({}),resolveFieldSceneryDepth:()=>1,
      drawCourtyardBend:(_scene,_map,_object,_objects,_center,_dimensions,currentCameraRotation)=>{
        assert.equal(currentCameraRotation,cameraQuarterTurns);
        return curvedWallImage;
      },
      registerReviewLayer:(currentLayerImage,currentLayerSource)=>registeredWallLayers.push([currentLayerImage,currentLayerSource.id]),
    });
    assert.deepEqual(registeredWallLayers,[[curvedWallImage,'wall']]);
  }
});

test('도로 그림과 출구 연결 재질은 기능 도로·행 경계·끊어진 그림과 구분한다', async () => {
  const {collectGroundEvidence}=await import('../../gui/ui/map/field-layer-capture.mjs');
  const terrainMapRecord={
    columns:4,rows:2,terrainCodes:{g:'grass',r:'road'},terrainRows:['gggg','ggrg'],
    connections:[{column:3,row:0},{column:3,row:1}],
    groundOverrides:['sand','route','sand','sand','sand','sand','route','sand'].map((textureKey,cellIndexValue)=>({
      position:{column:cellIndexValue%4,row:Math.floor(cellIndexValue/4)},textureKey,
    })),
  };
  const visualGroundCells=collectGroundEvidence(terrainMapRecord,
    {slab:{source:'assets/tiles/terrain/road/slab.png'},sand:{source:'assets/tiles/terrain/non-road/sand.png'}},
    {route:'slab'},new Set(['road']));
  assert.deepEqual([...visualGroundCells.keys()].sort(),[1,2,3,7]);
  assert.equal(visualGroundCells.get(1).kind,'roadImage');
  assert.equal(visualGroundCells.get(3).kind,'exitMaterial');
});
