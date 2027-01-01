import {fieldLayerKinds,inspectReviewScene,collectGroundEvidence} from './field-layer-capture.mjs';
import {orientMapReviewActor} from './field-map-renderer.js';
import {gameSurfacePolicy,applyTerrainAmbientTint,mountTerrainEffectLayer} from './vendor/field-renderer/__FIELD_RENDERER_VERSION__/field-renderer.mjs';
import {createTownTerrainBlend,resolveCityTileTextures,resolveTownGroundFrame,resolveReedFrameForMap,drawWaypoint,updateWaypointLabels,resolveFieldTileTextures,collectTerrainTextureSources,createTerrainAtlas,TERRAIN_ATLAS,drawCityBuildingSprite,resolveCityGroundDepth,TERRAIN_DEPTH,mapAnnotationDepth,resolveMapTileSize,resolveGrassFrameForMap,resolvePavingFrameForMap,selectFieldRoadFrame} from './vendor/field-renderer/__FIELD_RENDERER_VERSION__/town-renderer.mjs';
import {GAME_EFFECT_KEYS,GAME_TOWER_TEXTURE,RENDER_DATA,MAP_BUFFER_WIDTH,MAP_BUFFER_HEIGHT,drawActorContactShadow,roadConnections,waterConnections} from './vendor/field-renderer/__FIELD_RENDERER_VERSION__/game-render-profile.mjs';
import {drawCliffs,addCliffWallPatterns,drawCityDetails,gardenDecorationDisplay,gardenHouseDisplay,drawGardenTile,drawCourtyardBend,BACKDROP_KEY,createBackdrop,fitMapBackdrop,MAP_BACKGROUND_COLOR} from './vendor/field-renderer/__FIELD_RENDERER_VERSION__/town-renderer.mjs';
import {projectSurfaceCell} from './vendor/field-renderer/__FIELD_RENDERER_VERSION__/field-renderer.mjs';
import * as Phaser from './vendor/field-renderer/__FIELD_RENDERER_VERSION__/phaser.mjs';
import {FIELD_TILE_BOUNDARY_ALPHA,FIELD_RENDER_METRICS,updateFieldActorOcclusion,resolveGuardDisplayPlacement,projectGuardDisplayCenter,GUARD_CENTER_FOOTPRINT_SIZE,drawTownMaterialEdges,drawFieldCellObjects,drawFieldSceneryObject,resolveFieldSceneryPlacement,resolveFieldSceneryDepth,resolveFieldSurfaceDepth,drawFieldAuraPanel,drawFieldMeshBoundary,buildFieldBoundaryPanels,rotateSurfacePosition} from './vendor/field-renderer/__FIELD_RENDERER_VERSION__/field-renderer.mjs';

const reviewTerrain = Object.freeze({
 road: 'road', dirtRoad:'dirt-road', stoneRoad:'stone-road', water: 'water', reedBed: 'reed-bed', paving: 'paving', grass: 'grass',
});
const reviewRoadSurfaces=new Set([reviewTerrain.road,reviewTerrain.dirtRoad,reviewTerrain.stoneRoad,reviewTerrain.paving]);
const connectedTerrain = new Set([reviewTerrain.road, reviewTerrain.water]);
const reviewObject = Object.freeze({ wardTower: 'ward-tower', decoration: 'decoration' });
const actorFacing = Object.freeze({ left: 'left', right: 'right' });
const WALK_CLIP = 'walk';


const FIELD_REVIEW_ACTOR_DEPTH=TERRAIN_DEPTH.actor;
const MAP_HOVER_OVERLAY_COLOR=0x66ccff;
const MAP_HOVER_OVERLAY_ALPHA=0.22;
const MAP_HOVER_BORDER_WIDTH=2;
const MAP_HOVER_LABEL_STYLE={fontFamily:'sans-serif',fontSize:'14px',color:'#ffffff',backgroundColor:'#20252b',padding:{x:5,y:3}};
const MAP_HOVER_LABEL_OFFSET=8;
const MAP_HOVER_OVERLAY_DEPTH=1000000000;
const FIELD_REVIEW_TOWER_DEPTH=TERRAIN_DEPTH.overlay;
const FIELD_REVIEW_TERRAIN_CACHE=new WeakMap();

const TILE_BOUNDARY_LINE_COLOR=0xffe4a0;
function drawReviewTileBoundary(currentSceneObject,currentCenterPoint,currentTileWidth,currentTileHeight,currentSurfaceDepth){
 const currentBoundaryGraphic=currentSceneObject.add.graphics().setDepth(currentSurfaceDepth);
 currentBoundaryGraphic.lineStyle(1,TILE_BOUNDARY_LINE_COLOR,FIELD_TILE_BOUNDARY_ALPHA);
 currentBoundaryGraphic.beginPath();
 currentBoundaryGraphic.moveTo(currentCenterPoint.x,currentCenterPoint.y-currentTileHeight/2);
 currentBoundaryGraphic.lineTo(currentCenterPoint.x+currentTileWidth/2,currentCenterPoint.y);
 currentBoundaryGraphic.lineTo(currentCenterPoint.x,currentCenterPoint.y+currentTileHeight/2);
 currentBoundaryGraphic.lineTo(currentCenterPoint.x-currentTileWidth/2,currentCenterPoint.y);
 currentBoundaryGraphic.closePath();currentBoundaryGraphic.strokePath();
 return currentBoundaryGraphic;
}

