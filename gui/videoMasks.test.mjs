import {test} from 'node:test';
import assert from 'node:assert/strict';
import {coverage,encodeLayer,replaceRange,withLayer} from './videoMasks.mjs';

test('보호 영역이 겹쳐도 편집 레이어를 유지한다',()=>{
  const info={width:2,height:1};
  const png=alpha=>encodeLayer({...info,data:[255,255,255,255,255,255,255,alpha]});
  const frame={person:png(255),protect:png(0)};
  const result=coverage(frame,info);
  assert.deepEqual([...result.target],[0,255]);
  assert.equal(result.overlaps,1);
  assert.deepEqual([...coverage(withLayer(frame,'protect',null),info).target],[255,255]);
});
test('구간 복사는 이전 사본을 바꾸거나 길이를 늘리지 않는다',()=>{
  const edit={layers:[{weapon:'a'},{}]};
  const copy=replaceRange(edit,1,[edit.layers[0]]);
  assert.equal(copy.layers[1].weapon,'a');
  assert.deepEqual(edit.layers[1],{});
  assert.throws(()=>replaceRange(edit,2,[{}]));
});

import {importSnapshot} from './videoMasks.mjs';
test('다른 원본과 누락 프레임은 복원하지 않는다',()=>{
  const info={source:'a',frames:2,width:2,height:1};
  const edit={source:'a',expand:5,feather:0,layers:[{},{}]};
  assert.deepEqual(importSnapshot(edit,info),edit);
  assert.throws(()=>importSnapshot({...edit,source:'b'},info));
  assert.throws(()=>importSnapshot({...edit,layers:[{}]},info));
});
import {modelGuide} from './videoMasks.mjs';
test('모델 확장이 보호 영역에 침범하지 않는다',()=>{
  const info={width:3,height:1};
  const png=pattern=>encodeLayer({...info,data:pattern.flatMap(x=>[x,x,x,255])});
  const frame={person:png([0,255,0]),protect:png([255,0,0])};
  assert.deepEqual([...modelGuide(frame,info,1)],[0,255,255]);
  assert.deepEqual([...coverage(frame,info).target],[0,255,0]);
});
