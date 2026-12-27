import * as managementRequestIds from '../../gui/managementIds.mjs';
import * as billboardReceiptRules from '../../gui/billboardSaveNotice.mjs';
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {untilAborted} from '../../gui/managementCommand.js';
import {requestErrorMessage} from '../../gui/requestError.mjs';

test('빌보드 저장 결과가 불명확하면 검토와 접수 ID를 유지하고 확인을 안내한다',async()=>{
  const source=readFileSync(new URL('../../gui/BillboardProperties.jsx',import.meta.url),'utf8');
  const start=source.indexOf('  async function save(){'),end=source.indexOf('  const hasEdits=',start);
  assert.ok(start>=0 && end>start);
  for(const problem of [null,new Error('')]){
    let notice='',busy=false,reviewCleared=false,requestCount=0;
    const context=vm.createContext({...managementRequestIds,...billboardReceiptRules,requestErrorMessage,untilAborted,AbortController,setTimeout,clearTimeout,document:{activeElement:null},saveButton:{current:null},restoreSaveFocus:{current:false},saving:{current:null},texture:'asset',setRequestId:id=>assert.equal(id,'fixture-request'),onSaveUncertain:()=>{},review:{id:'fixture-request',draft:{},result:{}},
      managementCommand:async()=>{requestCount++;throw problem;},setBusy:value=>busy=value,setNotice:()=>{},setSaveWarning:value=>notice=value,
      setReview:()=>{reviewCleared=true;},setSource:()=>{},setEdits:()=>{},onDirtyChange:()=>{}});
    vm.runInContext(source.slice(start,end)+'\nthis.save=save;',context);await context.save();
    assert.equal(requestCount,1);assert.match(notice,/오류 내용이 제공되지 않았습니다/);
    assert.match(notice,/fixture-request/);assert.match(notice,/다시 저장하기 전에/);
    assert.equal(reviewCleared,false);assert.equal(busy,false);assert.equal(context.saving.current,null);
  }
});

test('접수 재조회는 일치하는 저장 성공만 입력을 지우고 잘못된 응답은 경고를 유지한다', async () => {
  const editorSourceText = readFileSync(new URL('../../gui/BillboardProperties.jsx',import.meta.url),'utf8');
  const receiptLookupCode = editorSourceText.slice(editorSourceText.indexOf('  async function checkReceipt(){'),
    editorSourceText.indexOf('  const hasEdits='));
  const completedSaveRecord = {state:'completed',request_id:'request-id',saved:true,textures:['grass']};
  for (const [receivedSaveRecord, expectedResolution, expectedClear] of [
    [{...completedSaveRecord,saved:'false'},false,false],
    [{...completedSaveRecord,textures:'grass-other'},false,false],
    [{...completedSaveRecord,textures:['other']},false,false],
    [{...completedSaveRecord,request_id:'other'},false,false],
    [{state:'not_found'},false,false],
    [{state:'unknown',request_id:'request-id'},false,false],
    [{...completedSaveRecord,saved:false},true,false],
    [{...completedSaveRecord,textures:undefined},true,true],
    [completedSaveRecord,true,true],
  ]) {
    const observedEditorState = {resolved:false, cleared:false, warning:'pending'};
    const editorTestContext = vm.createContext({
      ...managementRequestIds, ...billboardReceiptRules, requestErrorMessage,
      requestId:'request-id', busy:false, texture:'grass', review:{id:'request-id'},
      read:async()=>receivedSaveRecord, setBusy(){}, setNotice(){}, setHistoryRefresh(){},
      setSaveWarning(value){observedEditorState.warning=value;},
      onSaveResolved(){observedEditorState.resolved=true;},
      setReview(){}, setSource(){}, onDirtyChange(){}, setEdits(){observedEditorState.cleared=true;},
    });
    vm.runInContext(receiptLookupCode,editorTestContext);
    await editorTestContext.checkReceipt();
    assert.deepEqual(observedEditorState,{resolved:expectedResolution,cleared:expectedClear,warning:expectedResolution?'':'pending'});
  }
});

test('저장 직후 다른 대상의 완료 응답은 접수 ID를 유지하고 성공 처리하지 않는다', async () => {
  const editorSourceText = readFileSync(new URL('../../gui/BillboardProperties.jsx',import.meta.url),'utf8');
  const saveRequestCode = editorSourceText.slice(editorSourceText.indexOf('  async function save(){'),
    editorSourceText.indexOf('  async function checkReceipt(){'));
  const observedSaveEvents = [];
  const editorTestContext = vm.createContext({
    ...managementRequestIds, ...billboardReceiptRules, requestErrorMessage, untilAborted, AbortController,
    setTimeout, clearTimeout, document:{activeElement:null}, saveButton:{current:null}, restoreSaveFocus:{current:false},
    saving:{current:null}, texture:'grass', review:{id:'request-id',draft:{},result:{}},
    managementCommand:async()=>{
      observedSaveEvents.push('sent');
      return {state:'completed',request_id:'request-id',textures:['other'],saved:true};
    },
    setRequestId(){}, setBusy(){}, setNotice(){}, setSaveWarning(){},
    onSaveUncertain({requestId}){observedSaveEvents.push(requestId);},
    setReview(){observedSaveEvents.push('cleared');},
  });
  vm.runInContext(saveRequestCode,editorTestContext);
  await editorTestContext.save();
  assert.deepEqual(observedSaveEvents,['sent','request-id']);
});
