import test from 'node:test';
import assert from 'node:assert/strict';
import {compareDraftOcclusion,inspectDraftOcclusion} from '../../gui/mapDraftOcclusion.mjs';

function createReviewFrames(coveredRatioValue){
  return [0,90,180,270].map(currentReviewAngle=>({
    angle:currentReviewAngle,map:'sample',character:{column:3,row:4},scale:1,
    missingSourceIds:[],captureLayerErrors:[],unavailableLayerIds:[],roadCoverRecords:[],
    measuredLayerRecords:[{id:'crate',kind:'scenery',position:{column:2,row:1},coveredRatio:coveredRatioValue,
      coveringLayerAreas:coveredRatioValue?[{id:'tree'}]:[]}],
  }));
}
test('네 방향에서 신규·증가·감소·해소를 구분하고 같은 가림은 생략한다',()=>{
  const originalReviewFrames=createReviewFrames(.5);
  const draftReviewFrames=createReviewFrames(.7);
  originalReviewFrames[0].measuredLayerRecords[0].coveredRatio=0;
  draftReviewFrames[2].measuredLayerRecords[0].coveredRatio=.2;
  draftReviewFrames[3].measuredLayerRecords[0].coveredRatio=0;
  const comparedReviewRows=compareDraftOcclusion(originalReviewFrames,draftReviewFrames.reverse(),'sample');
  assert.deepEqual(comparedReviewRows.map(currentReviewRow=>currentReviewRow.changedLayerRows[0].coverChangeLabel),['신규','증가','감소','해소']);
  assert.ok(compareDraftOcclusion(originalReviewFrames,originalReviewFrames,'sample').every(currentReviewRow=>!currentReviewRow.changedLayerRows.length));
});
test('같은 ID의 소품 이동과 도로·명패 근사를 분리하고 누락은 해소로 세지 않는다',()=>{
  const originalReviewFrames=createReviewFrames(.5);
  const draftReviewFrames=createReviewFrames(.5);
  const movedLayerRecord=draftReviewFrames[0].measuredLayerRecords[0];
  movedLayerRecord.position.column=5;
  draftReviewFrames[0].roadCoverRecords.push({...movedLayerRecord,kind:'road',coveringLayerAreas:[{id:'label',approximate:true}]});
  draftReviewFrames[1].missingSourceIds.push('tree');
  draftReviewFrames[1].measuredLayerRecords=[];
  const comparedReviewRows=compareDraftOcclusion(originalReviewFrames,draftReviewFrames,'sample');
  const [movedLayerRow,roadLayerRow]=comparedReviewRows[0].changedLayerRows;
  assert.match(movedLayerRow.afterLayerText,/\(5, 1\).*tree/);
  assert.match(roadLayerRow.afterLayerText,/label.*명패 근사/);
  assert.equal(comparedReviewRows[1].changedLayerRows[0].coverChangeLabel,'미판정');
});
test('누락된 시점이나 다른 지도·배율·관찰 칸의 비교를 거부한다',()=>{
  for(const invalidFramePatch of [{map:'elsewhere'},{scale:2},{character:{column:0,row:4}},{angle:90}]){
    const draftReviewFrames=createReviewFrames(0);
    Object.assign(draftReviewFrames[0],invalidFramePatch);
    assert.throws(()=>compareDraftOcclusion(createReviewFrames(0),draftReviewFrames,'sample'));
  }
});
test('측정 성공·원본 적용 실패·취소 후 모두 검증된 초안을 복원한다',async()=>{
  for(const failureTestStage of ['none','load','measure']){
    const appliedRenderList=[];
    const originalMapRender={id:'sample'},draftMapRender={id:'sample'};
    const inspectionResult=inspectDraftOcclusion(originalMapRender,draftMapRender,async currentMapRender=>{
      appliedRenderList.push(currentMapRender);
      if(currentMapRender===originalMapRender && failureTestStage==='load')throw Error('load');
    },async checkingOriginalMap=>{
      if(checkingOriginalMap && failureTestStage==='measure')throw Error('measure');
      return createReviewFrames(checkingOriginalMap?0:.5);
    });
    if(failureTestStage==='none')assert.equal((await inspectionResult).length,4);
    else await assert.rejects(inspectionResult,{message:failureTestStage});
    assert.equal(appliedRenderList[0],originalMapRender);
    assert.equal(appliedRenderList[1],draftMapRender);
  }
});

