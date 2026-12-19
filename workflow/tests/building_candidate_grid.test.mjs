import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {gridGeometry,initialGrid} from '../../gui/buildingCandidateGrid.mjs';

const index=JSON.parse(readFileSync(new URL('../../generators/image/config/building-structures/review-index.json',import.meta.url)));
test('50개 가이드의 원본 네 모서리와 격자선 개수가 일치한다',()=>{
  assert.equal(Object.keys(index).length,50);
  for(const guide of Object.values(index)){
    const {outline,lines}=gridGeometry(initialGrid(guide,1024,1024));
    assert.deepEqual(outline,guide.ground,guide.id);
    assert.equal(lines.length,guide.width+guide.depth-2);
    assert.deepEqual(gridGeometry(initialGrid(guide,512,512)).outline,guide.ground.map(pair=>pair.map(n=>n/2)));
  }
});
test('36번 공방 가이드의 접지와 수동 격자 기본값',()=>{
  const guide=Object.values(index).find(item=>item.id==='building-structure-36');
  assert.deepEqual(initialGrid(guide,1024,1024),{columns:4,rows:4,x:512,y:618,span:640});
  assert.deepEqual(initialGrid(null,1000,500),{columns:2,rows:2,x:500,y:350,span:450});
});
