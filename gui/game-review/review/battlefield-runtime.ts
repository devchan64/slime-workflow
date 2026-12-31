import {createEffectController} from './battlefield-controller';
import type {PreviewSettings} from './battlefield-preview';
import {createTargetReview} from './battlefield-targets';
import {collectMapResourceKeys} from '../packages/field-renderer/map-resource-plan';
import {createGame} from '../src/game/createGame';
import {BattlefieldReviewGame} from './battlefield-game';
import type {State,Battlefield} from '../src/client/types';
import {noticeText} from '../src/client/notice';
import {t,type Locale} from '../src/i18n';
import currentBattleFixtures from '../src/dev/community-battlefield.json';
import {createOfficialBattlefieldFixtures} from './battlefield-fixtures';
import {BATTLE_UNIT_SIDE} from '../src/client/actorContract';
const RANDOM_FIELD_SELECTION = 'random';
const CAMERA_REVIEW_ACTION = {zoomOut: 'zoom-out', zoomIn: 'zoom-in', fit: 'fit', reset: 'reset'} as const;
const ALL_REVIEW_FIELDS = 'all';


const BATTLE_REVIEW_POLL_MS=50;
const BATTLE_REVIEW_ZOOM_STEP=0.15;
const BATTLE_REVIEW_PREPARE_MS=60000;
const BATTLE_CANVAS_ASPECT_RATIO='4 / 3';
const BATTLE_REVIEW_FIXTURES=currentBattleFixtures as unknown as State[];


