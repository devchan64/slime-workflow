import {test} from "node:test";
import assert from "node:assert/strict";
import {registrationIssues,isRegistrationCurrent} from "../../gui/spriteRegistration.mjs";

const rows=Array.from({length:8},()=>({anchorX:12}));
const valid={rows,disabled:false,monster:"ash-fox",version:"v1",source:"sample_1.png"};

test("몬스터 등록 조건을 충족할 때만 검토를 허용한다",()=>{
  assert.deepEqual(registrationIssues(valid),[]);
  assert.deepEqual(registrationIssues({...valid,source:"a".repeat(80)}),[]);
  for(const change of [{rows:rows.slice(1)},{disabled:true},{monster:"-bad"},{version:"v0"},
    {source:".hidden"},{source:"a".repeat(81)},{source:"invalid name"}]){
    assert.equal(registrationIssues({...valid,...change}).length,1);
  }
});

test("좌표, 출력 열 수 또는 등록 조건이 바뀌면 이전 검토로 등록할 수 없다",()=>{
  const review={rows,columns:4};
  assert.ok(isRegistrationCurrent(review,rows,4,[]));
  assert.ok(!isRegistrationCurrent(null,rows,4,[]));
  assert.ok(!isRegistrationCurrent(review,rows.map(row=>({...row,anchorX:13})),4,[]));
  assert.ok(!isRegistrationCurrent(review,rows,5,[]));
  assert.ok(!isRegistrationCurrent(review,rows,4,["미반영"]));
});

test("동료 등록은 10프레임과 양수 신체 높이를 허용한다",()=>{
  const companion={...valid,kind:'companion',monster:'mire',rows:Array.from({length:10},()=>({anchorX:12})),referenceBodyHeight:676,alignmentReviewed:true};
  assert.deepEqual(registrationIssues(companion),[]);
  assert.ok(registrationIssues({...companion,referenceBodyHeight:0}).length);
  assert.ok(registrationIssues({...companion,rows:[]}).length);
  assert.ok(registrationIssues({...companion,alignmentReviewed:false}).length);
});

test('동료 ID는 필드 배우 규칙을 적용하고 몬스터 입력과 구분한다',()=>{
  const entry={...valid,kind:'companion',referenceBodyHeight:120,alignmentReviewed:true};
  assert.deepEqual(registrationIssues({...entry,monster:'guest_'+'a'.repeat(58)}),[]);
  for(const monster of ['1guest','a'.repeat(65),'Guest','guest/other'])
    assert.match(registrationIssues({...entry,monster}).join(' '),/동료 ID/);
  assert.deepEqual(registrationIssues({...valid,monster:'1guest'}),[]);
});

test("전투 준비는 18프레임을 유지하고 일반 공격의 8프레임 조건은 유지한다",()=>{
  const request={...valid,action:"ready",rows:Array.from({length:18},()=>rows[0])};
  assert.deepEqual(registrationIssues(request),[]);
  for(const change of [{rows:[]},{rows:Array(129).fill(rows[0])},{action:"attack"}]){
    assert.ok(registrationIssues({...request,...change}).length);
  }
});

test("병사 16프레임 대기는 허용하고 공격과 피격은 8프레임을 유지한다",()=>{
  const request={...valid,monster:'guard',action:'idle',rows:[...rows,...rows]};
  assert.deepEqual(registrationIssues(request),[]);
  for(const change of [{action:'attack'},{action:'hurt'},{rows:[]},{rows:Array(129).fill(rows[0])}])
    assert.ok(registrationIssues({...request,...change}).length);
});

test("병사 걷기 10프레임 루프를 등록할 수 있다",()=>{
  assert.deepEqual(registrationIssues({...valid,monster:"guard",action:"walk",rows:Array(10).fill(rows[0])}),[]);
});

test("확정 v1과 자동·명시 테스트 회차만 허용한다",()=>{
  for(const version of ["main","r1","v1","test","v1-r1","v1-r12"])assert.deepEqual(registrationIssues({...valid,version}),[]);
  for(const version of ["v2","v1-r0","v1-r01","v2-r1"])assert.ok(registrationIssues({...valid,version}).length);
});

test("인간형 적 3종의 18프레임 공격을 허용하고 피격 제한을 유지한다",()=>{
  for(const monster of ['guard','captain','pursuer']){
    const request={...valid,monster,action:'attack',rows:Array(18).fill(rows[0])};
    assert.deepEqual(registrationIssues(request),[]);
    assert.ok(registrationIssues({...request,action:'hurt'}).length);
  }
});

test("연도별 회차와 기존 검수본을 구별한다",()=>{
  for(const version of ["r1","v1-r3","r26.1","r26.10","r27.1000"]){
    assert.deepEqual(registrationIssues({...valid,version}),[]);
  }
  for(const version of ["r26.0","r26.01","v1-r26.1","r26.1.2","r6.1"]){
    assert.equal(registrationIssues({...valid,version}).length,1);
  }
});
