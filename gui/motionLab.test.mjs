import test from 'node:test';
import assert from 'node:assert/strict';
import {encode} from 'fast-png';
import {stage,focusViews,previewWindow,silhouetteOverlay,loadMotionClips,alignment,comparisonSide,motionScope,catalog,clipsFor,preset,timeline,segment,endAt,pose,raster,compare,pair,candidates,exportComparison} from './motionLab.mjs';

const item={path:'assets/characters/harin/animations/walk/walk-v1.png',label:'하린 · 걷기',sha256:'abc'};
const pixels=new Uint8Array(12*8*4);
for(let y=0;y<8;y++)for(const x of [0,1,5,6,8,9])pixels.set([135,57,42,255],4*(y*12+x));
const frames=[0,1,2].map(i=>({frameId:String(i),rect:{x:4*i,y:0,width:4,height:8},anchor:{x:2,y:8}}));
const sheet={imageSha256:'abc',image:Buffer.from(encode({width:12,height:8,data:pixels})).toString('base64'),
 runtimeDimensions:{referenceBodyHeight:8},animation:{frames,clips:[{clipId:'walk.down_right',direction:'down_right',action:'walk',loop:true,
 frames:frames.map(({frameId},i)=>({frameId,durationMs:100+i*20}))}]}};
const [walk]=clipsFor(item,sheet),idle={...walk,action:'idle'};
test('가람은 플레이어로, 하린은 동료로 분류한다',()=>{
  const [garamPlayerGroup,harinCompanionGroup]=catalog([
    {path:'assets/characters/garam/animations/light-leather/walk/walk-v1.png',label:'가람 · 걷기'},item
  ]);
  assert.equal(garamPlayerGroup.kind,'플레이어');
  assert.equal(garamPlayerGroup.key,'플레이어/garam');
  assert.equal(harinCompanionGroup.kind,'동료');
});
test('동료 공격 등록 없이 필드 시트를 묶고 이미지 불일치를 거부한다',()=>{
  const actors=catalog([item,{...item,path:'assets/characters/harin/animations/idle/idle-v1.png'},
    {path:'assets/sprites/monsters/registered/guard/walk-v1/sheet.png',animationIds:['monster.guard.walk']}]);
  assert.equal(actors[0].items.length,2);
  assert.equal(actors[1].kind,'인간형 적');
  assert.throws(()=>clipsFor({...item,sha256:'other'},sheet),/변경/);
});
test('시작 셀 순환과 두 번째 보행 중 정지 시 다음 대기를 보존한다',()=>{
  const rows=preset([idle,walk],['idle','walk','idle']);
  rows[1].start=3;
  const {list,time}=timeline(rows);
  assert.equal(time,1440);
  assert.deepEqual(list.slice(3,9).map(e=>e.index),[2,0,1,2,0,1]);
  const cut=timeline(endAt(rows,list[7],4));
  assert.equal(cut.time,1320);
  assert.equal(cut.list[8].row.clip.action,'idle');
  assert.deepEqual(cut.list.slice(3,8).map(e=>e.index),[2,0,1,2,0]);
  assert.throws(()=>timeline([{...segment({...walk,loop:false}),repeat:2}]));
});
test('앵커와 배율은 실험본에만 적용하고 반전 시 중심이 대칭이다',()=>{
  const row={...segment(walk),x:.5,offsets:{0:{y:.5}}};
  const [base,trial]=pair(timeline([row]).list[0],false);
  assert.equal(base.foot,0);assert.ok(trial.foot<0);
  assert.equal(trial.center,-raster(pose(row,0,true)).center);
  assert.equal(compare(base,base).shape,0);
  assert.equal(candidates(base,segment(walk),false)[0].start,1);
  assert.equal(candidates(base,segment({...walk,action:'attack'}),false).length,0);
  row.height=10;assert.equal(raster(pose(row,0,false)).height,144);
});
test('비교 GIF 출력과 취소',async()=>{
  const {list}=timeline([segment(walk)]);
  const controller=new AbortController();
  const bytes=await exportComparison(list,false,controller.signal);
  assert.equal(Buffer.from(bytes.slice(0,3)).toString(),'GIF');
  controller.abort();
  await assert.rejects(exportComparison(list,false,controller.signal),{name:'AbortError'});
});