export function mountBattlefieldReview(currentReviewRoot:HTMLElement,currentReviewOptions:{field:string;targetReview?:boolean;onPreview?:(data:object)=>void;onTarget?:(id:string|null)=>void;locale:Locale;overview:boolean;controls:boolean;fixtures?:State[];battlefields?:Battlefield[]}){
 if(currentReviewOptions.fixtures&&currentReviewOptions.battlefields)throw new Error('전투필드 데이터 입력이 중복되었습니다.');
 const targetReview = currentReviewOptions.targetReview === true;
 let effects:ReturnType<typeof createEffectController>|undefined;
 if(targetReview && !currentReviewOptions.battlefields?.length)throw new Error('체급 검수에는 등록된 전투필드가 필요합니다.');
 const currentSourceFixtures=currentReviewOptions.battlefields?createOfficialBattlefieldFixtures(currentReviewOptions.battlefields,BATTLE_REVIEW_FIXTURES):currentReviewOptions.fixtures??BATTLE_REVIEW_FIXTURES;
 if(!Array.isArray(currentSourceFixtures)||!currentSourceFixtures.length)throw new Error('등록된 검수 전투필드가 없습니다.');
 // 검수는 서버의 차단 지형만 보여 준다. 샘플의 전술 경로는 다른 전투필드의 실제 이동 범위가 아니다.
 const currentReviewFixtures=currentSourceFixtures.map(currentSourceFixture=>{
  const currentReviewFixture=targetReview ? createTargetReview(currentSourceFixture) : structuredClone(currentSourceFixture);
  if(currentReviewFixture.battle)currentReviewFixture.battle.tactics.moves=[];
  return currentReviewFixture;
 });
 const currentSeenFields=new Set<string>();
 const currentReviewChoices:[string,string][]=currentReviewFixtures.map((currentFixtureRecord):[string,string]=>{
  const currentFieldRecord=currentFixtureRecord?.battle?.field;
  if(!currentFieldRecord||typeof currentFieldRecord.name!=='string'||!currentFieldRecord.name.trim()||typeof currentFieldRecord.id!=='string'||!currentFieldRecord.id.trim()||currentSeenFields.has(currentFieldRecord.id))throw new Error('검수 전투필드의 이름·ID가 없거나 중복되었습니다.');
  currentSeenFields.add(currentFieldRecord.id);
  return [currentFieldRecord.name,currentFieldRecord.id];
 });
 const currentDefaultField=currentReviewChoices[0][1];
 let currentSelectedField=currentDefaultField;
 let currentReviewStatus='화면 준비 중';
 let currentReviewDisposed=false;
 let currentSelectionEpoch=0;
 let currentCameraAction:((currentActionName:string)=>void)|null=null;
 let currentCameraReady=false;
 let currentSpawnRegionsVisible=!targetReview;
 let currentSpawnRegionSetter:((currentRegionsVisible:boolean)=>void)|null=null;
 let currentBlockedMarksVisible=!targetReview;
 let currentBlockedMarkSetter:((currentVisible:boolean)=>void)|null=null;
 let currentReleaseCallbacks:(()=>void)[]=[];
 const currentGalleryElement=document.createElement('main');
 currentGalleryElement.id='gallery';
 const currentStatusElement=document.createElement('div');
 currentStatusElement.id='status';
 const currentFieldSelector=document.createElement('select');
 currentFieldSelector.setAttribute('aria-label','전투필드 선택');
 for(const [currentFieldLabel,currentFieldIdentifier] of currentReviewChoices){
  const currentFieldOption=document.createElement('option');currentFieldOption.value=currentFieldIdentifier;currentFieldOption.textContent=currentFieldLabel;currentFieldSelector.append(currentFieldOption);
 }
 if(currentReviewOptions.controls){
  const currentHeaderElement=document.createElement('header');
  const currentHeadingElement=document.createElement('h1');currentHeadingElement.textContent='전투필드 · 지형 검수';
  currentHeaderElement.append(currentHeadingElement,currentFieldSelector,currentStatusElement);currentReviewRoot.append(currentHeaderElement);
 }
 currentReviewRoot.append(currentGalleryElement);
 function updateReviewStatus(currentStatusMessage:string){currentReviewStatus=currentStatusMessage;currentStatusElement.textContent=currentStatusMessage;}
 function releaseReviewSelection(){
  currentSelectionEpoch++;
  effects?.dispose();effects=undefined;
  currentCameraAction=null;currentCameraReady=false;currentSpawnRegionSetter=null;currentBlockedMarkSetter=null;
  for(const currentReleaseCallback of currentReleaseCallbacks)currentReleaseCallback();
  currentReleaseCallbacks=[];
  currentGalleryElement.replaceChildren();
 }
 function selectReviewField(currentFieldIdentifier:string){
  if(currentReviewDisposed)throw new Error('해제된 전투필드 검수 화면입니다.');
  if(!currentReviewChoices.some(currentChoiceRecord=>currentChoiceRecord[1]===currentFieldIdentifier))throw new Error('존재하지 않는 전투필드입니다.');
  releaseReviewSelection();
  currentReviewOptions.onTarget?.(null);
  currentSelectedField=currentFieldIdentifier;
  currentFieldSelector.value=currentFieldIdentifier;
  const currentFixtureRecord=structuredClone(currentReviewFixtures.find(currentFixtureRecord=>currentFixtureRecord.battle!.field.id===currentSelectedField)!);
  const currentRenderEpoch=currentSelectionEpoch;
  updateReviewStatus(`${currentFixtureRecord.battle!.field.name} 준비 중`);
   const currentBattleRecord=currentFixtureRecord.battle!;
   const currentFieldRecord=currentBattleRecord.field!;
   const currentSectionElement=document.createElement('section');
   const currentTitleElement=document.createElement('h2');currentTitleElement.textContent=(currentFieldRecord.selection===RANDOM_FIELD_SELECTION?'랜덤 · ':'이벤트 고정 · ')+currentFieldRecord.name;
   const currentCanvasElement=document.createElement('div');currentCanvasElement.setAttribute('role','img');currentCanvasElement.setAttribute('aria-label',`${currentFieldRecord.name} 전투필드 미리보기 · ${currentFieldRecord.columns}×${currentFieldRecord.rows} 타일`);
   // WebGL 표시 영역의 종횡비·클리핑만 지정한다. UI 테마는 Gradio가 담당한다.
   currentCanvasElement.style.aspectRatio=BATTLE_CANVAS_ASPECT_RATIO;
   currentCanvasElement.style.position='relative';
   currentCanvasElement.style.overflow='hidden';
   const currentStageElement=document.createElement('div');
   currentStageElement.append(currentCanvasElement);
   if(currentReviewOptions.controls)currentSectionElement.append(currentTitleElement);
   currentSectionElement.append(currentStageElement);
   currentGalleryElement.append(currentSectionElement);
   const currentSelectionActive=()=>!currentReviewDisposed&&currentSelectionEpoch===currentRenderEpoch;
   const reportReviewFailure=(currentFailureMessage:string)=>{
    if(!currentSelectionActive())return;
    updateReviewStatus(`전투필드 로드 실패: ${currentFailureMessage}`);
    releaseReviewSelection();
   };
   const {game:currentGameInstance,scene:currentSceneInstance}=createGame(currentCanvasElement,position=>{
    if(currentSelectionActive())effects?.pick(position);
   },()=>{
    if(!currentSelectionActive())return;
    currentCameraReady=true;
    if(targetReview)currentSceneInstance.fitBattlefieldView();
    updateReviewStatus(`${currentFieldRecord.name} 렌더링 완료 · ${currentFieldRecord.columns}×${currentFieldRecord.rows} 타일`);
   },currentFailureNotice=>reportReviewFailure(noticeText(currentFailureNotice,currentReviewOptions.locale,t)),BattlefieldReviewGame,collectMapResourceKeys(currentFieldRecord,'battle'),[...new Set(currentBattleRecord.units.map(currentUnitRecord=>currentUnitRecord.side===BATTLE_UNIT_SIDE.enemy?(currentUnitRecord.monsterTypeId??currentUnitRecord.appearance??'slime'):'human'))]);
   currentSceneInstance.battleReview=true;
   if(targetReview){
    currentCanvasElement.setAttribute('role','group');
    currentCanvasElement.classList.add('canvas-wrap');
    currentCanvasElement.tabIndex=0;
    effects=createEffectController(currentSceneInstance,currentFixtureRecord,
      id=>currentReviewOptions.onTarget?.(id),data=>currentReviewOptions.onPreview?.(data));
   }
   currentSpawnRegionSetter=currentRegionsVisible=>currentSceneInstance.setBattleSpawnRegions(currentRegionsVisible);
   currentSpawnRegionSetter(currentSpawnRegionsVisible);
   currentBlockedMarkSetter=currentVisible=>currentSceneInstance.setBattleMode(targetReview?'ATTACK':currentVisible?'MOVE':null);
   currentCameraAction=currentActionName=>{
    if(!currentCameraReady)throw new Error('전투필드를 불러온 뒤 화면 조정을 사용할 수 있습니다.');
    if(currentActionName===CAMERA_REVIEW_ACTION.zoomOut)currentSceneInstance.adjustZoom(-BATTLE_REVIEW_ZOOM_STEP);
    else if(currentActionName===CAMERA_REVIEW_ACTION.zoomIn)currentSceneInstance.adjustZoom(BATTLE_REVIEW_ZOOM_STEP);
    else if(currentActionName===CAMERA_REVIEW_ACTION.fit)currentSceneInstance.fitBattlefieldView();
    else if(currentActionName===CAMERA_REVIEW_ACTION.reset)currentSceneInstance.focus();
    else throw new Error('지원하지 않는 전투필드 화면 조정입니다.');
   };
   if(currentReviewOptions.controls){
    const currentCameraMenu=document.createElement('nav');currentCameraMenu.setAttribute('aria-label','맵 화면 조정');
    for(const [currentActionName,currentButtonLabel] of [[CAMERA_REVIEW_ACTION.zoomOut,'맵 축소'],[CAMERA_REVIEW_ACTION.zoomIn,'맵 확대'],[CAMERA_REVIEW_ACTION.fit,'전체 보기'],[CAMERA_REVIEW_ACTION.reset,'시점 복귀']]){
     const currentActionButton=document.createElement('button');currentActionButton.textContent=currentButtonLabel;
     currentActionButton.onclick=()=>currentCameraAction?.(currentActionName);currentCameraMenu.append(currentActionButton);
    }
    currentSectionElement.prepend(currentCameraMenu);
   }
   const currentPreparationStarted=performance.now();
   const currentPreparationTimer=setInterval(()=>{
    if(!currentSelectionActive())return;
    if(performance.now()-currentPreparationStarted>BATTLE_REVIEW_PREPARE_MS){reportReviewFailure('지형·장면 준비가 60초 안에 완료되지 않았습니다.');return;}
    if(!currentSceneInstance.sys.isActive()||!currentSceneInstance.textures.exists('meadow-terrain'))return;
    clearInterval(currentPreparationTimer);
    if(effects){void effects.start().catch(error=>reportReviewFailure(String(error)));return;}
    try{currentSceneInstance.setState(currentFixtureRecord);currentBlockedMarkSetter?.(currentBlockedMarksVisible);}catch(currentPreparationError){reportReviewFailure(currentPreparationError instanceof Error?currentPreparationError.message:String(currentPreparationError));}
   },BATTLE_REVIEW_POLL_MS);
   currentReleaseCallbacks.push(()=>{clearInterval(currentPreparationTimer);currentGameInstance.destroy(true);});
 }
 currentFieldSelector.onchange=()=>selectReviewField(currentFieldSelector.value);
 // 이전 전체 비교 링크는 첫 번째 개별 전투필드로 전환한다.
 try{selectReviewField(currentReviewOptions.field===ALL_REVIEW_FIELDS?currentDefaultField:currentReviewOptions.field);}catch(currentMountError){releaseReviewSelection();throw currentMountError;}
 return {
  readState:()=>({choices:currentReviewChoices.map(currentChoiceRecord=>[...currentChoiceRecord]),field:currentSelectedField,status:currentReviewStatus,cameraReady:currentCameraReady,spawnRegionsVisible:currentSpawnRegionsVisible,blockedMarksVisible:currentBlockedMarksVisible}),
  selectField:selectReviewField,
  configurePreview(patch:Partial<PreviewSettings>){if(currentCameraReady)effects?.configure(patch);},
  selectTarget(id:string|null){if(currentCameraReady)effects?.select(id);},
  setSpawnRegionsVisible(currentRegionsVisible:boolean){if(typeof currentRegionsVisible!=='boolean')throw new Error('스폰지역 표시 값은 참/거짓이어야 합니다.');currentSpawnRegionsVisible=currentRegionsVisible;currentSpawnRegionSetter?.(currentRegionsVisible);},
  setBlockedMarksVisible(currentVisible:boolean){if(typeof currentVisible!=='boolean')throw new Error('차단 표시 값은 참/거짓이어야 합니다.');currentBlockedMarksVisible=currentVisible;currentBlockedMarkSetter?.(currentVisible);},
  adjustCamera(currentActionName:string){if(!currentCameraAction)throw new Error('전투필드를 먼저 불러오세요.');currentCameraAction(currentActionName);},
  dispose(){if(currentReviewDisposed)return;currentReviewDisposed=true;releaseReviewSelection();currentReviewRoot.replaceChildren();},
 };
}
