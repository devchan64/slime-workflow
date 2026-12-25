import {test} from 'node:test';
import assert from 'node:assert/strict';
import {managementCommand} from '../../gui/managementCommand.js';

test('관리 요청의 잘못된 JSON은 재시도 안내로 바꾸고 중단은 보존한다',async()=>{
 const original=globalThis.fetch;
 try{
  for(const ok of [false,true]){
   globalThis.fetch=async()=>({ok,json:async()=>{throw new SyntaxError('Unexpected token');}});
   await assert.rejects(managementCommand('minimax-h3-i2v','history-observe'),/서버 응답을 확인할 수 없습니다/);
  }
  const controller=new AbortController();
  globalThis.fetch=async()=>({ok:true,json:async()=>{controller.abort();throw new DOMException('aborted','AbortError');}});
  await assert.rejects(managementCommand('minimax-h3-i2v','history-observe',{}, {signal:controller.signal}),error=>error.name==='AbortError');
 }finally{globalThis.fetch=original;}
});

test('관리 요청의 오류 본문이 비어 있거나 문자열이 아니면 기본 안내를 사용한다',async()=>{
 const original=globalThis.fetch;
 try{
  for(const body of [null,{}, {error:{message:'invalid'}}, {detail:[]}]){
   globalThis.fetch=async()=>({ok:false,json:async()=>body});
   await assert.rejects(managementCommand('minimax-h3-i2v','history-observe'),{message:'요청을 처리할 수 없습니다.'});
  }
  globalThis.fetch=async()=>({ok:false,json:async()=>({error:{},detail:'다시 확인하세요.'})});
  await assert.rejects(managementCommand('minimax-h3-i2v','history-observe'),{message:'다시 확인하세요.'});
 }finally{globalThis.fetch=original;}
});

test('시트 조회는 두 건씩 실행하고 취소된 대기 요청은 전송하지 않는다', async()=>{
 const original=globalThis.fetch;
 const sent=[], finish=[];
 try {
  globalThis.fetch=async(_,options)=>{
   const {command,payload}=JSON.parse(options.body);
   sent.push(payload.id);
   if(command!=='sheet-update')await new Promise(done=>finish.push(done));
   return {ok:true,json:async()=>payload.id};
  };
  const controller=new AbortController();
  const read=(id,signal)=>managementCommand('character-animation',id%2?'sheet-image':'sheet-search',{id},{signal});
  const first=read(1),second=read(2),cancelled=read(3,controller.signal),last=read(4);
  controller.abort();
  await assert.rejects(cancelled,{name:'AbortError'});
  await managementCommand('character-animation','sheet-update',{id:5});
  assert.deepEqual(sent,[1,2,5]);
  finish.shift()();
  await first;
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(sent,[1,2,5,4]);
  finish.forEach(done=>done());
  assert.deepEqual(await Promise.all([second,last]),[2,4]);
 } finally {globalThis.fetch=original;}
});

test('로그 조회는 일반 텍스트와 JSON을 지원하고 실패 시 서버 안내를 유지한다', async managementTestContext => {
  const gatewayLogResponses = [
    new Response('작업 시작'),
    Response.json({log: '작업 완료', cursor: 2}),
    Response.json({detail: '기록 없음'}, {status: 404}),
  ];
  managementTestContext.mock.method(globalThis, 'fetch', async () => gatewayLogResponses.shift());
  const readGeneratorLogs = () => managementCommand('kimodo', 'logs');
  assert.deepEqual(await readGeneratorLogs(), {log: '작업 시작'});
  assert.deepEqual(await readGeneratorLogs(), {log: '작업 완료', cursor: 2});
  await assert.rejects(readGeneratorLogs(), {message: '기록 없음'});
});

test('시트 조회 대기 중 선택이 바뀌면 이전 선택의 요청을 전송하지 않는다', async managementTestContext => {
  const pendingSheetResponse = Promise.withResolvers();
  const fetchSheetImage = managementTestContext.mock.method(globalThis, 'fetch', async () => {
    await pendingSheetResponse.promise;
    return Response.json({});
  });
  let isSelectionCurrent = true;
  const requestSheetImage = () => managementCommand('character-animation', 'sheet-image');
  const activeSheetReads = [requestSheetImage(), requestSheetImage()];
  const queuedSheetRead = managementCommand('character-animation', 'sheet-search', {}, {
    shouldStart: () => isSelectionCurrent,
  });
  isSelectionCurrent = false;
  pendingSheetResponse.resolve();
  await assert.rejects(queuedSheetRead, {name: 'AbortError'});
  await Promise.all(activeSheetReads);
  assert.equal(fetchSheetImage.mock.callCount(), 2);
});
