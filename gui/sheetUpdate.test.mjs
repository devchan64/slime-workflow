import {test} from 'node:test';
import assert from 'node:assert/strict';
import {saveSheet} from './sheetUpdate.js';

test('응답 유실 시 같은 ID로 조회만 수행하고 완료 기록을 반환한다', async()=>{
  const calls=[];
  let checking=false;
  const result=await saveSheet({path:'sheet.png',confirm:true},new AbortController().signal,()=>{checking=true;},
    async(service,command,payload)=>{
      calls.push(payload);
      if(!payload.statusOnly)throw new TypeError('fetch failed');
      return {path:payload.path,id:'done'};
    });
  assert.equal(result.id,'done');
  assert.equal(checking,true);
  assert.equal(calls.length,2);
  assert.match(calls[0].requestId,/^[a-f0-9]{32}$/);
  assert.deepEqual(calls[1],{requestId:calls[0].requestId,statusOnly:true,path:'sheet.png'});
});

test('화면을 종료하거나 서버가 검증 오류를 반환하면 재조회하지 않는다', async()=>{
  for(const abort of [true,false]){
    const controller=new AbortController();
    let calls=0;
    await assert.rejects(saveSheet({path:'sheet.png'},controller.signal,assert.fail,async()=>{
      calls++;
      if(abort)controller.abort();
      throw new Error('원본 변경');
    }),abort ? {name:'AbortError'} : /원본 변경/);
    assert.equal(calls,1);
  }
});

test('90초 제한 후 대기 중인 요청을 재전송 없이 확인한다', async t=>{
  const limits=[];
  const deadline=new AbortController();
  t.mock.method(AbortSignal,'timeout',ms=>{
    limits.push(ms);
    return ms===90000?deadline.signal:new AbortController().signal;
  });
  let writes=0;
  const result=await saveSheet({path:'sheet.png'},new AbortController().signal,()=>{},async(_,command,payload)=>{
    if(payload.statusOnly)return {id:'saved',path:payload.path};
    writes++;
    queueMicrotask(()=>deadline.abort());
    return new Promise(()=>{});
  });
  assert.equal(writes,1);
  assert.equal(result.id,'saved');
  assert.deepEqual(limits,[90000,30000]);
});
