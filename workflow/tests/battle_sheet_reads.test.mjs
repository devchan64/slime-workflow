import test from 'node:test';
import assert from 'node:assert/strict';
import {afterSelection,createBattleReads} from '../../gui/battleSheetReads.mjs';

const sheet=(path,source='assets')=>({source,path});
test('연속 변경 마지막 선택만 250ms 뒤 실행한다',t=>{
  t.mock.timers.enable({apis:['setTimeout']});
  const calls=[];
  for(let i=0;i<22;i++){
    const cancel=afterSelection(()=>calls.push(i));
    t.mock.timers.tick(93);
    if(i<21)cancel();
  }
  t.mock.timers.tick(156);
  assert.deepEqual(calls,[]);
  t.mock.timers.tick(1);
  assert.deepEqual(calls,[21]);
});

test('같은 시트는 한 번만 전송하고 각 역할에서 독립적으로 사용한다',async()=>{
  let calls=0,done;
  const {read}=createBattleReads(()=>{calls++;return new Promise(resolve=>{done=resolve;});});
  const a=new AbortController(),b=new AbortController();
  const get=s=>read('sheet-image',sheet('ready'),s.signal);
  const first=get(a),second=get(b);
  a.abort();
  await assert.rejects(first,{name:'AbortError'});
  done({animation:{clip:1}});
  (await second).animation.clip=2;
  assert.equal((await get(b)).animation.clip,1);
  assert.equal(calls,1);
});

test('오류와 후보 시트는 재조회하고 등록본 캐시는 만료 또는 무효화한다',async t=>{
  t.mock.timers.enable({apis:['Date']});
  let calls=0;
  const {read,clear}=createBattleReads(async()=>{if(++calls===1)throw Error('failed');return calls;});
  const get=source=>read('sheet-image',sheet('hurt',source),new AbortController().signal);
  await assert.rejects(get(),/failed/);
  assert.equal(await get(),2);
  assert.equal(await get(),2);
  t.mock.timers.tick(60001);
  assert.equal(await get(),3);
  clear();
  assert.equal(await get(),4);
  assert.equal(await get('candidate'),5);
  assert.equal(await get('candidate'),6);
});

test('선택 취소 후에도 전송 중인 두 슬롯을 유지하고 오래된 대기 요청을 건너뛴다',async()=>{
  const original=globalThis.fetch, sent=[],finish=[];
  try {
    globalThis.fetch=async(_,options)=>{
      const {path}=JSON.parse(options.body).payload;
      sent.push(path);
      await new Promise(done=>finish.push(done));
      return {ok:true,json:async()=>path};
    };
    const {read}=createBattleReads(),a=new AbortController(),b=new AbortController();
    const old=['idle','attack','obsolete'].map(path=>read('sheet-image',sheet(path),a.signal));
    a.abort();
    await Promise.all(old.map(p=>assert.rejects(p,{name:'AbortError'})));
    const next=read('sheet-image',sheet('hurt'),b.signal);
    assert.deepEqual(sent,['idle','attack']);
    finish.shift()();
    await new Promise(resolve=>setImmediate(resolve));
    assert.deepEqual(sent,['idle','attack','hurt']);
    finish.forEach(done=>done());
    assert.equal(await next,'hurt');
  }finally{globalThis.fetch=original;}
});
