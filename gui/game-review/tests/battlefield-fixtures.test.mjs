import test from 'node:test';
import assert from 'node:assert/strict';
import {readBattlefieldPreviewStates} from '../scripts/battlefield-preview-data.mjs';
import {build} from 'esbuild';

const currentBundle=await build({entryPoints:['review/battlefield-fixtures.ts'],bundle:true,write:false,format:'esm',platform:'node'});
const {createOfficialBattlefieldFixtures}=await import(`data:text/javascript;base64,${Buffer.from(currentBundle.outputFiles[0].text).toString('base64')}`);
const currentDefaultFixtures=readBattlefieldPreviewStates();

test('공식 전투필드를 공개 검수 상태에 결합하되 기존 샘플을 변경하지 않는다',()=>{
 const currentOriginalFixtures=structuredClone(currentDefaultFixtures);
 const currentBattlefield={...structuredClone(currentDefaultFixtures[0].battle.field),id:'official-field',name:'공식 전투필드',sourceMapId:'broken-quarry',
  allySpawns:[{column:2,row:1}],enemySpawns:[{column:4,row:2}],blocked:[{column:3,row:0}]};
 const [currentResult]=createOfficialBattlefieldFixtures([currentBattlefield],currentDefaultFixtures);
 assert.equal(currentResult.battle.field.id,'official-field');
 assert.equal(currentResult.map.id,'broken-quarry');
 assert.deepEqual(currentResult.battle.units.map(unit=>unit.position),[{column:2,row:1},{column:4,row:2}]);
 assert.deepEqual(currentResult.me.position,{column:2,row:1});
 assert.deepEqual(currentResult.battle.blocked,currentBattlefield.blocked);
 assert.deepEqual(currentDefaultFixtures,currentOriginalFixtures);
 assert.throws(()=>createOfficialBattlefieldFixtures([],currentDefaultFixtures));
 assert.throws(()=>createOfficialBattlefieldFixtures([{...currentBattlefield,sourceMapId:''}],currentDefaultFixtures));
 assert.throws(()=>createOfficialBattlefieldFixtures([{...currentBattlefield,enemySpawns:[]}],currentDefaultFixtures));
});

test('체급 비교는 세 표적을 한 전장에 겹치지 않게 배치하고 샘플을 보존한다',async()=>{
 const bundle=await build({entryPoints:['review/battlefield-targets.ts'],bundle:true,write:false,format:'esm',platform:'node'});
 const {createTargetReview}=await import('data:text/javascript;base64,'+Buffer.from(bundle.outputFiles[0].text).toString('base64'));
 const field={...structuredClone(currentDefaultFixtures[0].battle.field),sourceMapId:'meadow'};
 const [source]=createOfficialBattlefieldFixtures([field],currentDefaultFixtures);
 const original=structuredClone(source);
 const {battle}=createTargetReview(source);
 assert.deepEqual(battle.field,original.battle.field);
 const enemies=battle.units.filter(unit=>unit.side==='enemy');
 assert.deepEqual(enemies.map(unit=>unit.sizeClass),['small','medium','large']);
 assert.deepEqual(battle.tactics.attacks.map(target=>target.targetId),enemies.map(unit=>unit.id));
 assert.deepEqual(battle.order,battle.units.map(unit=>unit.id));
 const cells=new Set(battle.field.blocked.map(cell=>[cell.column,cell.row].join()));
 for(const unit of battle.units){
  const span=unit.sizeClass==='large'?2:1;
  for(let x=0;x<span;x++)for(let y=0;y<span;y++){
   const column=unit.position.column+x,row=unit.position.row+y;
   assert.ok(column>=0 && column<battle.field.columns && row>=0 && row<battle.field.rows);
   assert.ok(!cells.has([column,row].join()));
   cells.add([column,row].join());
  }
 }
 assert.deepEqual(source,original);
});

test('전투 이펙트 검수는 진영과 최소·최대 사거리를 구분하고 차단 칸을 우회한다',async()=>{
 const result=await build({entryPoints:['review/battlefield-preview.ts'],bundle:true,write:false,format:'esm',platform:'node'});
 const {defaults,previewPlan,freeSpace}=await import('data:text/javascript;base64,'+Buffer.from(result.outputFiles[0].text).toString('base64'));
 assert.equal('design' in defaults,false);
 assert.deepEqual([defaults.range,defaults.rings,defaults.marker,defaults.glow,defaults.speed],[true,true,true,true,1]);
 const b=structuredClone(currentDefaultFixtures[0].battle);
 const [player,enemy]=b.units;
 b.units.push({...player,id:'ally',position:{column:1,row:2}});
 b.field.blocked=[{column:2,row:1}];
 assert.deepEqual(previewPlan(b,{...defaults,min:3,max:3}).candidates,[enemy]);
 assert.deepEqual(previewPlan(b,{...defaults,min:4}).candidates,[]);
 assert.deepEqual(previewPlan(b,{...defaults,mode:'support'}).candidates.map(u=>u.id),['ally']);
 const route=previewPlan(b,{...defaults,mode:'move',steps:4}).paths;
 assert.equal(route.has('2,1'),false);
 assert.equal(route.has('1,2'),false);
 assert.equal(route.get('3,1').length,5);
 enemy.sizeClass='huge';
 assert.equal(freeSpace(b,enemy)({column:4,row:3}),false);
 b.index=1;
 assert.deepEqual(previewPlan(b,defaults).candidates.map(u=>u.id),[player.id,'ally']);
});
