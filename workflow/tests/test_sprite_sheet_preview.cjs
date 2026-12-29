const currentFileSystem=require('fs'),currentAssertModule=require('assert');
const renderCurrentPreview=require('../../gui/renderSpritePreview.mjs').default;
const currentFrameRows=[[0,0,232,330,115,327],[0,330,232,210,115,200]];
let currentAnchorCalls=[],currentImageCalls=[];
const currentCanvasContext=new Proxy({arc:(...currentCallArguments)=>currentAnchorCalls.push(currentCallArguments),drawImage:(...currentCallArguments)=>currentImageCalls.push(currentCallArguments)},{get:(currentTargetObject,currentPropertyName)=>currentTargetObject[currentPropertyName]||(()=>{})});
const currentCanvasElement={getContext:()=>currentCanvasContext,isConnected:true};
global.document={getElementById:()=>currentCanvasElement};global.Image=class{width=928;height=1695;set src(currentImageSource){this.onload()}};global.requestAnimationFrame=()=>{};
currentAssertModule.match(renderCurrentPreview('image',[[0,0,232,330,'',327]],1,false,false,'크롭',null),/유효한 프레임 좌표/);
for(let currentFrameIndex=1;currentFrameIndex<=2;currentFrameIndex++)renderCurrentPreview('image',currentFrameRows,currentFrameIndex,false,false,'크롭',null);
renderCurrentPreview('image',currentFrameRows,1,true,false,'크롭',null);
currentAssertModule.deepStrictEqual(currentAnchorCalls[0],currentAnchorCalls[1]);currentAssertModule.deepStrictEqual(currentAnchorCalls[0],currentAnchorCalls[2]);
currentAssertModule.strictEqual(currentImageCalls[0][7]/232,currentImageCalls[1][7]/232);
console.log('수동 이동·재생 앵커와 배율 일치 확인');

// 같은 화면 갱신 주기의 RAF 시간이 초기 performance.now보다 앞서도 첫 프레임을 유지한다.
let currentAnimationCallback;
global.requestAnimationFrame=currentFrameCallback=>{currentAnimationCallback=currentFrameCallback};
renderCurrentPreview('image',currentFrameRows,1,true,false,'크롭',null);
currentAssertModule.doesNotThrow(()=>currentAnimationCallback(0));
console.log('첫 RAF 시간차 음수 경계 검증');

// 겹쳐보기는 직전 프레임을 동일 앵커 위치로 추가하고 입력 좌표는 수정하지 않는다.
const currentOriginalRows=JSON.stringify(currentFrameRows);
currentImageCalls=[];
renderCurrentPreview('image',currentFrameRows,2,false,false,'크롭',null,12,true,true);
currentAssertModule.strictEqual(currentImageCalls.length,2);
const currentCurrentDraw=currentImageCalls[0],currentPreviousDraw=currentImageCalls[1];
currentAssertModule.strictEqual(currentCurrentDraw[5]+115*(currentCurrentDraw[7]/232),currentPreviousDraw[5]+115*(currentPreviousDraw[7]/232));
currentAssertModule.ok(Math.abs((currentCurrentDraw[6]+200*(currentCurrentDraw[8]/210))-(currentPreviousDraw[6]+327*(currentPreviousDraw[8]/330)))<1e-9);
currentAssertModule.strictEqual(JSON.stringify(currentFrameRows),currentOriginalRows);
currentImageCalls=[];
renderCurrentPreview('image',currentFrameRows,1,false,false,'크롭',null,12,true,true);
currentAssertModule.strictEqual(currentImageCalls.length,1);
currentAssertModule.match(renderCurrentPreview('image',currentFrameRows,1,false,false,'크롭',null,0),/지원하지 않는/);
console.log('이전 프레임 공통 앵커·입력 불변·첫 프레임 처리 검증');

// 클립은 재생 순서만 제한한다. 원본 좌표 배열과 편집 프레임 번호는 보존한다.
const currentClipSource={animation:{frames:[{frameId:'a'},{frameId:'b'}],clips:[{clipId:'exit.left',loop:false,frames:[{frameId:'b'}]}]}};
currentImageCalls=[];
renderCurrentPreview('image',currentFrameRows,1,true,false,'크롭',null,6,false,false,'exit.left',currentClipSource);
currentAssertModule.strictEqual(currentImageCalls[0][2],330);
currentAssertModule.strictEqual(JSON.stringify(currentFrameRows),currentOriginalRows);
currentAssertModule.match(renderCurrentPreview('image',currentFrameRows,1,true,false,'크롭',null,6,false,false,'missing',currentClipSource),/다시 확인/);
console.log('클립 재생 범위와 원본 좌표 보존 검증');