const BLOCKED_REVIEW_OVERLAY_DEPTH=100000000;
const BLOCKED_REVIEW_AREA_COLOR=0xffffff;
const BLOCKED_REVIEW_HATCH_SPACING=20;
const BLOCKED_REVIEW_HATCH_WIDTH=2;
const BLOCKED_REVIEW_EDGE_WIDTH=5;
const BLOCKED_REVIEW_DASH_LENGTH=10;
const BLOCKED_REVIEW_DASH_GAP=6;
function drawReviewDashedBoundary(currentOverlayGraphic,currentFirstPoint,currentLastPoint){
 const currentDeltaX=currentLastPoint.x-currentFirstPoint.x,currentDeltaY=currentLastPoint.y-currentFirstPoint.y;
 const currentEdgeLength=Math.hypot(currentDeltaX,currentDeltaY);
 currentOverlayGraphic.lineStyle(BLOCKED_REVIEW_EDGE_WIDTH,BLOCKED_REVIEW_AREA_COLOR,1);
 for(let currentDashOffset=0;currentDashOffset<currentEdgeLength;currentDashOffset+=BLOCKED_REVIEW_DASH_LENGTH+BLOCKED_REVIEW_DASH_GAP){
  const currentEndOffset=Math.min(currentDashOffset+BLOCKED_REVIEW_DASH_LENGTH,currentEdgeLength);
  currentOverlayGraphic.beginPath();currentOverlayGraphic.moveTo(currentFirstPoint.x+currentDeltaX*currentDashOffset/currentEdgeLength,currentFirstPoint.y+currentDeltaY*currentDashOffset/currentEdgeLength);
  currentOverlayGraphic.lineTo(currentFirstPoint.x+currentDeltaX*currentEndOffset/currentEdgeLength,currentFirstPoint.y+currentDeltaY*currentEndOffset/currentEdgeLength);currentOverlayGraphic.strokePath();
 }
}
function drawReviewBlockedAreas(currentSceneObject,currentMapRecord,currentProjectCell,currentTileWidth,currentTileHeight){
 const currentBlockedPositions=new Map((currentMapRecord.blocked??[]).map(currentCellPosition=>[`${currentCellPosition.column},${currentCellPosition.row}`,currentCellPosition]));
 for(const currentObjectRecord of currentMapRecord.objects??[]){
  for(let currentColumnOffset=1;currentColumnOffset<(currentObjectRecord.groundFootprintColumns??1)-1;currentColumnOffset++)for(let currentRowOffset=1;currentRowOffset<(currentObjectRecord.groundFootprintRows??1)-1;currentRowOffset++){
   const currentCellPosition={column:currentObjectRecord.position.column+currentColumnOffset,row:currentObjectRecord.position.row+currentRowOffset};
   currentBlockedPositions.set(`${currentCellPosition.column},${currentCellPosition.row}`,currentCellPosition);
  }
 }
 const currentOverlayGraphic=currentSceneObject.add.graphics().setDepth(BLOCKED_REVIEW_OVERLAY_DEPTH);
 currentOverlayGraphic.lineStyle(BLOCKED_REVIEW_HATCH_WIDTH,BLOCKED_REVIEW_AREA_COLOR,1);
 for(const currentCellPosition of currentBlockedPositions.values()){
  const currentCenterPoint=currentProjectCell(currentCellPosition);
  if(!currentCenterPoint)continue;
  // 다이아몬드의 두 평행 변 사이에 선을 보간해 타일 밖으로 빗금이 새지 않게 한다.
  for(let currentHatchOffset=BLOCKED_REVIEW_HATCH_SPACING/2;currentHatchOffset<currentTileWidth;currentHatchOffset+=BLOCKED_REVIEW_HATCH_SPACING){
   const currentHatchRatio=currentHatchOffset/currentTileWidth;
   currentOverlayGraphic.beginPath();
   currentOverlayGraphic.moveTo(currentCenterPoint.x-currentTileWidth/2+currentHatchRatio*currentTileWidth/2,currentCenterPoint.y-currentHatchRatio*currentTileHeight/2);
   currentOverlayGraphic.lineTo(currentCenterPoint.x+currentHatchRatio*currentTileWidth/2,currentCenterPoint.y+currentTileHeight/2-currentHatchRatio*currentTileHeight/2);
   currentOverlayGraphic.strokePath();
  }
 }
 for(const currentObjectRecord of currentMapRecord.objects??[]){
  if(currentObjectRecord.groundFootprintColumns!==3||currentObjectRecord.groundFootprintRows!==2)continue;
  const currentFirstPoint=currentProjectCell({column:currentObjectRecord.position.column+1,row:currentObjectRecord.position.row});
  const currentSecondPoint=currentProjectCell({column:currentObjectRecord.position.column+1,row:currentObjectRecord.position.row+1});
  if(!currentFirstPoint||!currentSecondPoint)continue;
  const currentMiddlePoint={x:(currentFirstPoint.x+currentSecondPoint.x)/2,y:(currentFirstPoint.y+currentSecondPoint.y)/2};
  drawReviewDashedBoundary(currentOverlayGraphic,{x:currentMiddlePoint.x-currentTileWidth/4,y:currentMiddlePoint.y-currentTileHeight/4},{x:currentMiddlePoint.x+currentTileWidth/4,y:currentMiddlePoint.y+currentTileHeight/4});
 }
}

function readReviewConnectionMask(currentCellPosition,currentMapRecord,currentTerrainName,currentRotationValue){
 let currentTerrainCache=FIELD_REVIEW_TERRAIN_CACHE.get(currentMapRecord);
 if(!currentTerrainCache){currentTerrainCache=new Map();FIELD_REVIEW_TERRAIN_CACHE.set(currentMapRecord,currentTerrainCache);}
 let currentTerrainCells=currentTerrainCache.get(currentTerrainName);
 if(!currentTerrainCells){
 currentTerrainCells=new Set();
 for(let currentRowIndex=0;currentRowIndex<currentMapRecord.terrainRows.length;currentRowIndex++){
  const currentTerrainRow=currentMapRecord.terrainRows[currentRowIndex];
  for(let currentColumnIndex=0;currentColumnIndex<currentTerrainRow.length;currentColumnIndex++){
   if(currentMapRecord.terrainCodes[currentTerrainRow[currentColumnIndex]]===currentTerrainName)currentTerrainCells.add(currentColumnIndex+','+currentRowIndex);
  }
 }
 currentTerrainCache.set(currentTerrainName,currentTerrainCells);
 }
 let currentConnectionMask=(currentTerrainName===reviewTerrain.road?roadConnections:waterConnections)(currentCellPosition,currentMapRecord,currentTerrainCells);
 for(let currentTurnIndex=0;currentTurnIndex<currentRotationValue;currentTurnIndex++)currentConnectionMask=((currentConnectionMask<<1)&15)|(currentConnectionMask>>3);
 return currentConnectionMask;
}

export function resolveReviewTownFrame(currentMapRecord,currentTerrainName,currentCellPosition,currentConnectionMask){
 switch (currentTerrainName) {
  case reviewTerrain.water: return `water-${currentConnectionMask}`;
  case reviewTerrain.road: return selectFieldRoadFrame(currentConnectionMask, currentCellPosition, true, currentMapRecord.id);
  case reviewTerrain.reedBed: return resolveReedFrameForMap(currentMapRecord.id);
  case reviewTerrain.paving: return resolvePavingFrameForMap(currentMapRecord.id);
  case reviewTerrain.grass: return resolveGrassFrameForMap(currentMapRecord.id);
  default: return resolveTownGroundFrame(currentMapRecord.id, currentTerrainName);
 }
}

const MAP_EXPORT_MAXIMUM_EDGE=4096;
const MAP_EXPORT_WORLD_PADDING=80;
const MAP_EXPORT_TIMEOUT_MS=15000;

function readReviewViewportSize(currentMapCanvas){
 const currentViewportBounds=currentMapCanvas.parentElement.getBoundingClientRect();
 // 4:3 검수 화면은 게임 버퍼와 일치시키고 다른 비율은 축별 왜곡 없이 맞춘다.
 const scale=Math.min(MAP_BUFFER_WIDTH/currentViewportBounds.width,MAP_BUFFER_HEIGHT/currentViewportBounds.height);
 const currentPixelWidth=Math.round(currentViewportBounds.width*scale);
 const currentPixelHeight=Math.round(currentViewportBounds.height*scale);
 if(!Number.isFinite(currentPixelWidth)||!Number.isFinite(currentPixelHeight)||currentPixelWidth<=0||currentPixelHeight<=0)throw Error('맵 표시 영역 크기가 유효하지 않습니다. 화면을 펼친 뒤 새로고침하세요.');
 return {width:currentPixelWidth,height:currentPixelHeight,scale};
}
function resizeReviewViewport(currentFieldGame,currentMapCanvas){
 const currentViewportSize=readReviewViewportSize(currentMapCanvas);
 if(currentFieldGame.scale.width!==currentViewportSize.width||currentFieldGame.scale.height!==currentViewportSize.height)currentFieldGame.scale.resize(currentViewportSize.width,currentViewportSize.height);
 currentMapCanvas.style.width='100%';currentMapCanvas.style.height='100%';
 return currentViewportSize.scale;
}

/** 화면 컨트롤·에셋 로딩은 어댑터, 면·UV·탑·오러 그리기는 공용 라이브러리가 소유한다. */
const SAFE_TEXTURE_PREFIX = 'safe-';

function registerReviewImages(currentFieldScene, reviewImageRecords, textureNamePrefix = '') {
  for (const [reviewTextureName, reviewTextureImage] of Object.entries(reviewImageRecords)) {
    currentFieldScene.textures.addImage(textureNamePrefix + reviewTextureName, reviewTextureImage);
  }
}

// 검수 화면의 장면 객체는 도시 교체 때 일괄 폐기한다.
function retainTownObject(currentSceneObject){return currentSceneObject;}