test('필드 대기·휴식과 전투 준비·공격을 사용 위치에 따라 구분한다',()=>{
  const root='assets/characters/garam/animations/light-leather/';
  for(const action of ['idle','walk','rest-entry','rest-exit'])
    assert.equal(motionScope({action,path:root+'rest/rest.png'}),'field');
  for(const action of ['ready','attack','hurt'])
    assert.equal(motionScope({action,path:'assets/characters/mire/animations/'+action+'/v1.png'}),'battle');
  assert.equal(motionScope({action:'idle',path:root+'longsword-ready/ready-v1.png'}),'battle');
  assert.equal(motionScope({action:'idle',path:'assets/sprites/monsters/registered/guard/ready-v1/sheet.png'}),'battle');
});

for (const [actor,name] of [['dren','드렌'],['barden','바르덴'],['sabel','사벨'],['orsen','오르센']]) {
  test(`${name}의 야외와 전투 시트가 등록 순서와 관계없이 인간형 적 한 명으로 표시된다`,()=>{
    const field = {path:`assets/characters/${actor}/animations/walk/walk-v1.png`,label:`${name} · 걷기`};
    const battle = {path:`assets/sprites/monsters/registered/${actor}-enemy/ready-main/sheet.png`,animationIds:[`monster.${actor}-enemy.ready`]};
    for(const items of [[field,battle],[battle,field]]){
      assert.deepEqual(catalog(items),[{key:`인간형 적/${actor}-enemy`,kind:'인간형 적',name,items}]);
    }
  });
}
test('기준 셀의 발과 정수리 좌표에 다른 셀의 보정을 더하지 않는다',()=>{
  const row=segment({...walk,referenceId:'1'});
  Object.assign(row,{height:6,x:2,y:-1,offsets:{0:{x:4},1:{y:0.5}}});
  assert.deepEqual(alignment(row),{cell:2,anchorX:4,anchorY:7.5,headY:1.5,height:6,inferred:false});
  const side=comparisonSide({row,index:0});
  assert.deepEqual([side.cell,side.x,side.y,side.cellX,side.cellY],[1,2,-1,4,0]);
  assert.equal(alignment(segment(walk)).inferred,true);
  assert.equal(alignment(segment({...walk,referenceId:'other'})),null);
});
test('전환 상단의 차이는 접지와 실루엣 높이 변화를 모두 반영한다',()=>{
  const row=segment(walk);
  const before=raster(pose(row,0,false));
  row.y=0.5;
  const after=raster(pose(row,0,false));
  assert.equal(compare(before,after).top,after.foot-after.height-before.foot+before.height);
});
test('병렬 시트 조회에서 늦게 도착한 첫 모션과 일부 실패를 원래 순서로 반환한다',async()=>{
  const progress=[];
  const pending=[];
  const items=[item,{...item,label:'오류'},{...item,path:'second.png'}];
  const result=loadMotionClips(items,()=>new Promise((resolve,reject)=>pending.push({resolve,reject})),
    new AbortController().signal,n=>progress.push(n));
  pending[2].resolve(sheet);
  pending[1].reject(Error('실패'));
  pending[0].resolve(sheet);
  const {clips,warnings}=await result;
  assert.deepEqual(clips.map(c=>c.path),[item.path,'second.png']);
  assert.deepEqual(warnings,['오류 · 실패']);
  assert.deepEqual(progress,[1,2,3]);
});

test('배우가 바뀌면 늦게 도착한 이미지의 디코딩과 진행 표시를 중단한다',async()=>{
  const controller=new AbortController();
  const result=loadMotionClips([item],async()=>sheet,controller.signal,()=>assert.fail());
  controller.abort();
  await assert.rejects(result,{name:'AbortError'});
});

test('전체와 확대 영역은 동일한 중심축과 해당 기준선을 포함한다',()=>{
  assert.deepEqual(previewWindow(focusViews.full),{x:0,y:0,width:512,height:288});
  for(const view of [focusViews.head,focusViews.feet]){
    const {x,y,width,height}=previewWindow(view);
    assert.ok(Math.abs(x+width/2-stage.width/2)<=.5);
    assert.ok(y<=view.centerY&&view.centerY<y+height&&y+height<=stage.height);
  }
});

test('윤곽 비교는 두 원본을 유지하고 단독 영역만 채색한다',()=>{
  const before={data:Uint8ClampedArray.from([0,0,0,255,0,0,0,0,1,2,3,255,0,0,0,0])};
  const after={data:Uint8ClampedArray.from([0,0,0,0,0,0,0,255,4,5,6,255,0,0,0,0])};
  const source=structuredClone([before,after]);
  const result=silhouetteOverlay(before,after,[1,0,0,255],[0,1,0,255]);
  assert.deepEqual([...result.data],[1,0,0,255,0,1,0,255,4,5,6,155,0,0,0,0]);
  assert.deepEqual([before,after],source);
});