// 게임 크기는 크롭 높이 변화와 무관하게 지정된 신체 높이 비율을 유지한다.
currentImageCalls=[];
for(let currentFrameIndex=1;currentFrameIndex<=2;currentFrameIndex++)renderCurrentPreview('image',currentFrameRows,currentFrameIndex,false,false,'크롭',null,6,false,false,'',{},true,400,80);
currentAssertModule.strictEqual(currentImageCalls[0][7]/232,.2);
currentAssertModule.strictEqual(currentImageCalls[1][7]/232,.2);
currentAssertModule.match(renderCurrentPreview('image',currentFrameRows,1,false,false,'크롭',null,6,false,false,'',{},true,null,80),/원본 신체 높이.*0보다 큰 수/);
console.log('게임 출력 공통 배율과 누락 값 거절 검증');

currentAssertModule.strictEqual(currentCanvasElement.spriteEditorState.displayedIndex,1);

// 동작의 첫 프레임에는 다른 동작의 직전 시트 프레임을 겹치지 않는다.
currentImageCalls=[];
renderCurrentPreview('image',currentFrameRows,2,false,false,'크롭',null,6,false,true,'exit.left',currentClipSource);
currentAssertModule.strictEqual(currentImageCalls.length,1);
const currentReverseSource={animation:{frames:[{frameId:'a'},{frameId:'b'}],clips:[{clipId:'reverse',loop:false,frames:[{frameId:'b'},{frameId:'a'}]}]}};
{
 const previousRAF=global.requestAnimationFrame;
 let nextFrame,endedAt;
 global.requestAnimationFrame=callback=>{nextFrame=callback};
 for(const previewLoop of [true,false]){
  const source={...currentReverseSource,previewLoop,onPlaybackEnd:index=>{endedAt=index}};
  renderCurrentPreview('image',currentFrameRows,1,true,false,'크롭',null,6,false,false,'reverse',source);
  const tick=nextFrame;
  nextFrame=null;
  tick(performance.now()+1000);
  currentAssertModule.strictEqual(Boolean(nextFrame),previewLoop);
  currentAssertModule.strictEqual(endedAt,previewLoop?undefined:0);
  currentAssertModule.strictEqual(currentReverseSource.animation.clips[0].loop,false);
 }
 global.requestAnimationFrame=previousRAF;
}
currentImageCalls=[];
renderCurrentPreview('image',currentFrameRows,1,false,false,'크롭',null,6,false,true,'reverse',currentReverseSource);
currentAssertModule.strictEqual(currentImageCalls.length,2);
currentAssertModule.strictEqual(currentImageCalls[1][2],330);
console.log('동작별 이전 프레임 순서와 경계 검증');
// 발 좌표는 원본 셀 기준으로 변환하며 앵커를 발로 추정하지 않는다.
currentAnchorCalls=[];
const currentFootSource={animation:{frames:[{rect:{x:0,y:0},contacts:[{x:90,y:320},{x:140,y:320}]}]}};
renderCurrentPreview('image',currentFrameRows,1,false,false,'크롭',null,6,false,false,'',currentFootSource,false,480,80,true);
currentAssertModule.strictEqual(currentAnchorCalls.length,3);
currentAssertModule.strictEqual(currentAnchorCalls[0][2],5);
currentAssertModule.strictEqual(currentAnchorCalls[1][2],5);
currentAssertModule.ok(currentAnchorCalls[0][0]<currentAnchorCalls[2][0]);
currentAssertModule.ok(currentAnchorCalls[1][0]>currentAnchorCalls[2][0]);
currentAnchorCalls=[];
renderCurrentPreview('image',currentFrameRows,1,false,false,'크롭',null,6,false,false,'',{},false,480,80,true);
currentAssertModule.strictEqual(currentAnchorCalls.length,1);
console.log('등록 발 중심 표시 및 미등록 시 임의 좌표 생성 방지 검증');

