import test from 'node:test';
import assert from 'node:assert/strict';
import {mapComponents,filterComponents} from '../../gui/mapComponents.mjs';

const position = {column:1,row:2};
const grid = {columns:32,rows:32};
const host = {id:'tree', kind:'decoration', textureKey:'forest-oak', position};

test('같은 셀의 구성물을 유지하고 열,행은 부분 일치로 처리하지 않는다',()=>{
  const entries=mapComponents({...grid,objects:[host,{id:'tower',kind:'ward-tower',position}],
    startPoint:{column:11,row:20},groundDecals:[{id:'leaf',position}]});
  assert.deepEqual(filterComponents(entries,null,'1, 2').map(entry=>entry.title),['tree','tower','leaf']);
  assert.equal(filterComponents(entries,'billboard','TREE oak')[0].billboardId,'tree');
  assert.equal(filterComponents(entries,'tower','oak').length,0);
  assert.equal(new Set(entries.map(entry=>entry.key)).size,4);
});

test('발광은 호스트를 따라가며 삭제 후 위치를 추측하지 않는다',()=>{
  const terrainEffects=[{kind:'glow',id:'halo',objectId:'tree'},{kind:'fog',id:'mist',position}];
  const moved={column:7,row:9};
  for(const point of [position,moved,null]){
    const entries=mapComponents({...grid,objects:point?[{...host,position:point}]:[],terrainEffects});
    const [glow]=filterComponents(entries,'effect','발광 tree');
    assert.deepEqual(glow.position,point);
    assert.equal(glow.billboardId,undefined);
    assert.deepEqual(filterComponents(entries,null,'안개')[0].position,position);
  }
});

test('도시 건물과 웨이포인트는 이름으로 찾고 경비센터는 표시 좌표를 쓴다',()=>{
  const entries=mapComponents({...grid,buildings:[{name:'길드 회관',id:'guild',origin:position}],
    connections:[{...position,id:'gate',targetName:'이슬 초원'}],
    guardCenters:[{cityId:'town',position:{column:0,row:2},renderPosition:position}]});
  assert.equal(filterComponents(entries,null,'회관')[0].buildingId,'guild');
  assert.deepEqual(filterComponents(entries,null,'초원')[0].position,position);
  assert.deepEqual(filterComponents(entries,'guard','')[0].position,position);
});

test('다리 양끝과 교체 타일을 구분하고 범위 밖 좌표는 이동할 수 없다',()=>{
  const entries=mapComponents({...grid,bridges:[{id:'bridge',start:position,end:{column:5,row:2}}],
    groundOverrides:[{position,textureKey:'road'}],cliffOverrides:[{position:{column:-1,row:1},textureKey:'wall'}]});
  assert.match(entries[0].details.join(' '),/끝 열 5 · 행 2/);
  assert.equal(entries[1].title,'road');
  assert.equal(entries[2].position,null);
});
