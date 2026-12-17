import test from 'node:test';
import assert from 'node:assert/strict';
import {toggleMarker,readSavedSheet,sameMarkers} from '../../gui/spriteSave.mjs';

const clip='attack.down_right';
const markers=toggleMarker([],clip,7,'hit',true);
const saved={expectedMarkers:markers,metadataSha256:'new',previousHash:'old'};
const signal=new AbortController().signal;
const immediate=async()=>{};
test('명중 8번, 다중 선택과 해제, 피격 시작 단일 선택',()=>{
  assert.deepEqual(markers,[{clipId:clip,frameIndex:7,type:'hit'}]);
  const two=toggleMarker(markers,clip,9,'hit',true);
  assert.ok(sameMarkers(two,[...two].reverse()));
  assert.deepEqual(toggleMarker(two,clip,9,'hit',false),markers);
  const hurt=toggleMarker(two,'hurt',0,'hurtStart',true);
  assert.deepEqual(toggleMarker(hurt,'hurt',1,'hurtStart',true),[...two,{clipId:'hurt',frameIndex:1,type:'hurtStart'}]);
});
test('이전 원장을 읽으면 해시와 마커가 모두 일치할 때까지 조회만 반복한다',async()=>{
  const results=[{metadataSha256:'old',animation:{markers}},{metadataSha256:'new',animation:{}},{metadataSha256:'new',animation:{markers}}];
  const result=await readSavedSheet(async()=>results.shift(),saved,signal,immediate);
  assert.equal(results.length,0);
  assert.equal(result.animation.markers[0].frameIndex,7);
});
test('발행 미완료와 마커 삭제 미반영은 성공으로 표시하지 않는다',async()=>{
  await assert.rejects(readSavedSheet(async()=>({metadataSha256:'new',animation:{markers}}),{...saved,expectedMarkers:[]},signal,immediate),/원장 반영/);
});