// 세 크기 기준선은 같은 앵커와 게임 배율을 사용하며, 기준 높이가 없으면 안내한다.
let currentGuideMoves=[],currentGuideLabels=[];
currentCanvasContext.moveTo=(...currentArguments)=>currentGuideMoves.push(currentArguments);
currentCanvasContext.lineTo=()=>{};
currentCanvasContext.fillText=(...currentArguments)=>currentGuideLabels.push(currentArguments[0]);
renderCurrentPreview('image',currentFrameRows,1,false,false,'크롭',null,6,false,false,'',{},true,400,80,false,{},true);
for(const label of ['소형 40px','중형 80px','대형 120px'])currentAssertModule.ok(currentGuideLabels.includes(label));
const currentHeightLines=currentGuideMoves.filter(currentPoint=>currentPoint[0]===0);
currentAssertModule.strictEqual(currentHeightLines.length,3);
currentAssertModule.ok(Math.abs(currentHeightLines[0][1]-currentHeightLines[1][1]-40)<1e-9);
currentAssertModule.ok(Math.abs(currentHeightLines[1][1]-currentHeightLines[2][1]-40)<1e-9);
currentGuideMoves=[];currentGuideLabels=[];
renderCurrentPreview('image',currentFrameRows,1,false,false,'크롭',null,6,false,false,'',{},false,null,null,false,{},true);
currentAssertModule.ok(currentGuideLabels.some(currentLabel=>currentLabel.includes('원본 신체 높이와 게임 출력 높이')));
currentAssertModule.ok(!currentGuideMoves.some(currentPoint=>currentPoint[0]===0));
currentAssertModule.strictEqual(JSON.stringify(currentFrameRows),currentOriginalRows);
console.log('40·80·120px 기준선 배율·기준 누락 안내·좌표 불변 검증');

currentCanvasElement.getBoundingClientRect=()=>({left:0,top:0,width:640,height:640});
currentCanvasElement.setPointerCapture=()=>{};
renderCurrentPreview('image',currentFrameRows,1,false,false,'머리 기준',null,6);
currentCanvasElement.onpointerdown({clientX:320,clientY:200,pointerId:1,preventDefault:()=>{}});
currentCanvasElement.onpointerup();
currentAssertModule.ok(Number.isFinite(currentCanvasElement.spriteEditorState.headValues[0]));
currentAssertModule.strictEqual(currentCanvasElement.spriteEditorState.bodyReference.height,327-currentCanvasElement.spriteEditorState.headValues[0]);
currentAssertModule.strictEqual(JSON.stringify(currentFrameRows),currentOriginalRows);
currentImageCalls=[];
renderCurrentPreview('image',currentFrameRows,2,false,false,'크롭',null,6,false,false,'',{},true,null,null);
currentAssertModule.ok(Math.abs(currentImageCalls[0][7]/232-80/currentCanvasElement.spriteEditorState.bodyReference.height)<1e-9);
console.log('캔버스 머리끝 지정과 앵커 불변 검증');
renderCurrentPreview('image',currentFrameRows,1,false,false,'배치 앵커',null,6);
currentCanvasElement.onpointerdown({clientX:320,clientY:300,pointerId:1,preventDefault:()=>{}});
currentCanvasElement.onpointerup();
currentAssertModule.notDeepStrictEqual(currentCanvasElement.spriteEditorState.drafts[0],currentFrameRows[0]);
currentAssertModule.strictEqual(JSON.stringify(currentFrameRows),currentOriginalRows);
console.log('배치 앵커 도구의 미반영 초안 검증');

