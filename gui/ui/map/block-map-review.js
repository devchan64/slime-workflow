import {brushTool, installMapBrushControls} from './map-brush-controls.js';
import {installSourceSizePreview} from './source-size-preview.js';
import {BACKDROP_KEY,resolveCityTileTextures,selectFieldRoadFrame,resolveFieldTerrainFrame,collectTerrainTextureSources,collectMapTextureSources,collectMapResourceKeys,loadMapResourceImages} from './vendor/field-renderer/__FIELD_RENDERER_VERSION__/town-renderer.mjs';
import {ACTOR_CONTACT_SHADOW_CONTRACT} from './vendor/field-renderer/__FIELD_RENDERER_VERSION__/game-render-profile.mjs';
import {createTownCamera,createFieldReviewFrame,pickFieldReviewCell,pickFieldReviewSurface} from './field-map-renderer.js';
import {findBridgeSurface,resolveMapRenderOptions,FIELD_RENDER_METRICS,projectSurfaceCell,canTraverseBridgeEdge,prepareBridgeTraversalSurface} from './vendor/field-renderer/__FIELD_RENDERER_VERSION__/field-renderer.mjs';
import {FIELD_SAFE_AURA_PROFILE} from './vendor/field-renderer/__FIELD_RENDERER_VERSION__/field-renderer.mjs';
const TOWN_ROTATION_ID='town-rotation';
const QUARTER_TURN_DEGREES=90;
const WALL_CATEGORY='wall';
const MAP_TEXTURE_CATALOG_PATH = '/management/map-assets/textures';
const MAP_FIT_HORIZONTAL_PADDING=160,MAP_FIT_VERTICAL_PADDING=80,MAP_FIT_BOTTOM_MARGIN=40,FIELD_FIT_TOP_MARGIN=160;
const MIN_MAP_SCALE=0.05,MAX_MAP_SCALE=4,MAP_ZOOM_FACTOR=1.25,MAP_DRAG_THRESHOLD=4,MAP_KEYBOARD_PAN_DISTANCE=48;
const CHARACTER_CELL_KEY_OFFSETS={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
const STORY_MODULE_QUERY='story';
const STORY_MAP_PARAMETER='map';
const REVIEW_CLOSE_EVENT='pagehide';

// 독립 지도는 기존 모듈 진입점에서 한 번 열고, 스토리 지도는 React가 캔버스별로 연다.
const standalone=new URL(import.meta.url).searchParams.has(STORY_MODULE_QUERY)
 ? null : await initializeMapReview(document,window,location);
export const mapGridSize=standalone?.mapGridSize;
export const componentView=standalone?.componentView;

// 편집 도구와 문서 제목은 공유하지 않는다. 언마운트와 로딩 실패 모두 같은 정리 경로를 거친다.
export async function mountStoryField(root,mapId,signal){
 signal.throwIfAborted();
 const controls=new EventTarget();
 const scope={
  querySelector:selector=>root.querySelector(selector),
  getElementById:id=>root.querySelector('#'+CSS.escape(id)),
  createElement:tag=>root.ownerDocument.createElement(tag),
 };
 const mapUrl=new URL(location.href);
 mapUrl.search=new URLSearchParams({[STORY_MAP_PARAMETER]:mapId});
 const close=()=>controls.dispatchEvent(new Event(REVIEW_CLOSE_EVENT));
 signal.addEventListener('abort',close,{once:true});
 try{
  const review=await initializeMapReview(scope,controls,mapUrl,signal);
  signal.throwIfAborted();
  const field=review.storyField();
  field.fit();
  return field;
 }catch(error){
  signal.removeEventListener('abort',close);
  close();
  throw error;
 }
}

// 검수 모드에서 복구된 장면은 편집·재생 모드가 표시될 때까지 캔버스의 크기가 0이다.
function waitForStoryViewport(canvas,signal){
 signal.throwIfAborted();
 if(canvas.clientWidth&&canvas.clientHeight)return;
 return new Promise((resolve,reject)=>{
  const observer=new ResizeObserver(()=>{
   if(!canvas.clientWidth||!canvas.clientHeight)return;
   observer.disconnect();
   signal.removeEventListener('abort',cancel);
   resolve();
  });
  function cancel(){
   observer.disconnect();
   reject(signal.reason);
  }
  signal.addEventListener('abort',cancel,{once:true});
  observer.observe(canvas.parentElement);
 });
}

async function initializeMapReview(document,window,location,signal){
let activeMapPointer=null,suppressMarkerClick=false;
const currentMapCanvas=document.querySelector('#map');
const MAP_REVIEW_PROGRESS_EVENT = 'map-review-load-progress';
const MAP_REVIEW_JSON_TYPE = 'application/json';

async function mapReviewFailureDetail(currentFetchResponse) {
  const responseContentType = currentFetchResponse.headers.get('content-type') ?? '';
  if (!responseContentType.includes(MAP_REVIEW_JSON_TYPE)) return '';
  const mapFailureRecord = await currentFetchResponse.json().catch(() => null);
  return [mapFailureRecord?.error, mapFailureRecord?.detail].find(errorDetailValue => typeof errorDetailValue === 'string');
}

async function fetchMapReviewRecord(currentFilePath) {
  const currentRequestUrl = new URL(currentFilePath, import.meta.url);
  document.querySelector('#status').textContent = '지도 데이터 요청 중 · ' + currentRequestUrl.pathname;
  let currentFetchResponse;
  try {
    currentFetchResponse = await fetch(currentRequestUrl, {cache:'no-store',signal});
  } catch (currentNetworkError) {
    signal?.throwIfAborted();
    throw Error(`맵 서버 연결 실패: ${currentRequestUrl.pathname}. 서버 실행 상태를 확인한 뒤 검수 화면을 새로고침하세요.`, {cause:currentNetworkError});
  }
  if (!currentFetchResponse.ok) {
    const currentFailureDetail = await mapReviewFailureDetail(currentFetchResponse);
    throw Error(`맵 데이터 로드 실패 (${currentFetchResponse.status}): ${currentRequestUrl.pathname}${currentFailureDetail ? ' · ' + currentFailureDetail : ''}`);
  }
  const mapReviewRecord = await currentFetchResponse.json();
  window.dispatchEvent(new Event(MAP_REVIEW_PROGRESS_EVENT));
  return mapReviewRecord;
}
const [gameRenderMetrics,blockRenderProfile,currentMapCatalog]=await Promise.all([
 fetchMapReviewRecord('game-render-metrics.json'),fetchMapReviewRecord('block-render-profile.json'),
 fetchMapReviewRecord('block-map-index.json'),
]);
const TOWN_BLOCK_HEIGHT=blockRenderProfile.blockHeight;
if(!Number.isInteger(TOWN_BLOCK_HEIGHT)||TOWN_BLOCK_HEIGHT<=0)throw Error('마을 블록 높이 설정이 올바르지 않습니다.');
const townHalfTileWidth=gameRenderMetrics.townTileWidth/2,townHalfTileHeight=gameRenderMetrics.townTileHeight/2;

const currentRequestedKind=new URLSearchParams(location.search).get('mapKind')||currentMapCatalog.find(currentMapEntry=>currentMapEntry.id===new URLSearchParams(location.search).get('map'))?.kind;
const availableMapRecords=currentRequestedKind?currentMapCatalog.filter(currentMapEntry=>currentMapEntry.kind===currentRequestedKind):currentMapCatalog;
if(!availableMapRecords.length)throw Error('선택한 종류에 등록된 맵이 없습니다.');
const selectedMapIdentifier=new URLSearchParams(location.search).get('map')||availableMapRecords[0].id;
const isTownSpecificReviewPage=false;
const selectedMapRecord=availableMapRecords.find(currentMapEntry=>currentMapEntry.id===selectedMapIdentifier);
function selectReviewMap(currentMapIdentifier){
 if(!availableMapRecords.some(currentMapEntry=>currentMapEntry.id===currentMapIdentifier))throw Error('등록된 맵을 선택하세요.');
 const selectedMapUrl=new URL(location.href);selectedMapUrl.searchParams.set('map',currentMapIdentifier);location.assign(selectedMapUrl);
}
const currentMapSelector=document.querySelector('#map-select');
if(currentMapSelector){
 for(const currentMapEntry of availableMapRecords)currentMapSelector.append(new Option(currentMapEntry.name,currentMapEntry.id));
 currentMapSelector.value=selectedMapRecord?selectedMapIdentifier:availableMapRecords[0].id;
 if(isTownSpecificReviewPage){currentMapSelector.closest('label').hidden=true;document.querySelector('#load-map').hidden=true;}
 document.querySelector('#load-map').onclick=()=>selectReviewMap(currentMapSelector.value);
}
if(!selectedMapRecord)throw Error('등록되지 않은 맵입니다. 목록에서 다른 맵을 선택해 불러오세요: '+selectedMapIdentifier);
const currentDisplayOptions={'show-character':true,'show-safe-boundary':true,edges:false,'tile-edges':false,'blocked-areas':false,'shadow-profile':ACTOR_CONTACT_SHADOW_CONTRACT.profile};
function readReviewOption(currentOptionName){return document.getElementById(currentOptionName)?.checked??currentDisplayOptions[currentOptionName];}
// 맵·텍스처 목록은 요청마다 원본을 확인하며 독립된 조회를 함께 시작한다.
const [mapData,currentTextureRecords,reviewCharacterRecord,currentSharedFieldModule]=await Promise.all([
 fetchMapReviewRecord(selectedMapRecord.path),fetchMapReviewRecord(MAP_TEXTURE_CATALOG_PATH),
 fetchMapReviewRecord('review-character.json'),
 import('./field-map-view.js'),
]);
const currentMapRecord=prepareBridgeTraversalSurface(mapData);
const mapGridSize={columns:currentMapRecord.columns,rows:currentMapRecord.rows};
signal?.throwIfAborted();
const currentMapLoadController=new AbortController();
window.addEventListener('pagehide',()=>currentMapLoadController.abort(),{once:true});
const isFieldMapReview=currentMapRecord.safeTown===false;
const currentMapRenderOptions=resolveMapRenderOptions(currentMapRecord);
const currentSafeVisualRecords=isFieldMapReview?await fetchMapReviewRecord('field-safe-visuals.json'):{};
if(isFieldMapReview)document.querySelector('#status').textContent='필드 결계 이미지 불러오는 중';
const managedFieldTowers=new Map();
for(const [currentVisualName,currentVisualRecord] of Object.entries(currentSafeVisualRecords)){
 for(const currentFieldId of currentVisualRecord.fields??[]){
  managedFieldTowers.set(currentFieldId,{key:currentVisualName,properties:currentVisualRecord.properties});
 }
}
if(document.querySelector('#show-safe-boundary'))document.querySelector('#show-safe-boundary').closest('label').hidden=!isFieldMapReview;
if(currentMapRecord.guardCenters?.length)document.querySelector('#status').textContent='경비병 이미지 불러오는 중';
let currentFieldFrame=null;
let selectionLayer=null;
let selectionIndex=null;
let selectionFrame=null;
let wallComparison=null;

// 검수 표시를 내보내기 이미지에 포함하지 않도록 공용 지형 면을 별도 캔버스에 투영한다.
function drawSelectedCells(){
 if(!selectionLayer || !currentFieldFrame)return;
 const {canvas,keys}=selectionLayer;
 if(canvas.width!==currentMapCanvas.clientWidth)canvas.width=currentMapCanvas.clientWidth;
 if(canvas.height!==currentMapCanvas.clientHeight)canvas.height=currentMapCanvas.clientHeight;
 const context=canvas.getContext('2d');
 context.resetTransform();
 context.clearRect(0,0,canvas.width,canvas.height);
 if(!keys.size)return;
 context.setTransform(currentScaleValue,0,0,currentScaleValue,currentOffsetX,currentOffsetY);
 context.strokeStyle='#ffcf45';
 context.fillStyle='rgba(255,205,53,.32)';
 context.lineWidth=2/currentScaleValue;
 context.beginPath();
 if(selectionFrame!==currentFieldFrame){
  selectionIndex=new Map(currentFieldFrame.cells.map(({cell,faces})=>[[cell.column,cell.row].join(','),faces]));
  selectionFrame=currentFieldFrame;
 }
 for(const key of keys){
  const faces=selectionIndex.get(key)??[];
  for(const face of faces){
   if(!face.top)continue;
   context.moveTo(face.points[0].x,face.points[0].y);
   for(const point of face.points)context.lineTo(point.x,point.y);
   context.closePath();
  }
 }
 context.fill();
 context.stroke();
}
const currentReviewTitle=currentMapRecord.name+' · '+currentMapRecord.reviewLabel;
document.querySelector('#map-title').textContent=currentReviewTitle;
if(!currentMapCanvas.dataset.storyStage)document.title=currentReviewTitle;
document.querySelector('.map-toolbar')?.setAttribute('aria-label',currentMapRecord.reviewLabel+' 도구');
const currentKeyboardHelpId='map-keyboard-help';
const hasKeyboardDescription=(currentMapCanvas.getAttribute('aria-describedby') || '').split(/\s+/).includes(currentKeyboardHelpId) && document.getElementById(currentKeyboardHelpId);
currentMapCanvas.setAttribute('aria-label',hasKeyboardDescription ? currentReviewTitle+' 지도' : currentReviewTitle+'. 방향키로 화면 이동, Shift+좌우로 캐릭터 열 이동, Shift+상하로 행 이동. 더하기와 빼기 키로 확대 또는 축소하며 0 키로 전체 보기를 적용합니다.');
const currentResourceKeys=collectMapResourceKeys(currentMapRecord,isFieldMapReview?'field':'town');
const currentGameTextureSources=collectMapTextureSources();
window.mapReviewPickerSources=currentTerrainCodes=>Object.fromEntries(Object.values(currentTerrainCodes).map(currentTerrainName=>[currentTerrainName,currentGameTextureSources['terrain-source-'+resolveFieldTerrainFrame(currentTerrainName,currentMapRecord.id)]]));
const currentSelectedTextureRecords={[BACKDROP_KEY]:{path:blockRenderProfile.backdrop}};
const currentSelectedGameKeys={};
const SCENERY_ID_PREFIX = 'image.scenery.';
const BOULDER_TERRAIN = 'boulder';

// 원본 경로가 주어진 경우 이름이 같아도 다른 원본을 고르지 않는다.
function findReviewTexture(resourceKey) {
 const source = currentGameTextureSources[resourceKey];
 const entries = Object.entries(currentTextureRecords);
 const match = entries.find(([name, record]) => source ? record.source === source : name === resourceKey);
 return match ?? entries.find(([, record]) => record.managementId === SCENERY_ID_PREFIX + resourceKey);
}

for(const currentResourceKey of currentResourceKeys){
 const currentDatabaseImage=currentMapRecord.imageManifest?.[currentResourceKey];
 if(currentDatabaseImage){
  if(!['vegetation','herbaceous','large-trees','rocks-minerals','props'].includes(currentDatabaseImage.assetType))throw Error('DB 이미지의 에셋 분류 오류: '+currentResourceKey);
  currentTextureRecords[currentResourceKey]={path:currentDatabaseImage.url,source:currentDatabaseImage.url,billboard_category:currentDatabaseImage.assetType,sha256:currentDatabaseImage.sha256,source_size:[currentDatabaseImage.width,currentDatabaseImage.height],expected_source_size:[currentDatabaseImage.width,currentDatabaseImage.height],normalization_warning:null};
  currentSelectedTextureRecords[currentResourceKey]=currentTextureRecords[currentResourceKey];
  currentSelectedGameKeys[currentResourceKey]=currentResourceKey;
  continue;
 }
 const currentCatalogEntry=findReviewTexture(currentResourceKey);
 if(!currentCatalogEntry)throw Error('선택 맵 리소스가 카탈로그에 없습니다: '+currentResourceKey);
 currentSelectedTextureRecords[currentCatalogEntry[0]]=currentCatalogEntry[1];currentSelectedGameKeys[currentResourceKey]=currentCatalogEntry[0];
}
const [currentSafeVisualImages,loadedGuardImages,loadedTextureImages,{character:reviewCharacterImage}]=await Promise.all([
 loadMapResourceImages(Object.entries(currentSafeVisualRecords).filter(([,record])=>!record.fields || record.fields.includes(currentMapRecord.id)).map(([currentVisualName,currentVisualRecord])=>({key:currentVisualName,url:new URL(currentVisualRecord.image,import.meta.url).href})),{signal:currentMapLoadController.signal}),
 loadMapResourceImages((currentMapRecord.guardCenters??[]).map(currentGuardRecord=>({key:currentGuardRecord.path,url:new URL(currentGuardRecord.image,import.meta.url).href})),{signal:currentMapLoadController.signal}),
 loadMapResourceImages(Object.entries(currentSelectedTextureRecords).map(([currentTextureKey,currentTextureRecord])=>({key:currentTextureKey,url:new URL(currentTextureRecord.path,import.meta.url).href})),{signal:currentMapLoadController.signal,onProgress:currentLoadProgress=>{document.querySelector('#status').textContent=`선택 맵 리소스 불러오는 중 · ${currentLoadProgress.completed} / ${currentLoadProgress.total}`;window.dispatchEvent(new Event('map-review-load-progress'));}}),
 loadMapResourceImages([{key:'character',url:new URL(reviewCharacterRecord.image,import.meta.url).href}],{signal:currentMapLoadController.signal}),
]);
if(!currentMapCanvas.dataset.storyStage){
const currentResourceSummary=document.createElement('p');currentResourceSummary.setAttribute('role','status');currentResourceSummary.textContent=`선택 맵 타일·오브젝트 ${Object.keys(currentSelectedTextureRecords).length}종 로드 · 전체 카탈로그 ${Object.keys(currentTextureRecords).length}종`;document.querySelector('#status').after(currentResourceSummary);
}

if(currentMapCanvas.dataset.storyStage){
 const walk=await fetchMapReviewRecord('review-walk.json');
 const images=await loadMapResourceImages([{key:'walk',url:new URL(walk.image,import.meta.url).href}],{signal:currentMapLoadController.signal});
 reviewCharacterRecord.walk={...walk,sheet:images.walk};
}
document.querySelector('#status').textContent='맵 렌더러 초기화 중';
if(signal)await waitForStoryViewport(currentMapCanvas,signal);
const currentSharedFieldView=await currentSharedFieldModule.createSharedFieldReview(currentMapCanvas,loadedTextureImages,reviewCharacterImage,reviewCharacterRecord,loadedGuardImages,currentSafeVisualImages,currentTextureRecords,currentSelectedGameKeys,isFieldMapReview,signal);
if(signal)await waitForStoryViewport(currentMapCanvas,signal);
// 로더의 공통 준비 타일과 실제 배치 타일을 구분한다.
const currentAppliedGroundKeys=new Set();
for(const [currentRowIndex,currentTerrainRow] of currentMapRecord.terrainRows.entries()){
 for(const [currentColumnIndex,currentTerrainCode] of [...currentTerrainRow].entries()){
  const currentTerrainName=currentMapRecord.terrainCodes[currentTerrainCode];
  const currentOverrideRecord=(currentMapRecord.groundOverrides??[]).find(currentGroundRecord=>currentGroundRecord.position.column===currentColumnIndex&&currentGroundRecord.position.row===currentRowIndex);
  if(currentOverrideRecord){currentAppliedGroundKeys.add(currentOverrideRecord.textureKey);continue;}
  currentAppliedGroundKeys.add(isFieldMapReview?'terrain-source-'+resolveFieldTerrainFrame(currentTerrainName,currentMapRecord.id):resolveCityTileTextures(null,currentTerrainName,currentMapRecord.id,0).ground);
  if(isFieldMapReview&&currentTerrainName===BOULDER_TERRAIN)currentAppliedGroundKeys.add('terrain-source-grass');
 }
}
const currentAppliedGameKeys=Object.fromEntries(Object.entries(currentSelectedGameKeys).filter(([currentGameKey])=>!currentGameKey.startsWith('terrain-source-')||currentAppliedGroundKeys.has(currentGameKey)));
if(!currentMapCanvas.dataset.storyStage)installSourceSizePreview(currentTextureRecords,currentAppliedGameKeys,currentMapRecord,currentMapRenderOptions);
let currentAppliedSourceSignature=null;
function renderAppliedTileSourceList(){
 const TILE_GROUP = 'tiles';
 const TOWER_VISUAL = 'tower';
 if(currentMapCanvas.dataset.storyStage)return;
 const currentAssetGroups={tiles:new Set(),buildings:new Set(),billboards:new Set()};
 const currentBuildingKeys=new Set((currentMapRecord.buildings??[]).map(currentBuildingRecord=>currentBuildingRecord.sprite?.textureKey));
 const currentBillboardKeys=new Set((currentMapRecord.objects??[]).map(currentObjectRecord=>currentObjectRecord.textureKey));
 for(const [currentGameKey,currentCatalogKey] of Object.entries(currentAppliedGameKeys)){
  const currentAssetSource=currentTextureRecords[currentCatalogKey].source;
  if(currentBuildingKeys.has(currentGameKey))currentAssetGroups.buildings.add(currentCatalogKey);
  else if(currentBillboardKeys.has(currentGameKey)||currentAssetSource.includes('/billboards/'))currentAssetGroups.billboards.add(currentCatalogKey);
  else if(currentAssetSource.includes('/tiles/'))currentAssetGroups.tiles.add(currentCatalogKey);
 }
 const currentNextSourceSignature=JSON.stringify([Object.fromEntries(Object.entries(currentAssetGroups).map(([currentGroupName,currentGroupKeys])=>[currentGroupName,[...currentGroupKeys].sort().map(currentCatalogKey=>[currentCatalogKey,currentTextureRecords[currentCatalogKey]])])),currentSafeVisualRecords,currentMapRecord.guardCenters??[]]);
 if(currentAppliedSourceSignature===currentNextSourceSignature)return;
 const currentGroupSelectors={tiles:'#applied-tile-list',buildings:'#applied-building-list',billboards:'#applied-billboard-list'};
 for(const [currentGroupName,currentGroupKeys] of Object.entries(currentAssetGroups)){
  const currentSourceList=document.querySelector(currentGroupSelectors[currentGroupName]);
  if(!currentSourceList)throw Error('에셋 분류 영역이 없습니다. 검수 화면을 새로고침하세요.');
  currentSourceList.replaceChildren();
  const currentGroupSummary=document.createElement('p');
  currentGroupSummary.textContent=`${currentGroupKeys.size}종 · 원본 해상도 내림차순. 썸네일을 선택하면 원본 이미지를 엽니다. 표시된 해상도는 파일 크기이며 맵에서의 표시 크기와 다릅니다.`;
  currentSourceList.append(currentGroupSummary);
  if(!currentGroupKeys.size)continue;
  const currentSourceTable=document.createElement('table');
  const currentTableHeading=document.createElement('thead');
  const currentHeadingRow=document.createElement('tr');
  for(const currentHeadingLabel of ['미리보기','원본 이름','해상도']){
   const currentHeadingCell=document.createElement('th');currentHeadingCell.scope='col';currentHeadingCell.textContent=currentHeadingLabel;currentHeadingRow.append(currentHeadingCell);
  }
  currentTableHeading.append(currentHeadingRow);currentSourceTable.append(currentTableHeading);
  const currentTableBody=document.createElement('tbody');
  for(const currentCatalogKey of [...currentGroupKeys].sort((firstCatalogKey,secondCatalogKey)=>{
   const firstSourceSize=currentTextureRecords[firstCatalogKey].source_size??[0,0],secondSourceSize=currentTextureRecords[secondCatalogKey].source_size??[0,0];
   return Math.max(...secondSourceSize)-Math.max(...firstSourceSize)||firstCatalogKey.localeCompare(secondCatalogKey);
  })){
   const currentAssetRecord=currentTextureRecords[currentCatalogKey];
   const currentSourceItem=document.createElement('tr');
   const currentPreviewCell=document.createElement('td');
   const currentAssetLink=document.createElement('a');
   currentAssetLink.href=new URL(currentAssetRecord.path,import.meta.url).href;currentAssetLink.target='_blank';currentAssetLink.rel='noopener';currentAssetLink.setAttribute('aria-label',`${currentCatalogKey} 원본 이미지 열기`);
   const currentAssetThumbnail=document.createElement('img');
   const currentSourceDimensions=currentAssetRecord.source_size??[1,1];
   const currentThumbnailScale=96/Math.max(...currentSourceDimensions);
   currentAssetThumbnail.width=Math.round(currentSourceDimensions[0]*currentThumbnailScale);currentAssetThumbnail.height=Math.round(currentSourceDimensions[1]*currentThumbnailScale);
   currentAssetThumbnail.src=currentAssetLink.href;currentAssetThumbnail.alt=`${currentCatalogKey} 원본 썸네일`;currentAssetThumbnail.loading='lazy';
   currentAssetLink.append(currentAssetThumbnail);currentPreviewCell.append(currentAssetLink);
   const currentNameCell=document.createElement('td');currentNameCell.textContent=currentCatalogKey;currentNameCell.title=currentAssetRecord.source;
   const currentCopyButton=document.createElement('button');currentCopyButton.type='button';currentCopyButton.textContent='📋';currentCopyButton.title='이름 복사';currentCopyButton.setAttribute('aria-label',`${currentCatalogKey} 이름 복사`);
   const currentCopyStatus=document.createElement('span');currentCopyStatus.setAttribute('role','status');
   currentCopyButton.addEventListener('click',async()=>{
    try{await navigator.clipboard.writeText(currentCatalogKey);currentCopyStatus.textContent=' 복사 완료';}
    catch(currentClipboardError){currentCopyStatus.textContent=' 복사 실패 · 브라우저 클립보드 권한을 확인하세요.';}
   });
   currentNameCell.append(document.createElement('br'),currentCopyButton,currentCopyStatus);
   const currentSizeCell=document.createElement('td');currentSizeCell.textContent=`${currentAssetRecord.source_size?.join(' × ')||'?'} px`;
   if(currentGroupName===TILE_GROUP&&currentAssetRecord.normalization_warning){const currentWarningLabel=document.createElement('p');currentWarningLabel.textContent=currentAssetRecord.normalization_warning;currentNameCell.append(currentWarningLabel);}
   currentSourceItem.append(currentPreviewCell,currentNameCell,currentSizeCell);currentTableBody.append(currentSourceItem);
  }
  currentSourceTable.append(currentTableBody);currentSourceList.append(currentSourceTable);
 }
 const currentStructureList=document.querySelector('#applied-structure-list');currentStructureList.replaceChildren();
 for(const [currentVisualName,currentVisualRecord] of Object.entries(currentSafeVisualRecords)){
  if(currentVisualRecord.fields && !currentVisualRecord.fields.includes(currentMapRecord.id))continue;
  if(currentVisualName===TOWER_VISUAL && managedFieldTowers.has(currentMapRecord.id))continue;
  const currentVisualItem=document.createElement('li'),currentVisualThumbnail=document.createElement('img'),currentVisualLabel=document.createElement('span');
  currentVisualThumbnail.width=42;currentVisualThumbnail.height=42;currentVisualThumbnail.src=new URL(currentVisualRecord.image,import.meta.url).href;currentVisualThumbnail.alt=currentVisualRecord.name??(currentVisualName===TOWER_VISUAL?'결계탑 원본':'결계 오러 원본');
  currentVisualLabel.textContent=currentVisualThumbnail.alt+' · '+currentVisualRecord.sourceSize.join('×');
  currentVisualItem.title=`${currentVisualRecord.provenance.managementId} · ${currentVisualRecord.provenance.version} · SHA-256 ${currentVisualRecord.provenance.sha256}`;
  currentVisualItem.append(currentVisualThumbnail,currentVisualLabel);currentStructureList.append(currentVisualItem);
 }
 for(const currentGuardRecord of currentMapRecord.guardCenters??[]){
  const currentSourceItem=document.createElement('li'),currentAssetThumbnail=document.createElement('img'),currentAssetLabel=document.createElement('span');
  currentAssetThumbnail.width=42;currentAssetThumbnail.height=42;currentAssetThumbnail.src=currentGuardRecord.image;currentAssetThumbnail.alt='경비센터 원본';currentAssetThumbnail.loading='lazy';
  currentAssetLabel.textContent=`경비센터 · ${currentGuardRecord.cityId} · ${currentGuardRecord.provenance.version}`;
  currentSourceItem.title=`${currentGuardRecord.provenance.managementId} · SHA-256 ${currentGuardRecord.provenance.sha256}`;
  currentSourceItem.append(currentAssetThumbnail,currentAssetLabel);currentStructureList.append(currentSourceItem);
 }
 if(!currentStructureList.childElementCount){const currentEmptyItem=document.createElement('li');currentEmptyItem.textContent='적용된 원본 없음';currentStructureList.append(currentEmptyItem);}
 currentAppliedSourceSignature=currentNextSourceSignature;
}
renderAppliedTileSourceList();
let currentCameraRotation=0,currentScaleValue=1,currentOffsetX=0,currentOffsetY=0,currentCharacterCell=currentMapRecord.characterStart??currentMapRecord.startPoint;
const currentBlockedCells=new Set(currentMapRecord.blocked.map(currentCell=>`${currentCell.column},${currentCell.row}`));
let currentTownCamera=isFieldMapReview?null:createTownCamera(currentMapRecord,currentCameraRotation);
function projectBlockVertex(currentVertexPoint){
 return currentTownCamera.projectTownVertex(currentVertexPoint);
}
function projectReviewCharacter(){return isFieldMapReview?projectSurfaceCell(currentCharacterCell,currentMapRecord,{...currentMapRenderOptions,rotation:currentCameraRotation}):projectBlockVertex(currentCharacterCell)}
function renderBlockMap(currentFitRequested=false){
 window.mapReviewClearHover?.();
 renderSharedReviewMap(currentFitRequested);
}
function fitReviewMapCamera(currentCornerPoints,currentTopMargin){
 const currentMinimumX=Math.min(...currentCornerPoints.map(currentPointValue=>currentPointValue.x)),currentMaximumX=Math.max(...currentCornerPoints.map(currentPointValue=>currentPointValue.x));
 const currentMinimumY=Math.min(...currentCornerPoints.map(currentPointValue=>currentPointValue.y))-currentTopMargin,currentMaximumY=Math.max(...currentCornerPoints.map(currentPointValue=>currentPointValue.y))+MAP_FIT_BOTTOM_MARGIN;
 currentScaleValue=Math.min(currentMapCanvas.clientWidth/(currentMaximumX-currentMinimumX+MAP_FIT_HORIZONTAL_PADDING),currentMapCanvas.clientHeight/(currentMaximumY-currentMinimumY+MAP_FIT_VERTICAL_PADDING));
 currentOffsetX=currentMapCanvas.clientWidth/2-(currentMinimumX+currentMaximumX)/2*currentScaleValue;
 currentOffsetY=currentMapCanvas.clientHeight/2-(currentMinimumY+currentMaximumY)/2*currentScaleValue;
}
function updateReviewZoomControls(){
 document.querySelector('#zoom-level').textContent=Math.round(currentScaleValue*100)+'%';
 for (const [id, limited, help, message] of [
  ['zoom-in', currentScaleValue >= MAX_MAP_SCALE, 'zoom-maximum-help', '최대 배율입니다.'],
  ['zoom-out', currentScaleValue <= MIN_MAP_SCALE, 'zoom-minimum-help', '최소 배율입니다.'],
 ]) {
  const button=document.getElementById(id);if(!button)continue;
  if(!document.getElementById(help)){const description=document.createElement('span');description.id=help;description.hidden=true;description.textContent=message;button.after(description);}
  if(limited){button.setAttribute('aria-disabled','true');button.setAttribute('aria-describedby',`zoom-level ${help}`);}
  else{button.removeAttribute('aria-disabled');button.removeAttribute('aria-describedby');}
 }
}
let storyFrame=null;
let currentTemporaryBillboard=null,currentTemporaryBillboardSequence=0;
function renderSharedReviewMap(currentFitRequested,currentOptionOverrides={}){
 if(isFieldMapReview&&(!currentFieldFrame||currentFieldFrame.options.rotation!==currentCameraRotation))currentFieldFrame=createFieldReviewFrame(currentMapRecord,currentCameraRotation);
 if(currentFitRequested){
  const currentCornerPoints=isFieldMapReview?currentFieldFrame.points:[{column:0,row:0},{column:currentMapRecord.columns,row:0},{column:0,row:currentMapRecord.rows},{column:currentMapRecord.columns,row:currentMapRecord.rows}].map(projectBlockVertex);
  fitReviewMapCamera(currentCornerPoints,isFieldMapReview?FIELD_FIT_TOP_MARGIN:TOWN_BLOCK_HEIGHT*2);
 }
 const currentRenderOptions={rotation:currentCameraRotation,edges:readReviewOption('edges'),tileEdges:readReviewOption('tile-edges'),blockedAreas:readReviewOption('blocked-areas'),scale:currentScaleValue,offsetX:currentOffsetX,offsetY:currentOffsetY,character:readReviewOption('show-character'),characterCell:currentCharacterCell,temporaryBillboard:currentTemporaryBillboard,...(storyFrame?{character:false,storyFrame}:{}),...currentOptionOverrides};
 if(isFieldMapReview){
  const displayedMap=wallComparison ? {...currentMapRecord,cliffOverrides:wallComparison} : currentMapRecord;
  currentSharedFieldView.render(currentFieldFrame,displayedMap,{...currentRenderOptions,managedTower:managedFieldTowers.get(currentMapRecord.id),safe:readReviewOption('show-safe-boundary'),shadowProfile:currentDisplayOptions['shadow-profile']});
 }else{
  currentSharedFieldView.renderTown(currentMapRecord,currentRenderOptions,currentTownCamera);
  renderAppliedTileSourceList();
 }
 drawSelectedCells();
 updateReviewZoomControls();
 const resolutionLabel=`내부 해상도 ${currentMapCanvas.width}×${currentMapCanvas.height}px`;
 document.querySelector('#status').textContent=isFieldMapReview
  ?`게임 공용 필드 렌더러 · ${resolutionLabel} · 높이 단위 ${FIELD_RENDER_METRICS.elevationHeight}px · 타일 ${currentMapRenderOptions.tileWidth}×${currentMapRenderOptions.tileHeight} · 빌보드 ${currentMapRenderOptions.billboardScale}배 · 결계 높이 ${FIELD_SAFE_AURA_PROFILE.height}px · ${currentCameraRotation*QUARTER_TURN_DEGREES}°`
  :`게임 공용 마을 렌더러 · ${resolutionLabel} · 건물 ${currentMapRecord.buildings.length}개 · ${currentCameraRotation*QUARTER_TURN_DEGREES}°`;
}
if(document.querySelector('#show-safe-boundary'))document.querySelector('#show-safe-boundary').onchange=()=>renderBlockMap();
function focusReviewBuilding(currentBuildingIdentifier){
 const currentBuilding=currentMapRecord.buildings.find(currentBuildingEntry=>currentBuildingEntry.id===currentBuildingIdentifier);
 if(!currentBuilding)throw Error('검수할 건물을 선택하세요.');
 const currentCenter=projectBlockVertex({column:currentBuilding.origin.column+currentBuilding.width/2-.5,row:currentBuilding.origin.row+currentBuilding.height/2-.5,height:TOWN_BLOCK_HEIGHT});
 currentScaleValue=1;currentOffsetX=currentMapCanvas.clientWidth/2-currentCenter.x;currentOffsetY=currentMapCanvas.clientHeight/2-currentCenter.y;renderBlockMap();
}
const townRotationSelector=document.getElementById(TOWN_ROTATION_ID);
if(townRotationSelector){
 townRotationSelector.onchange=()=>{
  currentCameraRotation=townRotationSelector.selectedIndex;
  if(!isFieldMapReview)currentTownCamera=createTownCamera(currentMapRecord,currentCameraRotation);
  renderBlockMap(true);
 };
}
const currentBuildingSelector=document.querySelector('#building');
if(currentBuildingSelector){
 if(isFieldMapReview)currentBuildingSelector.closest('section').hidden=true;
 currentMapRecord.buildings.forEach(currentBuilding=>currentBuildingSelector.append(new Option(currentBuilding.name,currentBuilding.id)));
 currentBuildingSelector.onchange=currentEvent=>{if(currentEvent.target.value)focusReviewBuilding(currentEvent.target.value);};
}
if(document.querySelector('#edges'))document.querySelector('#edges').onchange=()=>renderBlockMap();
// 사이드바 애니메이션도 창 크기 변경 없이 표시 영역을 바꾼다.
let currentResizeFrameRequest=null;
let currentResizeObserverClosed=false;
const currentMapResizeObserver=new ResizeObserver(()=>{
 if(currentResizeObserverClosed||currentResizeFrameRequest!==null)return;
 currentResizeFrameRequest=requestAnimationFrame(()=>{
  currentResizeFrameRequest=null;
  const currentViewportBounds=currentMapCanvas.parentElement.getBoundingClientRect();
  // 숨겨진 영역은 다시 표시될 때 관찰 이벤트로 렌더링한다.
  if(currentViewportBounds.width<=0||currentViewportBounds.height<=0)return;
  try{renderBlockMap();}catch(currentResizeError){document.querySelector('#status').textContent='맵 크기 변경 실패: '+currentResizeError.message;}
 });
});
currentMapResizeObserver.observe(currentMapCanvas.parentElement);
window.addEventListener('pagehide',()=>{
 currentResizeObserverClosed=true;
 currentMapResizeObserver.disconnect();
 if(currentResizeFrameRequest!==null)cancelAnimationFrame(currentResizeFrameRequest);
 currentResizeFrameRequest=null;
},{once:true});
function placeReviewCharacterCell(currentColumnValue,currentRowValue){
 if(!Number.isInteger(currentColumnValue)||!Number.isInteger(currentRowValue)||currentColumnValue<0||currentColumnValue>=currentMapRecord.columns||currentRowValue<0||currentRowValue>=currentMapRecord.rows||currentBlockedCells.has(`${currentColumnValue},${currentRowValue}`)){
  document.querySelector('#status').textContent='이동할 수 없는 위치입니다. 맵 안의 이동 가능한 타일을 선택하세요.';
  return false;
 }
 currentCharacterCell={column:currentColumnValue,row:currentRowValue};renderBlockMap();
 document.querySelector('#status').textContent+=` · 캐릭터 (${currentColumnValue+1}, ${currentRowValue+1})`;
 return true;
}
currentMapCanvas.onclick=currentEvent=>{if(window.mapReviewEditingEnabled&&window.mapReviewBrushTool&&window.mapReviewBrushTool!==brushTool.pan)return;if(suppressMarkerClick){suppressMarkerClick=false;return;}const currentBounds=currentMapCanvas.getBoundingClientRect(),currentWorldX=(currentEvent.clientX-currentBounds.left-currentOffsetX)/currentScaleValue,currentWorldY=(currentEvent.clientY-currentBounds.top-currentOffsetY)/currentScaleValue;if(isFieldMapReview){const currentPickedCell=pickFieldReviewCell({x:currentWorldX,y:currentWorldY},currentFieldFrame);if(currentPickedCell){if(currentMapCanvas.dataset.storyStage){
 currentMapCanvas.dispatchEvent(new CustomEvent('story-cell',{detail:[currentPickedCell.column,currentPickedCell.row]}));return;
}
if(selectionLayer){
 selectionLayer.pick(currentPickedCell,currentEvent.shiftKey);
 return;
}
window.mapReviewSelectedCell=currentPickedCell;if(window.mapReviewEditingEnabled){document.querySelector('#status').textContent=`편집 셀 선택: 열 ${currentPickedCell.column}, 행 ${currentPickedCell.row}`;}else placeReviewCharacterCell(currentPickedCell.column,currentPickedCell.row);}return;}let currentColumnValue=(currentWorldX/townHalfTileWidth+currentWorldY/townHalfTileHeight)/2,currentRowValue=(currentWorldY/townHalfTileHeight-currentWorldX/townHalfTileWidth)/2;for(let i=0;i<currentCameraRotation;i++)[currentColumnValue,currentRowValue]=[currentRowValue,-currentColumnValue];currentColumnValue=Math.round(currentColumnValue);currentRowValue=Math.round(currentRowValue);
if(currentMapCanvas.dataset.storyStage){
 currentMapCanvas.dispatchEvent(new CustomEvent('story-cell',{detail:[currentColumnValue,currentRowValue]}));return;
}
placeReviewCharacterCell(currentColumnValue,currentRowValue)};centerCharacterView();

// 포인터 아래의 지형 좌표를 유지하면서 배율을 변경한다.
function changeMapZoom(currentZoomFactor,currentAnchorX=currentMapCanvas.clientWidth/2,currentAnchorY=currentMapCanvas.clientHeight/2){
 const nextScaleValue=Math.max(MIN_MAP_SCALE,Math.min(MAX_MAP_SCALE,currentScaleValue*currentZoomFactor));
 currentOffsetX=currentAnchorX-(currentAnchorX-currentOffsetX)*nextScaleValue/currentScaleValue;
 currentOffsetY=currentAnchorY-(currentAnchorY-currentOffsetY)*nextScaleValue/currentScaleValue;
 currentScaleValue=nextScaleValue;renderBlockMap();
}

currentMapCanvas.onkeydown=currentKeyboardEvent=>{
 const currentCharacterOffset=CHARACTER_CELL_KEY_OFFSETS[currentKeyboardEvent.key];
 if(currentKeyboardEvent.shiftKey&&currentCharacterOffset){currentKeyboardEvent.preventDefault();if(!canTraverseBridgeEdge(currentCharacterCell,{column:currentCharacterCell.column+currentCharacterOffset[0],row:currentCharacterCell.row+currentCharacterOffset[1]},currentMapRecord)){document.querySelector('#status').textContent='교량은 양끝 진입점으로만 이동할 수 있습니다.';return;}placeReviewCharacterCell(currentCharacterCell.column+currentCharacterOffset[0],currentCharacterCell.row+currentCharacterOffset[1]);return;}

 const mapKeyboardMoveByKey={ArrowLeft:[MAP_KEYBOARD_PAN_DISTANCE,0],ArrowRight:[-MAP_KEYBOARD_PAN_DISTANCE,0],ArrowUp:[0,MAP_KEYBOARD_PAN_DISTANCE],ArrowDown:[0,-MAP_KEYBOARD_PAN_DISTANCE]}[currentKeyboardEvent.key];
 if(mapKeyboardMoveByKey){currentKeyboardEvent.preventDefault();currentOffsetX+=mapKeyboardMoveByKey[0];currentOffsetY+=mapKeyboardMoveByKey[1];renderBlockMap();return}
 if(currentKeyboardEvent.key==='+'||currentKeyboardEvent.key==='='){currentKeyboardEvent.preventDefault();changeMapZoom(MAP_ZOOM_FACTOR);return}
 if(currentKeyboardEvent.key==='-'){currentKeyboardEvent.preventDefault();changeMapZoom(1/MAP_ZOOM_FACTOR);return}
 if(currentKeyboardEvent.key==='0'){currentKeyboardEvent.preventDefault();renderBlockMap(true)}
};
currentMapCanvas.addEventListener('wheel',currentPointerEvent=>{currentPointerEvent.preventDefault();const currentCanvasBounds=currentMapCanvas.getBoundingClientRect();changeMapZoom(Math.exp(-Math.max(-100,Math.min(100,currentPointerEvent.deltaY))*0.002),currentPointerEvent.clientX-currentCanvasBounds.left,currentPointerEvent.clientY-currentCanvasBounds.top)},{passive:false,signal});
function resolveEditorPointerTarget(currentPointerEvent,currentToolName,currentIncludeGeometry=false){
 if(!isFieldMapReview||!currentFieldFrame)return null;
 const currentCanvasBounds=currentMapCanvas.getBoundingClientRect();
 const currentWorldPoint={x:(currentPointerEvent.clientX-currentCanvasBounds.left-currentOffsetX)/currentScaleValue,y:(currentPointerEvent.clientY-currentCanvasBounds.top-currentOffsetY)/currentScaleValue};
 if(currentToolName===brushTool.delete)return currentSharedFieldView.pickEditorBillboard(currentWorldPoint,currentIncludeGeometry);
 return pickFieldReviewSurface(currentWorldPoint,currentFieldFrame,currentToolName===brushTool.wall,currentIncludeGeometry);
}
const currentBrushControls=currentMapCanvas.dataset.storyStage?null:installMapBrushControls(currentMapCanvas,resolveEditorPointerTarget);
window.mapReviewClearHover=()=>currentSharedFieldView?.showEditorHover(null);
function updateEditorHoverTarget(currentPointerEvent){
 const currentTargetRecord=window.mapReviewEditingEnabled?resolveEditorPointerTarget(currentPointerEvent,window.mapReviewBrushTool,true):null;
 currentSharedFieldView?.showEditorHover(currentTargetRecord);
}
currentMapCanvas.onpointerleave=()=>window.mapReviewClearHover();
currentMapCanvas.onpointerdown=currentPointerEvent=>{if(currentPointerEvent.button!==0 || activeMapPointer || window.mapReviewBrushActive)return;if(currentBrushControls?.beginBrushStroke(currentPointerEvent)){suppressMarkerClick=true;return;}suppressMarkerClick=false;activeMapPointer={id:currentPointerEvent.pointerId,x:currentPointerEvent.clientX,y:currentPointerEvent.clientY,offsetX:currentOffsetX,offsetY:currentOffsetY};currentMapCanvas.setPointerCapture(currentPointerEvent.pointerId)};
let pendingMapDragFrame=null;
function scheduleMapDragRender(){if(pendingMapDragFrame!==null)return;pendingMapDragFrame=requestAnimationFrame(()=>{pendingMapDragFrame=null;renderBlockMap();});}
window.addEventListener('pagehide',()=>{if(pendingMapDragFrame!==null)cancelAnimationFrame(pendingMapDragFrame);},{once:true});
currentMapCanvas.onpointermove=currentPointerEvent=>{updateEditorHoverTarget(currentPointerEvent);if(currentBrushControls?.moveBrushStroke(currentPointerEvent))return;if(!activeMapPointer||activeMapPointer.id!==currentPointerEvent.pointerId)return;const currentDeltaX=currentPointerEvent.clientX-activeMapPointer.x,currentDeltaY=currentPointerEvent.clientY-activeMapPointer.y;if(!suppressMarkerClick&&Math.hypot(currentDeltaX,currentDeltaY)<MAP_DRAG_THRESHOLD)return;suppressMarkerClick=true;currentMapCanvas.style.cursor='grabbing';currentOffsetX=activeMapPointer.offsetX+currentDeltaX;currentOffsetY=activeMapPointer.offsetY+currentDeltaY;scheduleMapDragRender()};
function finishMapDrag(currentPointerEvent){if(activeMapPointer && activeMapPointer.id!==currentPointerEvent.pointerId)return;activeMapPointer=null;currentMapCanvas.style.cursor='grab'}
currentMapCanvas.onpointerup=currentPointerEvent=>{currentBrushControls?.finishBrushStroke(false,currentPointerEvent.pointerId);finishMapDrag(currentPointerEvent);};currentMapCanvas.onpointercancel=currentPointerEvent=>{currentBrushControls?.finishBrushStroke(true,currentPointerEvent.pointerId);finishMapDrag(currentPointerEvent);};currentMapCanvas.onlostpointercapture=currentPointerEvent=>{currentBrushControls?.finishBrushStroke(false,currentPointerEvent.pointerId);finishMapDrag(currentPointerEvent);};

if(document.querySelector('#show-character'))document.querySelector('#show-character').onchange=()=>renderBlockMap();
if(document.querySelector('#actor-shadow-profile'))document.querySelector('#actor-shadow-profile').onchange=currentEvent=>window.mapReviewDisplayOptions(readReviewOption('show-character'),readReviewOption('show-safe-boundary'),readReviewOption('edges'),currentEvent.target.value);

function centerCharacterView(){
 currentScaleValue=gameRenderMetrics.defaultZoom;
 const currentCharacterPoint=projectReviewCharacter();
 currentOffsetX=currentMapCanvas.clientWidth/2-currentCharacterPoint.x*currentScaleValue;
 currentOffsetY=currentMapCanvas.clientHeight/2-(currentCharacterPoint.y-reviewCharacterRecord.displayHeight/2)*currentScaleValue;
 renderBlockMap();
}
const currentCameraActions={
 'fit':()=>renderBlockMap(true),
 'zoom-in':()=>changeMapZoom(MAP_ZOOM_FACTOR),
 'zoom-out':()=>changeMapZoom(1/MAP_ZOOM_FACTOR),
 'actual-size':()=>{centerCharacterView();changeMapZoom(1/currentScaleValue);},
};
window.mapReviewCameraControls=(currentActionName)=>{
 if(!Object.hasOwn(currentCameraActions,currentActionName))throw Error('지원하지 않는 맵 시점 명령입니다.');
 currentCameraActions[currentActionName]();
 return `${currentCameraRotation*QUARTER_TURN_DEGREES+"°"} · 확대 ${Math.round(currentScaleValue*100)}%`;
};
for(const currentActionName of Object.keys(currentCameraActions)){
 const currentActionElement=document.getElementById(currentActionName);
 if(currentActionElement)currentActionElement.onclick=()=>{if(currentActionElement.getAttribute('aria-disabled')==='true')return;window.mapReviewCameraControls(currentActionName);};
}

// 표준 UI는 상태만 전달하고 모든 렌더링·시점 갱신은 브라우저에서 수행한다.
window.mapReviewSelectMap=selectReviewMap;
window.mapReviewFocusBuilding=focusReviewBuilding;
function centerReviewCell({column,row}){
 const center=isFieldMapReview?projectSurfaceCell({column,row},currentMapRecord,{...currentMapRenderOptions,rotation:currentCameraRotation}):projectBlockVertex({column,row});
 currentScaleValue=1;currentOffsetX=currentMapCanvas.clientWidth/2-center.x;currentOffsetY=currentMapCanvas.clientHeight/2-center.y;
}
// 지도나 초안을 바꾸지 않고 현재 화면의 벽면 재질만 비교한다.
function displayWalls(overrides){
 const previous=wallComparison;
 wallComparison=overrides;
 try{renderBlockMap();}
 catch(error){
  wallComparison=previous;
  currentSharedFieldView.invalidateTerrain();
  renderBlockMap();
  throw error;
 }
}

const componentView={
 // 검수 요청 때만 픽셀을 읽고 성공·실패 모두 사용자가 보던 카메라와 표시 설정을 복원한다.
 async inspectMapRotations(beforeReviewRotation,{previewOnly=false}={}){
  const originalViewport=[currentScaleValue,currentOffsetX,currentOffsetY];
  const originalCameraRotation=currentCameraRotation;
  const rotationReviewRecords=[];
  try{
   for(const reviewQuarterTurns of [0,1,2,3]){
    await beforeReviewRotation?.(reviewQuarterTurns*QUARTER_TURN_DEGREES);
    currentMapLoadController.signal.throwIfAborted();
    currentCameraRotation=reviewQuarterTurns;
    if(!isFieldMapReview)currentTownCamera=createTownCamera(currentMapRecord,currentCameraRotation);
    const actorContacts=[];
    // 첫 방향이 현재 화면과 같으면 재생 중인 출구 고리가 남는다. 수치 비교는 매번 첫 프레임에서 시작한다.
    const resetReviewAnimations=!previewOnly && reviewQuarterTurns===0;
    renderSharedReviewMap(previewOnly,{resetReviewAnimations,actorContacts,character:true,safe:true,edges:false,tileEdges:false,blockedAreas:false});
    if(previewOnly){
     const image=await currentSharedFieldView.captureReviewFrame();
     currentMapLoadController.signal.throwIfAborted();
     rotationReviewRecords.push({actorContacts,map:currentMapRecord.id,angle:reviewQuarterTurns*QUARTER_TURN_DEGREES,
      character:currentCharacterCell,scale:currentScaleValue,image});
     continue;
    }
    const currentReviewFrame=isFieldMapReview?currentFieldFrame:createFieldReviewFrame(currentTownCamera.currentTownSurface,currentCameraRotation);
    rotationReviewRecords.push({actorContacts,map:currentMapRecord.id,angle:currentCameraRotation*QUARTER_TURN_DEGREES,
     character:currentCharacterCell,scale:currentScaleValue,
     ...currentSharedFieldView.inspectDisplayedLayers(currentMapRecord,currentReviewFrame)});
   }
   return rotationReviewRecords;
  }finally{
   [currentScaleValue,currentOffsetX,currentOffsetY]=originalViewport;
   currentCameraRotation=originalCameraRotation;
   if(!isFieldMapReview)currentTownCamera=createTownCamera(currentMapRecord,currentCameraRotation);
   if(!currentMapLoadController.signal.aborted)renderSharedReviewMap(false);
  }
 },
 wallKeys:Object.keys(currentTextureRecords).filter(key=>currentTextureRecords[key].tileCategory===WALL_CATEGORY),
 async compareWalls(overrides,texture,abortSignal){
  if(!isFieldMapReview || !this.wallKeys.includes(texture))throw Error('등록된 벽면을 선택하세요.');
  const entry=findReviewTexture(texture);
  if(!entry)throw Error('벽면 이미지를 찾을 수 없습니다.');
  const [key,record]=entry;
  const signal=AbortSignal.any([currentMapLoadController.signal,abortSignal]);
  if(!loadedTextureImages[key]){
   const images=await loadMapResourceImages([{key,url:new URL(record.path,import.meta.url).href}],{signal});
   signal.throwIfAborted();
   Object.assign(loadedTextureImages,images);
  }
  signal.throwIfAborted();
  currentSharedFieldView.addEditorTextures({[key]:loadedTextureImages[key]},{[texture]:key},{retainTerrain:true});
  displayWalls(overrides);
 },
 restoreWalls(){
  if(!wallComparison)return;
  displayWalls(null);
 },
 select(canvas,cells,pick){
  const keys=new Set(cells.map(cell=>[cell.column,cell.row].join(',')));
  selectionLayer={canvas,keys,pick};
  drawSelectedCells();
  return ()=>{
   selectionLayer=null;
   const context=canvas.getContext('2d');
   context.resetTransform();
   context.clearRect(0,0,canvas.width,canvas.height);
  };
 },
 read:()=>currentMapRecord,
 locate({buildingId,position}){
  if(buildingId)focusReviewBuilding(buildingId);
  else{
   centerReviewCell(position);
   renderBlockMap();
  }
  currentMapCanvas.scrollIntoView({block:'nearest'});
 }
};
window.mapReviewPreviewBillboard=(image,column,row,displayHeight,properties=null)=>{
 if(image===null){const previous=currentTemporaryBillboard;currentTemporaryBillboard=null;renderBlockMap();if(previous)currentSharedFieldView.removeTemporaryTexture(previous.textureKey);return;}
 if(!Number.isInteger(column)||!Number.isInteger(row)||column<0||row<0||column>=currentMapRecord.columns||row>=currentMapRecord.rows||!Number.isFinite(displayHeight)||displayHeight<=0||displayHeight>1000)throw Error('맵 범위의 좌표와 1–1000 높이를 입력하세요.');
 if(properties!==null){
  const keys=['anchorX','anchorY','groundFootprintColumns','groundFootprintRows','shadowOffsetColumn','shadowOffsetRow','shadowScaleX','shadowScaleY'];
  if(typeof properties!=='object'||Array.isArray(properties)||Object.keys(properties).some(k=>!keys.includes(k))||keys.some(k=>!Number.isFinite(properties[k]))||Math.abs(properties.anchorX)>16||Math.abs(properties.anchorY)>16||!['groundFootprintColumns','groundFootprintRows'].every(k=>Number.isInteger(properties[k])&&properties[k]>=1&&properties[k]<=8)||!['shadowOffsetColumn','shadowOffsetRow'].every(k=>Math.abs(properties[k])<=4)||!['shadowScaleX','shadowScaleY'].every(k=>properties[k]>=.001&&properties[k]<=4))throw Error('빌보드 앵커·점유·그림자 속성을 확인하세요.');
 }
 const textureKey='review-temporary-billboard-'+(++currentTemporaryBillboardSequence);
 currentSharedFieldView.addEditorTextures({[textureKey]:image},{});
 const previous=currentTemporaryBillboard;currentTemporaryBillboard={textureKey,column,row,displayHeight,properties};
 centerReviewCell({column,row});
 try{renderBlockMap();if(previous)currentSharedFieldView.removeTemporaryTexture(previous.textureKey);}catch(error){currentTemporaryBillboard=previous;renderBlockMap();currentSharedFieldView.removeTemporaryTexture(textureKey);throw error;}
};
window.mapReviewDisplayOptions=(currentCharacterVisible,currentBoundaryVisible,currentEdgesVisible,currentShadowProfileName='contrast',currentTileEdgesVisible=false,currentBlockedVisible=false)=>{
 const currentOptionValues=[currentCharacterVisible,currentBoundaryVisible,currentEdgesVisible,currentTileEdgesVisible,currentBlockedVisible];
 if(currentOptionValues.some(currentOptionValue=>typeof currentOptionValue!=='boolean'))throw Error('맵 표시 옵션은 참/거짓 값이어야 합니다.');
 if(!['baseline','contrast','broad'].includes(currentShadowProfileName))throw Error('지원하지 않는 캐릭터 그림자 검수안입니다.');
 Object.assign(currentDisplayOptions,{'show-character':currentCharacterVisible,'show-safe-boundary':currentBoundaryVisible,edges:currentEdgesVisible,'tile-edges':currentTileEdgesVisible,'blocked-areas':currentBlockedVisible,'shadow-profile':currentShadowProfileName});
 renderBlockMap();
};
window.mapReviewControlOptions=()=>({maps:availableMapRecords.map(currentMapEntry=>[currentMapEntry.name,currentMapEntry.id]),selected:selectedMapIdentifier,townSpecific:isTownSpecificReviewPage,field:isFieldMapReview,buildings:currentMapRecord.buildings.map(currentBuildingEntry=>[currentBuildingEntry.name,currentBuildingEntry.id])});


window.mapReviewCreateExportImage=async()=>{
 if(!currentSharedFieldView)throw Error('야외필드·도시맵에서 사용할 수 있습니다.');
 const currentGroundPoints=isFieldMapReview?currentFieldFrame.points:[{column:0,row:0},{column:currentMapRecord.columns,row:0},{column:0,row:currentMapRecord.rows},{column:currentMapRecord.columns,row:currentMapRecord.rows}].map(projectBlockVertex);
 try{
  renderSharedReviewMap(false,{tileEdges:readReviewOption('tile-edges'),blockedAreas:false});
  return await currentSharedFieldView.exportWholeMapImage(currentGroundPoints);
 }finally{
  renderBlockMap();
 }
};
window.mapReviewExportImage=async()=>{
 const currentExportImage=await window.mapReviewCreateExportImage();
 const currentDownloadLink=document.getElementById('map-export-download');
 if(!currentDownloadLink)throw Error('다운로드 영역이 없습니다. 검수 화면을 새로고침하세요.');
 currentDownloadLink.href=currentExportImage.src;
 currentDownloadLink.download=`${currentMapRecord.id}-full-map-${new Date().toISOString().replace(/[:.]/g,'-')}.png`;
 currentDownloadLink.hidden=false;
 currentDownloadLink.textContent=`전체 맵 PNG 다운로드 (${currentExportImage.width}×${currentExportImage.height})`;
 currentDownloadLink.click();
 renderBlockMap();
 return `전체 맵 PNG 저장 · ${currentExportImage.width}×${currentExportImage.height}px · 이동금지 영역 제외 · 타일 경계 ${readReviewOption('tile-edges')?'포함':'제외'}`;
};

if(document.querySelector('#blocked-areas'))document.querySelector('#blocked-areas').onchange=()=>renderBlockMap();

// 편집 초안도 동일한 공용 렌더러와 리소스 로더로 표시한다.
window.mapReviewApplyDraft=async(currentDraftRecord,{signal}={})=>{
 signal?.throwIfAborted();
 if(!isFieldMapReview||currentDraftRecord.id!==currentMapRecord.id)throw Error('현재 불러온 야외필드와 편집 맵이 다릅니다. 먼저 해당 맵을 불러오세요.');
 const currentDraftKeys=collectMapResourceKeys(currentDraftRecord,'field');
 const currentDraftTextures={},currentDraftGameKeys={};
 for(const currentResourceKey of currentDraftKeys){
  const currentCatalogEntry=findReviewTexture(currentResourceKey);
  if(!currentCatalogEntry)throw Error('초안 리소스가 없습니다: '+currentResourceKey);
  currentDraftTextures[currentCatalogEntry[0]]=currentCatalogEntry[1];currentDraftGameKeys[currentResourceKey]=currentCatalogEntry[0];
 }
 const currentDraftImages=await loadMapResourceImages(Object.entries(currentDraftTextures).filter(([currentTextureKey])=>!loadedTextureImages[currentTextureKey]).map(([currentTextureKey,currentTextureRecord])=>({key:currentTextureKey,url:new URL(currentTextureRecord.path,import.meta.url).href})),{signal:signal?AbortSignal.any([signal,currentMapLoadController.signal]):currentMapLoadController.signal});
 signal?.throwIfAborted();currentMapLoadController.signal.throwIfAborted();
 Object.assign(loadedTextureImages,currentDraftImages);
 currentSharedFieldView.addEditorTextures(loadedTextureImages,currentDraftGameKeys);
 const previousMap={...currentMapRecord},previousKeys={...currentSelectedGameKeys},previousFrame=currentFieldFrame;
 try{
  Object.assign(currentSelectedGameKeys,currentDraftGameKeys);
  Object.assign(currentMapRecord,currentDraftRecord);
  currentFieldFrame=null;
  renderBlockMap();
 }catch(error){
  for(const key of Object.keys(currentMapRecord))delete currentMapRecord[key];
  Object.assign(currentMapRecord,previousMap);
  for(const key of Object.keys(currentSelectedGameKeys))delete currentSelectedGameKeys[key];
  Object.assign(currentSelectedGameKeys,previousKeys);currentFieldFrame=previousFrame;
  try{renderBlockMap();}catch{throw Error('미리보기 적용과 기존 화면 복원에 실패했습니다. 필요한 경우 초안 JSON을 내려받은 뒤 페이지를 다시 열어 확인하세요. 검증 전 셀 입력은 파일에 포함되지 않습니다.',{cause:error});}
  throw error;
 }
};

// 스토리 검수에는 편집 원장이나 저장 명령을 노출하지 않는다.
function storyField(){
 if(!currentMapCanvas.dataset.storyStage)throw Error('스토리 검수 지도를 선택하세요.');
 const point=([column,row])=>({column,row});
 const centers=new Map(currentFieldFrame?.cells.map(({cell,center})=>[[cell.column,cell.row].join(),center]));
 if(!isFieldMapReview){
  for(let row=0;row<currentMapRecord.rows;row++)for(let column=0;column<currentMapRecord.columns;column++){
   centers.set([column,row].join(),projectBlockVertex({column,row}));
  }
 }
 const snapshot=()=>[currentScaleValue,currentOffsetX,currentOffsetY];
 let start=snapshot();
 return {
  check(cell,from){
   if(!centers.has(cell.join())||currentBlockedCells.has(cell.join()))throw Error(cell.join()+' 이동 불가 셀입니다.');
   if(!isFieldMapReview){
    if(from&&Math.abs(cell[0]-from[0])+Math.abs(cell[1]-from[1])!==1)throw Error('마을 경로는 인접한 칸으로 연결하세요.');
    return;
   }
   const height=([x,y])=>findBridgeSurface({column:x,row:y},currentMapRecord)?.elevation??currentMapRecord.elevations[y][x];
   const same=(position,[x,y])=>position.column===x&&position.row===y;
   const ramp=(a,b)=>currentMapRecord.ramps?.some(edge=>same(edge.start,a)&&same(edge.end,b));
   const allowedHeight=(a,b)=>currentMapRecord.terrainMovementVersion===2?Math.abs(height(a)-height(b))<=1:
     height(a)===height(b)||ramp(a,b)||ramp(b,a);
   if(from&&(!allowedHeight(cell,from)||Math.abs(cell[0]-from[0])+Math.abs(cell[1]-from[1])!==1||
     !canTraverseBridgeEdge(point(from),point(cell),currentMapRecord)))throw Error(from.join()+' → '+cell.join()+' 연결을 확인하세요.');
  },
  begin(){start=snapshot();},
  fit(){renderSharedReviewMap(true);},
  draw(state){
   storyFrame=state;
   const camera=state.camera;
   if(camera){
    const from=centers.get(camera.cell.join()),to=camera.to?centers.get(camera.to.join()):from;
    const mix=(a,b)=>a+(b-a)*camera.t;
    const center=axis=>from[axis]+(to[axis]-from[axis])*(camera.progress||0);
    const zoom=Math.min(MAX_MAP_SCALE,Math.max(MIN_MAP_SCALE,camera.zoom));
    currentScaleValue=mix(start[0],zoom);
    // 게임과 같은 월드 좌표에서 중심점을 보간한 뒤 현재 배율을 적용한다.
    const cameraOffsetAt=(half,offset,axis)=>{
     const origin=(half-offset)/start[0];
     return half-mix(origin,center(axis))*currentScaleValue;
    };
    currentOffsetX=cameraOffsetAt(currentMapCanvas.clientWidth/2,start[1],'x');
    currentOffsetY=cameraOffsetAt(currentMapCanvas.clientHeight/2,start[2],'y');
   }
   currentMapCanvas.style.opacity=String(1-state.fade);
   renderSharedReviewMap(false);
  }
 };
}

return {mapGridSize,storyField,componentView};
}
