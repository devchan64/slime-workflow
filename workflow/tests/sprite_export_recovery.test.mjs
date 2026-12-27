import { sheetOperation, sheetSourceId } from '../../gui/spriteSheetIds.mjs';
import * as managementRequestIds from '../../gui/managementIds.mjs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {untilAborted} from '../../gui/managementCommand.js';
import {requestErrorMessage} from '../../gui/requestError.mjs';

test('시트 내보내기 지연은 중복을 막고 시간 초과 후 재시도한다',async()=>{
 const source=readFileSync(new URL('../../gui/SpriteSheetEditor.jsx',import.meta.url),'utf8');
 const code=source.slice(source.indexOf('  async function exportSheet(event,direct=false)'),source.indexOf('  async function save(review)',source.indexOf('  async function exportSheet(event,direct=false)')));
 let operation,timer,busy=false,error='',result=null,calls=0,slow=true;const rows=[{x:0,y:0,width:1,height:1,anchorX:0,anchorY:0}],button={},document={activeElement:button};
 const context=vm.createContext({sheetOperation,sheetSourceId,...managementRequestIds, AbortController,untilAborted,requestErrorMessage,document,exportRequest:{current:null},exportFocus:{current:false},saving:{current:false},setTimeout:fn=>(timer=fn,1),clearTimeout:()=>{},setOperation:value=>operation=value,setBusy:value=>busy=value,setResult:value=>result=value,setError:value=>error=value,setReview:()=>{},rows,first:1,last:1,columns:1,fps:6,invalidOutputColumns:false,invalidSpriteFrameRange:()=>false,spriteFrameIssue:()=>false,sheetSizeIssues:[],gifSizeIssues:[],image:'png',bounds:null,frames:[{rect:{x:0,y:0,width:1,height:1}}],fields:['x','y','width','height','anchorX','anchorY'],managementCommand:()=>{calls++;return slow?new Promise(()=>{}):Promise.resolve({id:'result',image:'png',coordinates:{}});}});
 vm.runInContext(code,context);const event={preventDefault(){},currentTarget:{contains:value=>value===button},nativeEvent:{submitter:{value:''}}};const first=context.exportSheet(event);await context.exportSheet(event);assert.equal(calls,1);timer();await first;assert.match(error,/시간이 초과/);assert.equal(busy,false);slow=false;await context.exportSheet(event);assert.equal(operation,'sheet');assert.equal(result.id,'result');assert.equal(result.aligned,false);assert.equal(error,'');
});

test('원본 갱신 지연은 중복을 막고 결과 확인을 안내한다',async()=>{
 const source=readFileSync(new URL('../../gui/SpriteSheetEditor.jsx',import.meta.url),'utf8');
 const start=source.indexOf('  async function save(review){');
 const end=source.indexOf('\n  }',start);
 assert.ok(start>=0 && end>start);
 const code=source.slice(start,end+4);
 let rejectPendingSave,checkingSaveResult=false,busy=false,error='',review={payload:{},bodyReference:null},calls=0,saved=0;
 const button={},controllerRef={current:null};
 const context=vm.createContext({sheetOperation,sheetSourceId,...managementRequestIds, AbortController,requestErrorMessage,document:{activeElement:button},
   reviewRef:{current:{contains:value=>value===button}},exportFocus:{current:false},saving:controllerRef,review,
   original:{path:'source.png',metadataSha256:'hash'},readBodyReference:()=>null,
   setBusy:value=>busy=value,setError:value=>error=value,setReview:value=>review=value,onSaved:()=>saved++,
   setCheckingSave:currentCheckValue=>checkingSaveResult=currentCheckValue,
   saveSheet(currentSaveRequest,currentSaveSignal,notifyCheckingSave){
     calls++;notifyCheckingSave();
     return new Promise((resolveSaveRequest,rejectSaveRequest)=>{rejectPendingSave=rejectSaveRequest;});
   }});
 vm.runInContext(code,context);
 const pendingSaveRequest=context.save(review);
 await context.save(review);
 assert.equal(calls,1);assert.equal(checkingSaveResult,true);assert.equal(busy,true);
 rejectPendingSave(new Error('자동 조회에서 완료 기록을 확인하지 못했습니다. 저장 요청 ID 123'));
 await pendingSaveRequest;
 assert.match(error,/원본과 갱신 기록을 확인/);assert.match(error,/요청 ID 123/);
 assert.equal(checkingSaveResult,false);assert.equal(busy,false);assert.equal(review,null);assert.equal(saved,0);
 assert.equal(controllerRef.current,null);assert.equal(context.exportFocus.current,true);
});