const currentSavedReferenceSource={animation:{frames:[{frameId:'idle.0'},{frameId:'idle.1'}]},runtimeDimensions:{bodyReference:{frameId:'idle.0',headY:27}}};
currentImageCalls=[];
renderCurrentPreview('saved-image',currentFrameRows,1,false,false,'크롭',null,6,false,false,'',currentSavedReferenceSource,true,null,null);
currentAssertModule.strictEqual(currentCanvasElement.spriteEditorState.bodyReference.height,300);
currentAssertModule.ok(Math.abs(currentImageCalls[0][7]/232-80/300)<1e-9);
for(const invalidHeight of [0,-1,'abc']){
 currentAssertModule.match(renderCurrentPreview('saved-image',currentFrameRows,1,false,false,'크롭',null,6,false,false,'',currentSavedReferenceSource,true,null,invalidHeight),/게임 출력 신체 높이.*0보다 큰 수/);
 currentAssertModule.strictEqual(currentCanvasElement.onpointerdown,null);
}
console.log('저장한 머리 기준 복원과 80px 배율 검증');
currentImageCalls=[];
renderCurrentPreview('saved-image',currentFrameRows,1,false,false,'크롭',null,6,false,false,'',currentSavedReferenceSource,true,null,40);
currentAssertModule.ok(Math.abs(currentImageCalls[0][7]/232-40/300)<1e-9);
console.log('저장된 머리 기준과 지정 출력 높이 적용 검증');

const otherFrameEdited=currentFrameRows.map(row=>[...row]);
otherFrameEdited[1][4]+=1;
renderCurrentPreview('saved-image',otherFrameEdited,1,false,false,'머리 기준',null,6,false,false,'',currentSavedReferenceSource);
currentAssertModule.strictEqual(currentCanvasElement.spriteEditorState.bodyReference.headY,27);
otherFrameEdited[0][5]-=1;
renderCurrentPreview('saved-image',otherFrameEdited,1,false,false,'머리 기준',null,6,false,false,'',currentSavedReferenceSource);
currentAssertModule.strictEqual(currentCanvasElement.spriteEditorState.bodyReference.height,299);
otherFrameEdited[0][5]=27;
renderCurrentPreview('saved-image',otherFrameEdited,1,false,false,'머리 기준',null,6,false,false,'',currentSavedReferenceSource);
currentAssertModule.strictEqual(currentCanvasElement.spriteEditorState.bodyReference,null);
currentAssertModule.match(currentCanvasElement.spriteEditorState.referenceError,/다시 지정/);
console.log('다른 프레임 편집 시 머리 기준 유지와 기준 앵커 변경 시 재지정 검증');

const guides=[];
let dashed=false;
currentCanvasContext.setLineDash=pattern=>{dashed=pattern.length>0;};
currentCanvasContext.restore=()=>{dashed=false;};
currentCanvasContext.moveTo=currentCanvasContext.lineTo=(x,y)=>{if(dashed)guides.push([x,y]);};
function checkAnchorGuides(){
 const [x,y]=currentAnchorCalls.at(-1);
 currentAssertModule.deepStrictEqual(guides.splice(0),[[0,y],[640,y],[x,0],[x,640]]);
 currentAssertModule.strictEqual(dashed,false);
}
renderCurrentPreview('anchor-guides',currentFrameRows,1,false,false,'배치 앵커',null,6,true);
checkAnchorGuides();
currentCanvasElement.onpointerdown({clientX:260,clientY:330,pointerId:1,preventDefault(){}});
checkAnchorGuides();
currentCanvasElement.onpointerup();
renderCurrentPreview('anchor-guides',currentFrameRows,1,false,false,'배치 앵커',null,6,false);
renderCurrentPreview('anchor-guides',currentFrameRows,1,true,false,'배치 앵커',null,6,true);
currentAssertModule.deepStrictEqual(guides,[]);
console.log('배치 앵커의 가로·세로 점선 이동과 기준선 숨김 및 재생 검증');

const applyCanvasChanges=require('../../gui/applySpriteCanvas.mjs').default;
for(const operation of ['discard','apply']){
 const image='combined-'+operation;
 function point(mode,y){
  renderCurrentPreview(image,currentFrameRows,1,false,false,mode,null,6);
  currentCanvasElement.onpointerdown({clientX:320,clientY:y,pointerId:1,preventDefault(){}});
  currentCanvasElement.onpointerup();
 }
 point('배치 앵커',380);
 point('머리 기준',200);
 const state=currentCanvasElement.spriteEditorState;
 const anchor=state.drafts[0][5],head=state.bodyReference.headY;
 currentAssertModule.notStrictEqual(anchor,327);
 const [updated]=applyCanvasChanges(currentFrameRows,'현재 프레임',[],operation,currentCanvasElement);
 renderCurrentPreview(image,updated.data??currentFrameRows,1,false,false,'머리 기준',null,6);
 if(operation==='discard')currentAssertModule.strictEqual(state.bodyReference,null);
 else{
  currentAssertModule.strictEqual(updated.data[0][5],anchor);
  currentAssertModule.strictEqual(state.bodyReference.height,anchor-head);
 }
}

