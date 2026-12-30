import test from 'node:test';
import assert from 'node:assert/strict';
import {batchTool,selectCells,planBatch,cellKey,compareWallTiles} from '../../gui/mapBatch.mjs';

const point=(column,row)=>({column,row});
const source={tiles:{rows:['ab','aa'],cliffOverrides:[{position:point(0,0),textureKey:'brick'}]},
  terrain:{blocked:[[1,0]],elevations:[[0,2],[3,4]]},codes:{a:'grass',b:'sand',w:'water'},
  textures:['oak','pine'],blocked_tile_codes:['w'],wall_tiles:['stone','brick'],render:{cliffTextureKey:'stone'}};
const draft={cells:[],objects:[],revision:'r',terrainEffects:[{objectId:'oak1'}]};
const area=selectCells([point(1,1)],point(0,0),true);

test('클릭 해제와 양방향 사각형 추가는 중복 없이 끝점을 유지한다',()=>{
  assert.equal(area.length,4);
  assert.equal(cellKey(area.at(-1)),'0,0');
  assert.equal(selectCells(area,point(0,0),false).length,3);
  assert.equal(selectCells(area,point(1,1),true).length,4);
});

test('높이 증감은 초안을 기준으로 하며 한 칸이라도 범위를 넘으면 기존 상태가 유지된다',()=>{
  const set=planBatch(source,draft,area,{tool:batchTool.height,value:'18'}).next;
  const next=planBatch(source,set,area,{tool:batchTool.offset,value:2}).next;
  assert.ok(next.cells.every(cell=>cell.height===20));
  assert.throws(()=>planBatch(source,draft,area,{tool:batchTool.offset,value:-1}),/0~20/);
  assert.deepEqual(draft.cells,[]);
  assert.ok(set.cells.every(cell=>cell.height===18));
});

test('바닥과 벽면을 조건별로 교체하고 이동 제한과 이전 수정을 보존한다',()=>{
  const floor=planBatch(source,draft,area,{tool:batchTool.floor,from:'a',value:'w'});
  assert.equal(floor.changes.length,3);
  const wall=planBatch(source,floor.next,area,{tool:batchTool.wall,from:'brick',value:'stone'});
  assert.equal(wall.changes.length,1);
  assert.equal(wall.next.cells.length,3);
  assert.ok(wall.next.cells.every(cell=>cell.blocked && cell.tile==='w'));
  assert.equal(wall.next.cells.find(cell=>cellKey(cell)==='0,0').wall,'stone');
  assert.equal(planBatch(source,wall.next,area,{tool:batchTool.wall,value:'stone'}).changes.length,0);
});

test('빌보드 일괄 배치는 좌표를 중복하지 않고 기존 ID를 피한다',()=>{
  const existing={id:'editor-billboard-1',kind:'decoration',textureKey:'pine',position:point(2,2)};
  const result=planBatch(source,{...draft,objects:[existing]},[...area,...area],{tool:batchTool.place,value:'oak'});
  assert.equal(result.changes.length,4);
  assert.equal(new Set(result.next.objects.map(item=>item.id)).size,5);
  assert.equal(result.next.objects[0],existing);
});

test('선택 영역과 원본 에셋이 모두 맞는 장식만 교체하고 연결 효과와 보호 구조물은 보존한다',()=>{
  const host={id:'oak1',kind:'decoration',position:point(0,0),textureKey:'oak'};
  const objects=[host,{...host,id:'other',position:point(1,1)},{...host,id:'tower',kind:'ward-tower'}];
  const result=planBatch(source,{...draft,objects},[point(0,0)],{tool:batchTool.replace,from:'oak',value:'pine'});
  assert.equal(result.changes.length,1);
  assert.deepEqual(result.next.objects,[{...host,textureKey:'pine'},...objects.slice(1)]);
  assert.equal(result.next.terrainEffects[0].objectId,result.next.objects[0].id);
  assert.equal(host.textureKey,'oak');
  assert.throws(()=>planBatch(source,draft,area,{tool:batchTool.replace,value:'unknown'}),/등록된/);
});

test('벽면 비교는 원본의 속성과 선택 밖 재질을 보존하고 기본값과 같은 셀은 제외한다',()=>{
  const original={cliffTextureKey:'stone',cliffOverrides:[{position:point(0,0),textureKey:'brick'}]};
  const before=structuredClone(original);
  const plan=compareWallTiles(original,[point(1,0),point(0,0),point(0,0)],'stone');
  assert.equal(plan.count,1);
  assert.deepEqual(plan.overrides,[{position:point(0,0),textureKey:'stone'}]);
  const extra=compareWallTiles(original,[point(1,0)],'brick');
  assert.deepEqual(extra.overrides,[...before.cliffOverrides,{position:point(1,0),textureKey:'brick'}]);
  assert.deepEqual(original,before);
});