test('베이스라인과 등록 에셋은 원본 갱신 검토에 머리 기준을 포함한다',()=>{
  const source=readFileSync(new URL('../../gui/SpriteSheetEditor.jsx',import.meta.url),'utf8');
  const start=source.indexOf('  function readBodyReference(){');
  const end=source.indexOf('  function editRows(',start);
  assert.ok(start>=0 && end>start);
  const canvas={current:{spriteEditorState:{bodyReference:{frame:2,headY:0,height:70}}}};
  for(const sourceKind of ['baseline','assets']){
    const original={source:sourceKind,metadataSha256:'hash'};
    const reference=vm.runInNewContext(source.slice(start,end)+'\nreadBodyReference()',{canvas,original});
    assert.deepEqual({...reference},{frame:2,headY:0});
  }
});

test('공용 저장은 좌표와 마커, 머리 기준, 크기, 그림자를 한 번에 반영한다',async()=>{
  const source=readFileSync(new URL('../../gui/SpriteSheetEditor.jsx',import.meta.url),'utf8');
  const start=source.indexOf('  async function exportSheet(event,direct=false)');
  const code=source.slice(start,source.indexOf('  async function save(review)',start));
  const row={x:0,y:0,width:64,height:64,anchorX:32,anchorY:60};
  const markers=[{clipId:'attack.down_right',frameIndex:0,type:'hit'}];
  const noop=()=>{},saved=[];
  let error;
  const context=vm.createContext({sheetOperation,sheetSourceId,...managementRequestIds,
    AbortController,structuredClone,setTimeout,clearTimeout,requestErrorMessage,
    document:{activeElement:{}},exportFocus:{},exportRequest:{},saving:{},reviewTrigger:{},
    setOperation:noop,setBusy:noop,setError:value=>error=value,rows:[row],spriteFrameIssue:()=>false,
    invalidOutputColumns:false,sheetSizeIssues:[],reviewSizeIssues:[],image:'png',columns:1,fields:Object.keys(row),
    bounds:[[0,0,64,64]],fps:6,original:{},sourceFrameCount:1,sourceCountError:'',
    frontInvalid:false,frontDirty:false,gameHeight:'80',savedHeight:40,fieldShadow:null,battleShadow:{opacity:0.5},
    normalizedShadow:v=>v,normalizedBattleSpriteShadow:v=>v,markers,
    readBodyReference:()=>({frame:1,headY:5}),save:draft=>saved.push(draft)
  });
  vm.runInContext(code,context);
  await context.exportSheet({preventDefault:noop,currentTarget:{contains:()=>true}},true);
  assert.equal(error,'');
  assert.equal(saved.length,1);
  assert.deepEqual(saved[0].markers,markers);
  assert.equal(saved[0].payload.frames[0].anchorX,32);
  assert.equal(saved[0].bodyReference.headY,5);
  assert.equal(saved[0].gameBodyHeight,80);
  assert.equal(saved[0].battleShadow.opacity,0.5);
});

test('최적화 교체 검토는 후보 바로 아래에, 일반 검토는 저장 영역에 표시한다',()=>{
  const source=readFileSync(new URL('../../gui/SpriteSheetEditor.jsx',import.meta.url),'utf8');
  assert.match(source,/<OptimizationPreview [^>]+\/>[^]*?최적화 결과로 교체 검토<\/button>\s*<\/div>}\s*{review\?\.optimized && reviewPanel}/);
  assert.match(source,/{saveButton}<\/div>\s*{!review\?\.optimized && reviewPanel}/);
});