import {buildSync} from '../../gui/node_modules/esbuild/lib/main.js';
import {fileURLToPath} from 'node:url';
import vm from 'node:vm';

// 실제 JSX 이벤트를 실행하되 DOM과 React 상태 저장소만 대체한다.
test('비교창은 편집 복귀나 검사만으로 저장하지 않고 명시적으로 누른 경우에만 저장한다',async()=>{
  const compiledReviewModule=buildSync({
    entryPoints:[fileURLToPath(new URL('../../gui/MapDraftWarning.jsx',import.meta.url))],
    write:false,bundle:true,platform:'node',format:'cjs',external:['react'],
  }).outputFiles[0].text;
  const reviewHookValues=[];
  let nextHookIndex=0;
  function useReviewState(initialHookValue){
    const currentHookIndex=nextHookIndex++;
    if(!(currentHookIndex in reviewHookValues))reviewHookValues[currentHookIndex]=initialHookValue;
    return [reviewHookValues[currentHookIndex],updatedHookValue=>{reviewHookValues[currentHookIndex]=updatedHookValue;}];
  }
  const activeDialogElement={isConnected:true,open:false,showModal(){this.open=true;},close(){this.open=false;}};
  const renderedReviewButtons=new Map();
  const reviewReactStub={
    useState:useReviewState,useId:()=>'id',useRef:initialRefValue=>useReviewState({current:initialRefValue})[0],
    createElement(elementTypeName,elementPropsValue,...elementChildList){
      if(typeof elementTypeName==='function')return elementTypeName({...elementPropsValue,children:elementChildList[0]});
      if(elementTypeName==='dialog')elementPropsValue.ref.current=activeDialogElement;
      if(elementTypeName==='button')renderedReviewButtons.set(elementChildList[0],elementPropsValue);
    },
  };
  const reviewModuleExports={};
  vm.runInNewContext(compiledReviewModule,{module:reviewModuleExports,require:()=>reviewReactStub,window:{},requestAnimationFrame:frameRenderCallback=>frameRenderCallback()});
  let actualSaveCount=0;
  const draftWarningProps={
    originalMapRender:{id:'sample'},draftMapRender:{id:'sample'},applyMapPreview:async()=>{},
    currentComponentView:{async inspectMapRotations(reportReviewProgress){await reportReviewProgress(0);return createReviewFrames(.5);}},
    saveReviewedDraft:()=>actualSaveCount++,
  };
  function renderReviewButtons(){
    nextHookIndex=0;
    renderedReviewButtons.clear();
    reviewModuleExports.exports.default(draftWarningProps);
  }
  renderReviewButtons();
  const compareButtonLabel='저장 전 네 방향 가림 비교';
  const confirmButtonLabel='검증된 초안 저장';
  assert.ok(!renderedReviewButtons.has(confirmButtonLabel));
  await renderedReviewButtons.get(compareButtonLabel).onClick();
  renderReviewButtons();
  assert.equal(activeDialogElement.open,true);
  renderedReviewButtons.get('편집으로 돌아가기').onClick();
  assert.equal(activeDialogElement.open,false);
  assert.equal(actualSaveCount,0);
  draftWarningProps.saveBlockReason='저장 불가';
  await renderedReviewButtons.get(compareButtonLabel).onClick();
  renderReviewButtons();
  assert.equal(renderedReviewButtons.get(confirmButtonLabel).disabled,true);
  draftWarningProps.saveBlockReason='';
  renderReviewButtons();
  assert.equal(renderedReviewButtons.get(confirmButtonLabel).disabled,false);
  renderedReviewButtons.get(confirmButtonLabel).onClick({});
  assert.equal(actualSaveCount,1);
  assert.equal(activeDialogElement.open,false);
});