// 같은 머리 높이에서 체급에 따라 타일의 한 변과 점유 칸 수가 달라진다.
const {groundTileGuide}=require('../../gui/renderSpritePreview.mjs');
const metrics={tileWidth:80,tileHeight:40};
for(const [height,count,halfWidth] of [[40,1,240],[80,1,120],[120,2,160]]){
 currentAssertModule.deepStrictEqual(groundTileGuide(metrics,240,height),{count,halfWidth,halfHeight:halfWidth/2});
 currentAssertModule.strictEqual(groundTileGuide(metrics,120,height).halfWidth,halfWidth/2);
}
currentAssertModule.strictEqual(groundTileGuide(null,240,40),null);
currentAssertModule.strictEqual(groundTileGuide(metrics,240,0),null);

// 프레임별 앵커가 달라도 타일과 엔진의 그림자 타원은 같은 배치점을 공유한다.
const ellipses=[],vertices=[];
currentCanvasContext.ellipse=(...args)=>ellipses.push(args);
currentCanvasContext.moveTo=(x,y)=>vertices.push([x,y]);
currentAnchorCalls=[];
const layer={width:44,height:22,alpha:.2};
renderCurrentPreview('tile',currentFrameRows,1,false,true,'크롭',null,6,false,false,'',{
 tileMetrics:metrics,fieldShadow:{kind:'air',width:1.1,height:.55},
 drawMonsterFieldShadow(graphics,point,profile,height){
   currentAssertModule.strictEqual(profile.kind,'air');
   currentAssertModule.ok(height>0);
   for(const scale of [1,.75,.5]){
     graphics.fillStyle(0,layer.alpha);
     graphics.fillEllipse(point.x,point.y,layer.width*scale,layer.height*scale);
   }
 },
 animation:{frames:[{frameId:'first'}]},runtimeDimensions:{bodyReference:{frameId:'first',headY:87}}
},true,240,40);
const [ax,ay]=currentAnchorCalls[0];
currentAssertModule.deepStrictEqual(ellipses.map(e=>e.slice(0,2)),[[ax,ay],[ax,ay],[ax,ay]]);
currentAssertModule.deepStrictEqual(vertices[0],[ax-40,ay]);

// 투명 영역은 매 프레임 비우고 검수 배경을 이미지에 굽지 않는다.
const clears=[],fills=[];
currentCanvasContext.clearRect=(...args)=>clears.push(args);
currentCanvasContext.fillRect=(...args)=>fills.push(args);
renderCurrentPreview('image',currentFrameRows,1,true,false,'크롭',null);
currentAnimationCallback(performance.now()+180);
currentAssertModule.ok(clears.length>=3);
currentAssertModule.ok(clears.every(args=>args.join(',')==='0,0,640,640'));
currentAssertModule.ok(!fills.some(args=>args.join(',')==='0,0,640,640'));
console.log('검수 배경 분리 및 재생 중 투명 영역 초기화 검증');

for(const facing of [1,-1]){
 const changes=[], rows=[[0,0,100,100,50,90]], labels=[];
 currentCanvasContext.fillText=text=>labels.push(text);
 currentCanvasContext.strokeRect=()=>currentAssertModule.fail('전면 편집 중 크롭 테두리 표시');
 const frontGuide={facing,measure:()=>30,onChange:value=>changes.push(value)};
 renderCurrentPreview('front',rows,1,false,false,'전면 기준선',null,6,false,false,'',{frontGuide});
 const event={pointerId:1,preventDefault(){},clientX:320+facing*109,clientY:320};
 currentCanvasElement.onpointerdown(event);
 currentAssertModule.ok(labels.includes("전면 "+(facing>0?"오른쪽":"왼쪽")+" · 20 px"));
 currentCanvasElement.onpointercancel();
 currentAssertModule.deepStrictEqual(changes,[]);
 currentCanvasElement.onpointerdown(event);
 currentCanvasElement.onpointerup();
 currentAssertModule.deepStrictEqual(changes,[20]);
 currentAssertModule.deepStrictEqual(rows,[[0,0,100,100,50,90]]);
}