export async function createSharedFieldReview(currentMapCanvas,currentTextureImages,currentCharacterImage,currentCharacterRecord,currentGuardImages,currentSafeImages,currentTextureRecords=null,currentSelectedGameKeys={},currentFieldMapMode=false,signal){
 signal?.throwIfAborted();
 let currentFieldScene;
 let currentHoverGraphic=null;
 let currentHoverLabel=null;
 let currentResolveReady;
 let currentRejectReady;
 const registeredSceneLayers=new WeakMap();
 // 결과에는 장면이 폐기된 뒤에도 읽을 수 있는 식별자만 남긴다.
 function describeReviewObject(object){
  const source=registeredSceneLayers.get(object);
  return [source?.id,object.texture?.key].filter(Boolean).join(' · ') || object.type;
 }
 function updateReviewOcclusion(actorContacts){
  if(!actorContacts)return updateFieldActorOcclusion(currentFieldScene);
  updateFieldActorOcclusion(currentFieldScene,{
   onActorOccluded(occluder,actor){
    actorContacts.push({occluder:describeReviewObject(occluder),actor:describeReviewObject(actor)});
   }
  });
 }
 function registerReviewLayer(sceneLayerResult,layerSourceRecord){
  for(const currentLayerImage of [sceneLayerResult].flat()){
   if(currentLayerImage)registeredSceneLayers.set(currentLayerImage,layerSourceRecord);
  }
 }
 let currentReviewDisposed=false;
 let currentExportInProgress=false;
 const currentReadyPromise=new Promise((currentResolveValue,currentRejectValue)=>{currentResolveReady=currentResolveValue;currentRejectReady=currentRejectValue;});
 const currentInitialSize=readReviewViewportSize(currentMapCanvas);
 let bufferScale=currentInitialSize.scale;
 const currentFieldGame=new Phaser.Game({type:Phaser.WEBGL,canvas:currentMapCanvas,width:currentInitialSize.width,height:currentInitialSize.height,scale:{mode:Phaser.Scale.NONE,zoom:1/bufferScale},render:{antialias:true,pixelArt:false,roundPixels:false},backgroundColor:MAP_BACKGROUND_COLOR,banner:false,audio:{noAudio:true},input:{mouse:false,touch:false,keyboard:false},scene:{create(){currentFieldScene=this;currentResolveReady();}}});
 function disposeSharedFieldReview(){
  if(currentReviewDisposed)return;
  currentReviewDisposed=true;
  signal?.removeEventListener('abort',disposeSharedFieldReview);
  window.removeEventListener('pagehide',disposeSharedFieldReview);
  currentFieldGame.destroy(false);
  currentRejectReady(Error('맵 검수 화면이 닫혔습니다.'));
 }
 signal?.addEventListener('abort',disposeSharedFieldReview,{once:true});
 window.addEventListener('pagehide',disposeSharedFieldReview,{once:true});
 try{
 await currentReadyPromise;
 if(currentReviewDisposed)throw Error('맵 검수 화면이 닫혔습니다.');
 currentMapCanvas.style.width='100%';currentMapCanvas.style.height='100%';
 registerReviewImages(currentFieldScene, currentTextureImages);
 registerReviewImages(currentFieldScene, currentGuardImages);
 registerReviewImages(currentFieldScene, currentSafeImages, SAFE_TEXTURE_PREFIX);
 const currentCharacterTexture=currentFieldScene.textures.addImage('review-character',currentCharacterImage);
 const currentFrameRectangle=currentCharacterRecord.frame.rect;
 currentCharacterTexture.add('review-frame',0,currentFrameRectangle.x,currentFrameRectangle.y,currentFrameRectangle.width,currentFrameRectangle.height);
 const walk=currentCharacterRecord.walk;
 if(walk){
  const texture=currentFieldScene.textures.addImage('review-walk',walk.sheet);
  for(const {frameId,rect} of walk.frames)texture.add(frameId,0,rect.x,rect.y,rect.width,rect.height);
 }
 let currentRenderSignature='';
 let renderedWalls;
 const terrainObjects=new Map();
 let currentIndexedFieldFrame=null,currentCellsByPosition=new Map();
 let currentFieldActorSignature='';
 let currentFieldActorObjects=[];
 let currentTownMapSignature='';
 let currentAppliedBuildingTextures=new Set();
 let currentTownActorSignature='';
 let currentTownActorObjects=[];
 let currentTownMeshObjects=[];
 let currentTownWaypointObjects=[];
 let currentFieldWaypointObjects=[];
 if(currentTextureRecords){
  for(const [currentGameTexture,currentCatalogKey] of Object.entries(currentSelectedGameKeys)){
   const currentTextureImage=currentTextureImages[currentCatalogKey];
   if(!currentTextureImage)throw Error('선택 맵 이미지가 없습니다: '+currentGameTexture);
   if(!currentFieldScene.textures.exists(currentGameTexture))currentFieldScene.textures.addImage(currentGameTexture,currentTextureImage);
  }
  if(!currentFieldMapMode)createTerrainAtlas(currentFieldScene,new Set(Object.keys(currentSelectedGameKeys)));
 }
 function drawSharedReviewActor(currentActorPoint,currentActorDepth,currentAmbientSurface,actor,drawActor){
  const walking=walk&&actor?.clip===WALK_CLIP;
  const frame=walking?walk.frames[Math.floor(actor.frameMs*walk.fps/1000)%walk.frames.length]:currentCharacterRecord.frame;
  const currentCharacterAnchor=frame.anchor;
  const currentShadowGraphic=currentFieldScene.add.graphics().setDepth(currentActorDepth);
  drawActorContactShadow(currentShadowGraphic,currentActorPoint);
  const storySprite=actor&&drawActor?.(currentFieldScene,actor,currentActorPoint.x,currentActorPoint.y,currentCharacterRecord.displayHeight);
  const currentCharacterSprite=storySprite?.setDepth(currentActorDepth+.01)??currentFieldScene.add.image(currentActorPoint.x,currentActorPoint.y,walking?'review-walk':'review-character',walking?frame.frameId:'review-frame').setOrigin(currentCharacterAnchor.x/frame.rect.width,currentCharacterAnchor.y/frame.rect.height).setScale(currentCharacterRecord.displayHeight/currentCharacterRecord.bodyHeight).setDepth(currentActorDepth+.01);
  applyTerrainAmbientTint(currentCharacterSprite,currentAmbientSurface);
  currentCharacterSprite.setData(RENDER_DATA.actorVisible,true);
  if(!storySprite&&(walking?actor.direction===actorFacing.left:actor?.direction===actorFacing.right))currentCharacterSprite.setFlipX(true);
  return currentCharacterSprite;
 }
 function drawStoryFrameActors(currentViewSettings,currentMapRecord,lookup,depth){
     // 지도 축소 시에도 이름표 글자와 간격은 화면 픽셀 기준으로 유지한다.
     const unit=1/currentViewSettings.scale;
     const labels=[];
     function label(point,text){
      const node=currentFieldScene.add.text(point.x,point.y,text,{
       fontSize:'13px',fontStyle:'bold',color:'#fff',backgroundColor:'#092732',
       resolution:bufferScale,padding:{x:5,y:3}
      }).setOrigin(.5,1).setScale(unit).setDepth(1e8);
      const width=node.displayWidth,height=node.displayHeight;
      for(const other of labels.slice().sort((a,b)=>b.y-a.y)){
       if(Math.abs(other.x-node.x)<(other.width+width)/2+2*unit &&
          node.y>other.y-other.height-2*unit && node.y-height<other.y+2*unit){
        node.y=other.y-other.height-2*unit;
       }
      }
      labels.push({x:node.x,y:node.y,width,height});
     }
     const positions=currentViewSettings.storyFrame.actors.map(actor=>{
      const a=lookup(actor.cell),b=actor.to?lookup(actor.to):a;
      const mix=(x,y)=>x+(y-x)*(actor.progress||0);
      const point={x:mix(a.center.x,b.center.x),y:mix(a.center.y,b.center.y)};
      return {point,actor,depthValue:mix(depth(a),depth(b)),left:b.center.x<a.center.x};
     });
     for(const {actor,point,depthValue,left} of positions){
      drawSharedReviewActor(point,depthValue,currentMapRecord,actor.to?{...actor,direction:left?actorFacing.left:actorFacing.right}:actor,currentViewSettings.storyFrame.drawActor);
      const tag={x:point.x,y:point.y-currentCharacterRecord.displayHeight-5};
      for(const other of positions){
       if(Math.abs(other.point.x-tag.x)<40)tag.y=Math.min(tag.y,other.point.y-currentCharacterRecord.displayHeight-5);
      }
      label(tag,actor.name);
     }
     for(const [name,cell] of Object.entries(currentViewSettings.storyFrame.markers||{})){
      const record=cell&&lookup(cell);
      if(record&&!positions.some(({point})=>Math.abs(point.x-record.center.x)<48&&Math.abs(point.y-record.center.y)<100))label(record.center,name);
     }
 }
 // Phaser의 worldView와 지면 표시 범위가 일치하도록 카메라 중심을 기준으로 좌상단 좌표를 맞춘다.
 // 배경은 지형과 함께 다시 만들고 검수 카메라는 전체 보기와 자유 이동을 유지한다.
 function drawMapBackdrop(map,project){
  const camera=currentFieldScene.cameras.main;
  const image=createBackdrop(currentFieldScene);
  const {scrollX,scrollY}=camera;
  fitMapBackdrop(image,camera,map,resolveMapTileSize(map),project,map.id);
  // Phaser의 setBounds가 즉시 보정한 스크롤을 검수 좌표로 되돌린다.
  camera.removeBounds().setScroll(scrollX,scrollY);
 }
 function alignReviewCamera(camera,zoom,left,top){
  camera.setZoom(zoom).centerOn(left+camera.width/(2*zoom),top+camera.height/(2*zoom));
 }
 function updateSharedReviewCamera(currentViewSettings){
  if(currentExportInProgress)return;
  bufferScale=resizeReviewViewport(currentFieldGame,currentMapCanvas);
  const {scale,offsetX,offsetY}=currentViewSettings;
  alignReviewCamera(currentFieldScene.cameras.main,scale*bufferScale,-offsetX/scale,-offsetY/scale);
 }
 function drawTemporaryBillboard(currentPreview,currentMapRecord,currentCenter,currentOptions){
  if(!currentPreview)return;
  const currentRecord={id:'review-temporary-billboard',kind:reviewObject.decoration,textureKey:currentPreview.textureKey,position:{column:currentPreview.column,row:currentPreview.row},tileAnchor:'center',anchorX:.5,anchorY:1,displayHeight:currentPreview.displayHeight};
  if(currentPreview.properties)Object.assign(currentRecord,currentPreview.properties,{billboardAnchorMode:'tile-intersection',shadowCoordinateVersion:2,shadowSizeVersion:2});
  const currentPlacement=resolveFieldSceneryPlacement(currentRecord,currentCenter,currentOptions);
  drawFieldSceneryObject(currentFieldScene,currentRecord,currentPlacement.screen,resolveFieldSceneryDepth(currentRecord,currentMapRecord,currentOptions),'safe-tower',{...currentOptions,shadowSurface:currentMapRecord});
 }

 return {
  inspectDisplayedLayers(currentMapRecord,currentReviewFrame){
   const projectedRoadCells=[];
   const visualGroundCells=collectGroundEvidence(currentMapRecord,currentTextureRecords,currentSelectedGameKeys,reviewRoadSurfaces);
   for(const {cell,faces} of currentReviewFrame.cells){
    const currentTerrainName=currentMapRecord.terrainCodes[currentMapRecord.terrainRows[cell.row][cell.column]];
    const groundLayerEvidence=visualGroundCells.get(cell.row*currentMapRecord.columns+cell.column);
    if(!groundLayerEvidence && !reviewRoadSurfaces.has(currentTerrainName))continue;
    for(const currentSurfaceFace of faces){
     if(currentSurfaceFace.top)projectedRoadCells.push({position:cell,points:currentSurfaceFace.points,...groundLayerEvidence});
    }
   }
   if(currentReviewDisposed)throw Error('맵 검수 화면이 닫혔습니다.');
   const sceneCaptureResult=inspectReviewScene(currentFieldScene,registeredSceneLayers,projectedRoadCells);
   const measuredSourceIds=new Set(sceneCaptureResult.measuredLayerRecords.map(currentLayerRecord=>currentLayerRecord.id));
   // 특수 장식이나 대체 그림이 등록 경로에서 빠졌을 때 빈 결과를 정상으로 기록하지 않는다.
   const expectedSceneObjects=[...(currentMapRecord.objects??[]),...(currentMapRecord.buildings??[]),
    ...(currentMapRecord.connections??[]),{id:fieldLayerKinds.actor}];
   const missingSourceIds=expectedSceneObjects.map(currentSourceRecord=>currentSourceRecord.id)
    .filter(currentSourceId=>!currentSourceId||!measuredSourceIds.has(currentSourceId));
   return {...sceneCaptureResult,missingSourceIds};
  },
  // WebGL 버퍼가 비워지기 전에 실제 한 프레임을 읽는다. 원본 해상도는 유지한다.
  captureReviewFrame(){
   return new Promise((resolveFrame,rejectFrame)=>{
    const renderEvent=Phaser.Core.Events.POST_RENDER;
    const frameTimeout=setTimeout(()=>{
     currentFieldGame.events.off(renderEvent,readRenderedFrame);
     rejectFrame(Error('지도 화면을 가져오지 못했습니다. 다시 시도하세요.'));
    },MAP_EXPORT_TIMEOUT_MS);
    function readRenderedFrame(){
     clearTimeout(frameTimeout);
     try{
      if(currentReviewDisposed)throw Error('맵 검수 화면이 닫혔습니다.');
      const frameSource=currentMapCanvas.toDataURL('image/png');
      if(frameSource==='data:,')throw Error('지도 화면의 크기를 확인하세요.');
      resolveFrame(frameSource);
     }catch(captureError){rejectFrame(captureError);}
    }
    currentFieldGame.events.once(renderEvent,readRenderedFrame);
   });
  },
  async exportWholeMapImage(currentGroundPoints){
   if(currentHoverGraphic?.scene)currentHoverGraphic.destroy();
   currentHoverGraphic=null;
   if(currentHoverLabel?.scene)currentHoverLabel.destroy();
   currentHoverLabel=null;
   if(currentExportInProgress)throw Error('이미지를 내보내는 중입니다. 완료 후 다시 시도하세요.');
   if(currentReviewDisposed)throw Error('맵 검수 화면이 닫혔습니다.');
   const currentCameraObject=currentFieldScene.cameras.main;
   const currentCameraState={width:currentFieldGame.scale.width,height:currentFieldGame.scale.height,zoom:currentCameraObject.zoom,x:currentCameraObject.scrollX,y:currentCameraObject.scrollY};
   const currentExtentPoints=[...currentGroundPoints];
   for(const currentSceneObject of currentFieldScene.children.list){
    // 풍경은 함께 그리되 내보내기 범위는 기존 지형과 개체에 맞춘다.
    if(currentSceneObject.texture?.key===BACKDROP_KEY)continue;
    if(!currentSceneObject.visible||typeof currentSceneObject.getBounds!=='function')continue;
    const currentObjectBounds=currentSceneObject.getBounds();
    currentExtentPoints.push({x:currentObjectBounds.left,y:currentObjectBounds.top},{x:currentObjectBounds.right,y:currentObjectBounds.bottom});
   }
   const currentMinimumX=Math.min(...currentExtentPoints.map(currentPointValue=>currentPointValue.x))-MAP_EXPORT_WORLD_PADDING;
   const currentMinimumY=Math.min(...currentExtentPoints.map(currentPointValue=>currentPointValue.y))-MAP_EXPORT_WORLD_PADDING;
   const currentWorldWidth=Math.max(...currentExtentPoints.map(currentPointValue=>currentPointValue.x))-currentMinimumX+MAP_EXPORT_WORLD_PADDING;
   const currentWorldHeight=Math.max(...currentExtentPoints.map(currentPointValue=>currentPointValue.y))-currentMinimumY+MAP_EXPORT_WORLD_PADDING;
   const currentExportScale=Math.min(1,MAP_EXPORT_MAXIMUM_EDGE/Math.max(currentWorldWidth,currentWorldHeight));
   currentExportInProgress=true;
   try{
    currentFieldGame.scale.resize(Math.ceil(currentWorldWidth*currentExportScale),Math.ceil(currentWorldHeight*currentExportScale));
    alignReviewCamera(currentCameraObject,currentExportScale,currentMinimumX,currentMinimumY);
    updateWaypointLabels(currentFieldScene,currentFieldWaypointObjects);
    return await new Promise((resolveExportImage,rejectExportImage)=>{
     const currentExportTimeout=setTimeout(()=>rejectExportImage(Error('이미지 내보내기 시간이 초과되었습니다. 다시 시도하세요.')),MAP_EXPORT_TIMEOUT_MS);
     currentFieldGame.renderer.snapshot(currentSnapshotImage=>{
      clearTimeout(currentExportTimeout);
      if(!currentSnapshotImage?.src){rejectExportImage(Error('맵 이미지 생성에 실패했습니다.'));return;}
      resolveExportImage(currentSnapshotImage);
     },'image/png');
    });
   }finally{
    currentFieldGame.scale.resize(currentCameraState.width,currentCameraState.height);
    currentCameraObject.setZoom(currentCameraState.zoom).setScroll(currentCameraState.x,currentCameraState.y);
    updateWaypointLabels(currentFieldScene,currentFieldWaypointObjects);
    currentMapCanvas.style.width='100%';currentMapCanvas.style.height='100%';
    currentExportInProgress=false;
   }
  },
  showEditorHover(currentTargetRecord){
   if(currentHoverGraphic?.scene)currentHoverGraphic.destroy();
   currentHoverGraphic=null;
   if(currentHoverLabel?.scene)currentHoverLabel.destroy();
   currentHoverLabel=null;
   if(!currentTargetRecord)return;
   const currentTargetPoints=currentTargetRecord.points;
   currentHoverGraphic=currentFieldScene.add.graphics().setDepth(MAP_HOVER_OVERLAY_DEPTH);
   currentHoverGraphic.lineStyle(MAP_HOVER_BORDER_WIDTH/currentFieldScene.cameras.main.zoom*bufferScale,MAP_HOVER_OVERLAY_COLOR,1);
   currentHoverGraphic.fillStyle(MAP_HOVER_OVERLAY_COLOR,MAP_HOVER_OVERLAY_ALPHA);
   currentHoverGraphic.fillPoints(currentTargetPoints,true);
   currentHoverGraphic.strokePoints(currentTargetPoints,true);
   const currentLabelScale=bufferScale/currentFieldScene.cameras.main.zoom;
   const currentLabelText=`${currentTargetRecord.kind} (${currentTargetRecord.column}, ${currentTargetRecord.row})${currentTargetRecord.object?' · '+currentTargetRecord.object:''}`;
   currentHoverLabel=currentFieldScene.add.text(currentTargetPoints.reduce((currentPointSum,currentFacePoint)=>currentPointSum+currentFacePoint.x,0)/currentTargetPoints.length,Math.min(...currentTargetPoints.map(currentFacePoint=>currentFacePoint.y))-MAP_HOVER_LABEL_OFFSET*currentLabelScale,currentLabelText,MAP_HOVER_LABEL_STYLE).setOrigin(0.5,1).setScale(currentLabelScale).setDepth(MAP_HOVER_OVERLAY_DEPTH);
  },
  pickEditorBillboard(currentWorldPoint,currentIncludeGeometry=false){
   const currentSceneryImages=currentFieldScene.children.list.filter(currentRenderImage=>currentRenderImage.getData?.('mapEditorObjectRecord')).sort((currentFirstImage,currentSecondImage)=>currentSecondImage.depth-currentFirstImage.depth);
   for(const currentRenderImage of currentSceneryImages){
    const currentImageBounds=currentRenderImage.getBounds();
    if(!currentImageBounds.contains(currentWorldPoint.x,currentWorldPoint.y))continue;
    const currentPixelColumn=Math.floor((currentWorldPoint.x-currentImageBounds.x)/currentImageBounds.width*currentRenderImage.frame.width);
    const currentPixelRow=Math.floor((currentWorldPoint.y-currentImageBounds.y)/currentImageBounds.height*currentRenderImage.frame.height);
    if(currentFieldScene.textures.getPixelAlpha(currentPixelColumn,currentPixelRow,currentRenderImage.texture.key,currentRenderImage.frame.name)<32)continue;
    const currentObjectRecord=currentRenderImage.getData('mapEditorObjectRecord');
    return {...currentObjectRecord.position,object:currentObjectRecord.id,...(currentIncludeGeometry?{kind:'빌보드',points:[{x:currentImageBounds.left,y:currentImageBounds.top},{x:currentImageBounds.right,y:currentImageBounds.top},{x:currentImageBounds.right,y:currentImageBounds.bottom},{x:currentImageBounds.left,y:currentImageBounds.bottom}]}:{})};
   }
   return null;
  },
  invalidateTerrain(){currentRenderSignature='';},
  addEditorTextures(currentNewImages,currentNewGameKeys,{retainTerrain=false}={}){
   for(const [currentTextureName,currentTextureImage] of Object.entries(currentNewImages))if(!currentFieldScene.textures.exists(currentTextureName))currentFieldScene.textures.addImage(currentTextureName,currentTextureImage);
   for(const [currentGameTexture,currentCatalogKey] of Object.entries(currentNewGameKeys))if(!currentFieldScene.textures.exists(currentGameTexture))currentFieldScene.textures.addImage(currentGameTexture,currentNewImages[currentCatalogKey]);
   if(!retainTerrain)currentRenderSignature='';
  },
  removeTemporaryTexture(currentTextureName){if(currentFieldScene.textures.exists(currentTextureName))currentFieldScene.textures.remove(currentTextureName);},
  render(currentFieldFrame,currentMapRecord,currentViewSettings){
   if(currentReviewDisposed)throw Error('맵 검수 화면이 닫혔습니다.');
   const surface={...currentMapRecord,...gameSurfacePolicy(currentMapRecord)};
   updateSharedReviewCamera(currentViewSettings);
   if(currentIndexedFieldFrame!==currentFieldFrame){currentIndexedFieldFrame=currentFieldFrame;currentCellsByPosition=new Map(currentFieldFrame.cells.map(record=>[`${record.cell.column},${record.cell.row}`,record]));}
   const findFieldCell=position=>currentCellsByPosition.get(`${position.column},${position.row}`);
   const currentNextSignature=JSON.stringify([currentMapRecord.id,currentMapRecord.ambientTint,currentMapRecord.terrainEffects,currentFieldFrame.options.rotation,currentViewSettings.edges,currentViewSettings.tileEdges,currentViewSettings.blockedAreas,currentViewSettings.safe,currentViewSettings.temporaryBillboard]);
   function drawTerrainCell(currentCellRecord){
     const currentTerrainName=currentMapRecord.terrainCodes[currentMapRecord.terrainRows[currentCellRecord.cell.row][currentCellRecord.cell.column]];
     const currentConnectionMask=connectedTerrain.has(currentTerrainName)?readReviewConnectionMask(currentCellRecord.cell,currentMapRecord,currentTerrainName,currentFieldFrame.options.rotation):0;
     const currentTileTextures=resolveFieldTileTextures(currentFieldScene,currentTerrainName,currentCellRecord.cell,currentMapRecord.id,currentConnectionMask,currentCellPosition=>currentMapRecord.terrainCodes[currentMapRecord.terrainRows[currentCellPosition.row][currentCellPosition.column]],currentMapRecord.groundOverrides??[],currentMapRecord.groundDecals??[],currentMapRecord.cliffTextureKey,currentMapRecord.cliffOverrides??[],surface,currentFieldFrame.options.rotation);
     const currentRenderDepth=resolveFieldSurfaceDepth(currentCellRecord.cell,currentMapRecord,currentFieldFrame.options);
     const objects=drawFieldCellObjects(currentFieldScene,currentCellRecord.cell,surface,currentFieldFrame.options,currentTileTextures,currentRenderDepth,currentViewSettings.edges);
     terrainObjects.set(currentCellRecord,objects);
     return currentRenderDepth;
   }
   const wallOverrides=currentMapRecord.cliffOverrides;
   if(currentViewSettings.resetReviewAnimations || currentNextSignature!==currentRenderSignature){
    terrainObjects.clear();
    for(const currentRenderObject of [...currentFieldScene.children.list])if(currentRenderObject.scene)currentRenderObject.destroy();
    drawMapBackdrop(currentMapRecord,cell=>projectSurfaceCell(cell,currentMapRecord,currentFieldFrame.options));
    currentFieldActorSignature='';currentFieldActorObjects=[];currentFieldWaypointObjects=[];
    if(currentViewSettings.blockedAreas){
     const currentCellCenters=new Map(currentFieldFrame.cells.map(currentCellRecord=>[`${currentCellRecord.cell.column},${currentCellRecord.cell.row}`,currentCellRecord.center]));
     drawReviewBlockedAreas(currentFieldScene,currentMapRecord,currentCellPosition=>currentCellCenters.get(`${currentCellPosition.column},${currentCellPosition.row}`),currentFieldFrame.options.tileWidth,currentFieldFrame.options.tileHeight);
    }
    const currentSafeCenter=rotateSurfacePosition(currentMapRecord.startPoint,currentFieldFrame.options.rotation);
    for(const currentCellRecord of currentFieldFrame.cells){
     const currentRenderDepth=drawTerrainCell(currentCellRecord);
     if(currentViewSettings.tileEdges)drawReviewTileBoundary(currentFieldScene,currentCellRecord.center,currentFieldFrame.options.tileWidth,currentFieldFrame.options.tileHeight,currentRenderDepth+TERRAIN_DEPTH.surface+.01);
     if(currentViewSettings.safe){
      const currentViewCell=rotateSurfacePosition(currentCellRecord.cell,currentFieldFrame.options.rotation);
      for(const currentPanelPoints of buildFieldBoundaryPanels(currentViewCell,currentSafeCenter,currentMapRecord.safeRadius,currentCellRecord.center,currentFieldFrame.options)){
       drawFieldAuraPanel(currentFieldScene,currentPanelPoints,'safe-aura',currentRenderDepth+FIELD_REVIEW_ACTOR_DEPTH);
       if(currentViewSettings.edges)drawFieldMeshBoundary(currentFieldScene,currentPanelPoints,currentRenderDepth+FIELD_REVIEW_ACTOR_DEPTH+.1);
      }

     }
    }
    for(const currentObjectRecord of currentMapRecord.objects??[]){
     if(currentObjectRecord.kind===reviewObject.wardTower&&!currentViewSettings.safe)continue;
     const currentObjectCell=findFieldCell(currentObjectRecord.position);
     if(!currentObjectCell)throw Error('지형지물 배치 좌표가 맵 범위를 벗어났습니다.');
     const currentObjectPlacement=resolveFieldSceneryPlacement(currentObjectRecord,currentObjectCell.center,currentFieldFrame.options);
     const currentObjectDepth=resolveFieldSceneryDepth(currentObjectRecord,currentMapRecord,currentFieldFrame.options);
     const currentManagedTower=currentObjectRecord.kind===reviewObject.wardTower ? currentViewSettings.managedTower : undefined;
     const currentVisualRecord=currentManagedTower ? {...currentObjectRecord,...currentManagedTower.properties} : currentObjectRecord;
     const currentTowerTexture=currentManagedTower ? SAFE_TEXTURE_PREFIX+currentManagedTower.key : 'safe-tower';
     const currentSceneryResult=drawFieldSceneryObject(currentFieldScene,currentVisualRecord,currentObjectPlacement.screen,currentObjectDepth,currentTowerTexture,{...currentFieldFrame.options,shadowSurface:currentMapRecord});
     registerReviewLayer(currentSceneryResult,{id:currentObjectRecord.id,kind:fieldLayerKinds.scenery,position:currentObjectRecord.position});
     if(currentObjectRecord.kind===reviewObject.decoration)currentSceneryResult.setData('mapEditorObjectRecord',currentObjectRecord);
    }
    const guardBoundsByGate=new Map();
    for(const currentGuardRecord of currentMapRecord.guardCenters??[]){
     const currentGuardPlacement=resolveGuardDisplayPlacement(currentGuardRecord.position,currentMapRecord);
     const currentGuardCenter=projectGuardDisplayCenter(currentGuardPlacement,currentCell=>{
      const currentFrameCell=findFieldCell(currentCell);
      if(!currentFrameCell)throw Error('경비센터 지면 렌더 셀이 없습니다.');
      return currentFrameCell.center;
     });
     // 게임과 같이 네 점유 칸 중 가장 앞쪽 지면 위에 기단 전체를 그린다.
     const currentGuardDepth=Math.max(...currentGuardPlacement.cells.map(cell=>
      resolveFieldSurfaceDepth(cell,currentMapRecord,currentFieldFrame.options)));
     const currentGuardImage=currentFieldScene.add.image(currentGuardCenter.x+currentGuardRecord.offsetX,currentGuardCenter.y+currentGuardRecord.offsetY,currentGuardRecord.path).setOrigin(currentGuardRecord.anchorX,currentGuardRecord.anchorY).setDepth(currentGuardDepth+FIELD_REVIEW_TOWER_DEPTH);
     registerReviewLayer(currentGuardImage,{id:currentGuardRecord.id??currentGuardRecord.path,kind:fieldLayerKinds.guard,position:currentGuardRecord.position});
     applyTerrainAmbientTint(currentGuardImage,currentMapRecord);
     currentGuardImage.setScale(currentFieldFrame.options.tileWidth*GUARD_CENTER_FOOTPRINT_SIZE/currentGuardImage.width);
     const {column,row}=currentGuardRecord.position;
     guardBoundsByGate.set(`${column},${row}`,currentGuardImage.getBounds());
    }
    for(const currentConnectionRecord of currentMapRecord.connections??[]){
     const currentWaypointCell=findFieldCell(currentConnectionRecord);
     if(!currentWaypointCell)throw Error('웨이포인트가 맵 범위를 벗어났습니다.');
     const {column,row}=currentConnectionRecord;
     const guardBounds=guardBoundsByGate.get(`${column},${row}`);
     const marker=drawWaypoint(currentFieldScene,currentConnectionRecord,currentWaypointCell.center.x,currentWaypointCell.center.y,guardBounds);
     registerReviewLayer(marker,{id:currentConnectionRecord.id,kind:fieldLayerKinds.exit,position:currentConnectionRecord});
     currentFieldWaypointObjects.push(marker.setDepth(mapAnnotationDepth(currentMapRecord)));
    }
    if(currentViewSettings.temporaryBillboard){const p=currentViewSettings.temporaryBillboard;const cell=findFieldCell(p);if(!cell)throw Error('임시 빌보드 좌표가 맵 범위를 벗어났습니다.');drawTemporaryBillboard(p,currentMapRecord,cell.center,currentFieldFrame.options);}
    mountTerrainEffectLayer(currentFieldScene,{...currentMapRecord,effectTextureKeys:GAME_EFFECT_KEYS},currentCellPosition=>findFieldCell(currentCellPosition)?.center);
    currentRenderSignature=currentNextSignature;
   }else if(renderedWalls!==wallOverrides){
    // 벽면 재질 비교에서는 카메라·배치·고도가 고정된다. 변경된 셀만 공용 렌더러로 다시 그린다.
    const previous=new Map((renderedWalls??[]).map(item=>[findFieldCell(item.position),item.textureKey]));
    const next=new Map((wallOverrides??[]).map(item=>[findFieldCell(item.position),item.textureKey]));
    for(const record of new Set([...previous.keys(),...next.keys()])){
     if(!record || previous.get(record)===next.get(record))continue;
     for(const object of terrainObjects.get(record)??[])if(object.scene)object.destroy();
     drawTerrainCell(record);
    }
   }
   renderedWalls=wallOverrides;
   updateWaypointLabels(currentFieldScene,currentFieldWaypointObjects);
   const currentActorSignature=JSON.stringify([currentViewSettings.character,currentViewSettings.characterCell,currentViewSettings.storyFrame?.actors,currentViewSettings.storyFrame?.markers,currentViewSettings.storyFrame&&currentViewSettings.scale,currentMapRecord.ambientTint]);
   if(currentActorSignature!==currentFieldActorSignature){
    for(const currentActorObject of currentFieldActorObjects)if(currentActorObject.scene)currentActorObject.destroy();
    const previousSceneObjects=new Set(currentFieldScene.children.list);
    const currentActorCell=findFieldCell(currentViewSettings.characterCell);
    if(currentViewSettings.character&&currentActorCell){
     const currentReviewSprite=drawSharedReviewActor(currentActorCell.center,resolveFieldSurfaceDepth(currentActorCell.cell,currentMapRecord,currentFieldFrame.options)+TERRAIN_DEPTH.actor,currentMapRecord);
     registerReviewLayer(currentReviewSprite,{id:fieldLayerKinds.actor,kind:fieldLayerKinds.actor,position:currentViewSettings.characterCell});
     orientMapReviewActor(currentReviewSprite,currentViewSettings.rotation,currentCharacterRecord.frame);
    }
    if(currentViewSettings.storyFrame)drawStoryFrameActors(currentViewSettings,currentMapRecord,
     ([x,y])=>findFieldCell({column:x,row:y}),
     record=>resolveFieldSurfaceDepth(record.cell,currentMapRecord,currentFieldFrame.options)+TERRAIN_DEPTH.actor);
    currentFieldActorObjects=currentFieldScene.children.list.filter(currentSceneObject=>!previousSceneObjects.has(currentSceneObject));
    currentFieldActorSignature=currentActorSignature;
   }
   updateReviewOcclusion(currentViewSettings.actorContacts);
  },
  readAppliedBuildingTextures(){return [...currentAppliedBuildingTextures].sort();},
  renderTown(currentMapRecord,currentViewSettings,currentTownCamera){
   if(currentReviewDisposed)throw Error('맵 검수 화면이 닫혔습니다.');
   const {currentTownSurface:surface,rotatedTownSurface,currentDepthOptions:depthOptions,
     projectTownVertex:currentProjectPosition,flatTownWalls}=currentTownCamera;
   const currentMapSignature=JSON.stringify([currentMapRecord.id,currentViewSettings.rotation,currentViewSettings.edges,currentViewSettings.tileEdges,currentViewSettings.blockedAreas,currentViewSettings.temporaryBillboard]);
   const currentDepthPosition=currentCellPosition=>resolveFieldSurfaceDepth(currentCellPosition,currentMapRecord,depthOptions);
   if(currentViewSettings.resetReviewAnimations || currentMapSignature!==currentTownMapSignature){
    for(const currentRenderObject of [...currentFieldScene.children.list])if(currentRenderObject.scene)currentRenderObject.destroy();
    drawMapBackdrop(currentMapRecord,currentProjectPosition);
    currentAppliedBuildingTextures=new Set();
    currentTownActorObjects=[];currentTownMeshObjects=[];currentTownWaypointObjects=[];currentTownActorSignature='';
    const currentTileDimensions=resolveMapTileSize(currentMapRecord);
    const blendTownTerrain=createTownTerrainBlend(currentFieldScene,surface,currentViewSettings.rotation);
    const elevated=currentMapRecord.elevations?.some(row=>row.some(height=>height>0));
    for(let currentRowIndex=0;currentRowIndex<currentMapRecord.rows;currentRowIndex++)for(let currentColumnIndex=0;currentColumnIndex<currentMapRecord.columns;currentColumnIndex++){
     const currentCellPosition={column:currentColumnIndex,row:currentRowIndex};
     const currentTerrainName=currentMapRecord.terrainCodes[currentMapRecord.terrainRows[currentRowIndex][currentColumnIndex]];
     const currentScreenPoint=currentProjectPosition(currentCellPosition),currentCellDepth=currentDepthPosition(currentCellPosition);
     const currentConnectionMask=connectedTerrain.has(currentTerrainName)?readReviewConnectionMask(currentCellPosition,currentMapRecord,currentTerrainName,currentViewSettings.rotation):0;
     const currentFrameName=resolveReviewTownFrame(currentMapRecord,currentTerrainName,currentCellPosition,currentConnectionMask);
     const groundDepth=resolveCityGroundDepth(currentCellDepth,currentMapRecord)+TERRAIN_DEPTH.surface;
     const blend=blendTownTerrain?.(currentCellPosition,currentTerrainName);
     if(elevated || blend){
      drawCityDetails(currentFieldScene,currentMapRecord,currentCellPosition,currentTerrainName,
        currentScreenPoint,currentTileDimensions,currentViewSettings.rotation,groundDepth);
      const currentTileTextures=resolveCityTileTextures(currentFieldScene,currentTerrainName,currentMapRecord.id,currentConnectionMask);
      if(blend)currentTileTextures.ground=blend.ground;
      drawFieldCellObjects(currentFieldScene,currentCellPosition,surface,{...FIELD_RENDER_METRICS,...(!elevated && blend ? {groundDepth} : {}),tileWidth:currentTileDimensions.width,tileHeight:currentTileDimensions.height,originX:0,originY:0,...depthOptions},currentTileTextures,currentCellDepth,currentViewSettings.edges);
     }else{
      const garden=drawGardenTile(currentFieldScene,currentMapRecord,currentCellPosition,currentTerrainName,
        currentScreenPoint,currentTileDimensions,currentViewSettings.rotation,groundDepth);
      if(garden)continue;
      const {currentViewCell,currentWallFaces}=flatTownWalls(currentCellPosition);
      if(currentWallFaces.length){
       const currentWallGraphic=currentFieldScene.add.graphics().setDepth(currentCellDepth);
       drawCliffs(currentWallGraphic,currentViewCell,rotatedTownSurface,currentWallFaces);
       addCliffWallPatterns(currentFieldScene,retainTownObject,currentViewCell,rotatedTownSurface,
         currentCellDepth,undefined,currentWallFaces);
      }
      if(!currentFieldScene.textures.get(TERRAIN_ATLAS).has(currentFrameName))throw Error('게임 타일 프레임 누락: '+currentFrameName);
      currentFieldScene.add.image(currentScreenPoint.x,currentScreenPoint.y,TERRAIN_ATLAS,currentFrameName)
        .setDisplaySize(currentTileDimensions.width,currentTileDimensions.height).setDepth(groundDepth);
      drawTownMaterialEdges(currentFieldScene,currentCellPosition,currentNeighborCell=>currentMapRecord.terrainCodes[currentMapRecord.terrainRows[currentNeighborCell.row][currentNeighborCell.column]],currentProjectPosition,currentNeighborPosition=>resolveCityGroundDepth(currentDepthPosition(currentNeighborPosition),currentMapRecord),TERRAIN_DEPTH.surface);
     }
    }
    if(currentViewSettings.blockedAreas)drawReviewBlockedAreas(currentFieldScene,currentMapRecord,currentProjectPosition,currentTileDimensions.width,currentTileDimensions.height);
    if(currentViewSettings.tileEdges)for(let currentRowIndex=0;currentRowIndex<currentMapRecord.rows;currentRowIndex++)for(let currentColumnIndex=0;currentColumnIndex<currentMapRecord.columns;currentColumnIndex++){
     const currentTilePosition={column:currentColumnIndex,row:currentRowIndex};
     drawReviewTileBoundary(currentFieldScene,currentProjectPosition(currentTilePosition),currentTileDimensions.width,currentTileDimensions.height,resolveCityGroundDepth(currentDepthPosition(currentTilePosition),currentMapRecord)+TERRAIN_DEPTH.surface+.01);
    }
    const scenery=currentMapRecord.objects??[];
    const options={tileWidth:currentTileDimensions.width,tileHeight:currentTileDimensions.height,...depthOptions};
    for(const object of scenery){
     const center=currentProjectPosition(object.position);
     const depth=resolveFieldSceneryDepth(object,currentMapRecord,options);
     const bend=drawCourtyardBend(currentFieldScene,currentMapRecord,object,scenery,center,
       currentTileDimensions,currentViewSettings.rotation,depth,options);
     if(bend){
      registerReviewLayer(bend,{id:object.id,kind:fieldLayerKinds.scenery,position:object.position});
      continue;
     }
     const placement=resolveFieldSceneryPlacement(object,center,options);
     const {visual,anchor}=gardenDecorationDisplay(currentMapRecord,object,currentViewSettings.rotation,
       currentTileDimensions,placement.screen);
     const sceneryDisplayResult=drawFieldSceneryObject(currentFieldScene,visual,anchor,depth,GAME_TOWER_TEXTURE,{...options,shadowSurface:currentMapRecord});
     registerReviewLayer(sceneryDisplayResult,{id:object.id,kind:fieldLayerKinds.scenery,position:object.position});
    }
    for(const currentBuildingRecord of currentMapRecord.buildings){
     const displayBuilding=gardenHouseDisplay(currentMapRecord,currentBuildingRecord,
       currentViewSettings.rotation,currentTileDimensions.width);
     const previousDisplayCount=currentFieldScene.children.list.length;
     const currentBuildingRegion=drawCityBuildingSprite(currentFieldScene,displayBuilding,currentProjectPosition,currentDepthPosition,mapAnnotationDepth(currentMapRecord),false,currentMapRecord,currentViewSettings.rotation);
     const buildingSpriteImage=currentFieldScene.children.list.slice(previousDisplayCount).find(currentDisplayChild=>
      currentDisplayChild.texture && currentDisplayChild.depth===currentBuildingRegion.depth);
     registerReviewLayer(buildingSpriteImage,{id:currentBuildingRecord.id,kind:fieldLayerKinds.building,position:currentBuildingRecord.origin});
     if(currentBuildingRegion.entranceMarker){
      registerReviewLayer(currentBuildingRegion.entranceMarker,{id:currentBuildingRecord.id,kind:fieldLayerKinds.entrance,position:currentBuildingRecord.entrance});
      currentTownWaypointObjects.push(currentBuildingRegion.entranceMarker);
     }
     if(!Array.isArray(currentBuildingRegion.appliedTextureIdentifiers))throw Error('공용 렌더러의 건물 원본 정보가 없습니다. 배포 버전을 확인하세요.');
     for(const currentTextureIdentifier of currentBuildingRegion.appliedTextureIdentifiers)currentAppliedBuildingTextures.add(currentTextureIdentifier);
     for(const currentBuildingPolygon of currentBuildingRegion.polygons)currentTownMeshObjects.push(drawFieldMeshBoundary(currentFieldScene,currentBuildingPolygon.points,currentBuildingRegion.depth+.02));
    }
    for(const currentConnectionRecord of currentMapRecord.connections){
     const currentWaypointPoint=currentProjectPosition(currentConnectionRecord);
     const townExitMarker=drawWaypoint(currentFieldScene,currentConnectionRecord,currentWaypointPoint.x,currentWaypointPoint.y).setDepth(mapAnnotationDepth(currentMapRecord));
     registerReviewLayer(townExitMarker,{id:currentConnectionRecord.id,kind:fieldLayerKinds.exit,position:currentConnectionRecord});
     currentTownWaypointObjects.push(townExitMarker);
    }
    if(currentViewSettings.temporaryBillboard){const p=currentViewSettings.temporaryBillboard;drawTemporaryBillboard(p,currentMapRecord,currentProjectPosition(p),{...FIELD_RENDER_METRICS,tileWidth:currentTileDimensions.width,tileHeight:currentTileDimensions.height,...depthOptions});}
    currentTownMapSignature=currentMapSignature;
   }
   const currentActorSignature=JSON.stringify([currentViewSettings.character,currentViewSettings.characterCell,currentViewSettings.storyFrame?.actors,currentViewSettings.storyFrame?.markers,currentViewSettings.storyFrame&&currentViewSettings.scale,currentMapRecord.ambientTint]);
   if(currentActorSignature!==currentTownActorSignature){
    for(const currentActorObject of currentTownActorObjects)if(currentActorObject.scene)currentActorObject.destroy();
    const previousSceneObjects=new Set(currentFieldScene.children.list);
    if(currentViewSettings.character){
     const currentReviewSprite=drawSharedReviewActor(currentProjectPosition(currentViewSettings.characterCell),currentDepthPosition(currentViewSettings.characterCell)+TERRAIN_DEPTH.actor,currentMapRecord);
     registerReviewLayer(currentReviewSprite,{id:fieldLayerKinds.actor,kind:fieldLayerKinds.actor,position:currentViewSettings.characterCell});
     orientMapReviewActor(currentReviewSprite,currentViewSettings.rotation,currentCharacterRecord.frame);
    }
    if(currentViewSettings.storyFrame)drawStoryFrameActors(currentViewSettings,currentMapRecord,
     ([column,row])=>({cell:{column,row},center:currentProjectPosition({column,row})}),
     record=>currentDepthPosition(record.cell)+TERRAIN_DEPTH.actor);
    currentTownActorObjects=currentFieldScene.children.list.filter(currentSceneObject=>!previousSceneObjects.has(currentSceneObject));
    currentTownActorSignature=currentActorSignature;
   }
   for(const currentMeshGraphic of currentTownMeshObjects)currentMeshGraphic.setVisible(currentViewSettings.edges);
   updateSharedReviewCamera(currentViewSettings);
   updateReviewOcclusion(currentViewSettings.actorContacts);
  },
  destroy:disposeSharedFieldReview
 };
 }catch(currentInitializationError){
  disposeSharedFieldReview();
  throw currentInitializationError;
 }
}
