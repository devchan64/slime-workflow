import test from 'node:test';
import assert from 'node:assert/strict';
import {outdoorReviewUrl,validBattlefieldState,battlefieldLoadFailed,sameBattlefieldState,readBattlefieldMap,updateBattlefieldMap} from '../../gui/battlefieldState.mjs';
import {readBattlefieldPreviewStates} from '../../../slime-frontend/scripts/battlefield-preview-data.mjs';
import {readFileSync} from 'node:fs';

test('전투필드 상태의 선택 목록과 현재 선택 및 표시 값을 확인한다',()=>{
  const state={choices:[['전체','all'],['전투필드','field-a']],field:'all',status:'준비됨',cameraReady:true,spawnRegionsVisible:false,blockedMarksVisible:true};
  assert.equal(validBattlefieldState(state),true);
  assert.equal(battlefieldLoadFailed(state),false);
  assert.equal(battlefieldLoadFailed({...state,cameraReady:false,status:'전투필드 로드 실패: 장면 준비 시간 초과'}),true);
  for(const value of [null,{...state,choices:[]},{...state,choices:[['전체','all'],['중복','all']]},{...state,choices:[['전체']]},{...state,choices:[['  ','all']]},{...state,choices:[['전체','  ']],field:'  '},{...state,field:'missing'},{...state,status:{}},{...state,cameraReady:'true'},{...state,spawnRegionsVisible:null},{...state,blockedMarksVisible:null}])
    assert.equal(validBattlefieldState(value),false);
});

test('표시 내용이 같으면 새 목록 객체도 같은 상태로 본다',()=>{
  const state={choices:[['전체','all'],['전투필드','field-a']],field:'all',status:'준비 중',cameraReady:false,spawnRegionsVisible:false,blockedMarksVisible:true};
  assert.equal(sameBattlefieldState(state,structuredClone(state)),true);
  for(const next of [{...state,field:'field-a'},{...state,status:'완료'},{...state,cameraReady:true},{...state,spawnRegionsVisible:true},{...state,blockedMarksVisible:false},{...state,choices:[['전투필드','field-a'],['전체','all']]},{...state,choices:[['수정','all'],['전투필드','field-a']]}])
    assert.equal(sameBattlefieldState(state,next),false);
  assert.equal(sameBattlefieldState(null,state),false);
});

test('게임에 등록된 전투필드 선택 목록과 초기 상태를 허용한다',()=>{
  const fixtures=readBattlefieldPreviewStates();
  const choices=fixtures.map(({battle})=>[battle.field.name,battle.field.id]);
  assert.ok(choices.length>0);
  for(const [,field] of choices)
    assert.equal(validBattlefieldState({choices,field,status:'화면 준비 중',cameraReady:false,spawnRegionsVisible:false,blockedMarksVisible:true}),true);
  const runtime=readFileSync(new URL('../../gui/game-review/review/battlefield-runtime.ts',import.meta.url),'utf8');
  assert.ok(runtime.includes('updateReviewStatus(`전투필드 로드 실패: ${currentFailureMessage}`)'));
});


test('공식 맵을 주소에 보존하고 맵을 바꿀 때 이전 전투필드 선택을 지운다',()=>{
 const selected=updateBattlefieldMap('http://localhost/review?locale=ko&field=sample','broken-quarry');
 assert.equal(readBattlefieldMap(selected.href),'broken-quarry');
 assert.equal(selected.searchParams.get('field'),null);
 assert.equal(selected.searchParams.get('locale'),'ko');
 selected.searchParams.set('field','broken-quarry-field-3');
 assert.equal(readBattlefieldMap(selected.href),'broken-quarry');
 const sample=updateBattlefieldMap(selected.href,'');
 assert.equal(sample.searchParams.has('map'),false);
 assert.equal(sample.searchParams.has('field'),false);
 assert.equal(readBattlefieldMap('http://localhost/review?map=../other'),'');
 assert.throws(()=>updateBattlefieldMap(selected.href,'../other'));
});

test('야외 복귀 링크는 선택한 맵만 전달하고 미연결 필터와 전장 ID를 제거한다',()=>{
  const source='http://localhost/?map=unassigned&field=old&locale=ko';
  const back=outdoorReviewUrl(source,'unassigned');
  assert.equal(back.search,'?locale=ko&mapKind=field');
  assert.equal(outdoorReviewUrl(source,'meadow').searchParams.get('map'),'meadow');
});
