import {test} from 'node:test';
import assert from 'node:assert/strict';
import editSpriteFrames from '../../gui/editSpriteFrames.mjs';

test('일괄 편집은 기존 프레임의 빈 입력을 0으로 바꾸지 않는다',()=>{
 const rows=[[0,0,10,10,5,5],[10,0,'',10,5,5]];
 const [result,message]=editSpriteFrames(rows,'지정 프레임','1','앵커',0,0,0,0,3,3);
 assert.equal(result,rows);
 assert.equal(rows[1][2],'');
 assert.match(message,/빈 입력/);
 const [fixed,success]=editSpriteFrames([[0,0,10,10,5,5],[10,0,10,10,5,5]],'지정 프레임','1','앵커',0,0,0,0,3,3);
 assert.deepEqual(fixed.data[0],[0,0,10,10,3,3]);
 assert.match(success,/1개 프레임/);
});

test('마지막 대상의 크롭 좌표가 경계를 넘으면 앞선 프레임도 보존한다',()=>{
 const rows=[[0,0,10,10,5,5],[16777216,0,10,10,5,5]];
 const [result,message]=editSpriteFrames(rows,'전체','','크롭',1,0,0,0,0,0);
 assert.equal(result,rows);
 assert.deepEqual(rows[0],[0,0,10,10,5,5]);
 assert.match(message,/2번 프레임의 크롭 좌표/);
});

test('일괄 편집 대상 수는 중복을 제외하고 실제 좌표 변경 여부와 구분한다',()=>{
 const rows=Array.from({length:5},()=>[0,0,10,10,5,5]);
 const [crop]=editSpriteFrames(rows,'지정 프레임','1,3-5,4','크롭',1,0,0,0,5,5);
 assert.equal(crop.targetCount,4);
 assert.equal(crop.changed,true);
 assert.deepEqual(crop.data.map(row=>row[0]),[1,0,1,1,1]);
 for(const mode of ['크롭','앵커']){
   const [same]=editSpriteFrames(rows,'전체','',mode,0,0,0,0,5,5);
   assert.equal(same.targetCount,5);
   assert.equal(same.changed,false);
 }
});
