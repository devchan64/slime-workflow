import test from 'node:test';
import assert from 'node:assert/strict';
import {actorFolder,attackMotions,attackClipFor,slashPath} from '../../gui/battleMotions.mjs';

test('가람은 롱소드 베기를 우선하고 대기와 다른 공격자의 시트를 제외한다',()=>{
  const folder=actorFolder('player');
  const items=[folder+'boxing/boxing-v1.png',folder+'longsword-ready/ready-v1.png',slashPath,actorFolder('companion:mire')+'attack/attack-v1.png'].map(path=>({path}));
  assert.deepEqual(attackMotions('player',items,slashPath).map(m=>m.label),['롱소드 베기','복싱']);
});
test('몬스터의 게임 등록 공격을 우선하고 추가 동작도 제공한다',()=>{
  const items=['attack-v1','attack-v2','attack-heavy-v1','hurt-v1','ready-v1'].map(action=>({path:actorFolder('beast')+action+'/sheet.png'}));
  const motions=attackMotions('beast',items,items[1].path);
  assert.equal(motions.length,3);
  assert.equal(motions[0].path,items[1].path);
  assert.deepEqual(attackMotions('slime',items,null),[]);
});
test('선택한 클립으로 재생하고 누락된 클립은 거부한다',()=>{
  const clips=[{clipId:'slash',frames:[1]},{clipId:'boxing',frames:[2,3]}];
  assert.equal(attackClipFor({animation:{clips}}),clips[0]);
  assert.equal(attackClipFor({animation:{data:{clips}},clipId:'boxing'}),clips[1]);
  assert.throws(()=>attackClipFor({animation:{clips},clipId:'missing'}),/공격 모션/);
});
test('라이트아머 강베기를 기본 베기와 별도로 선택할 수 있다',()=>{
  const path=actorFolder('player')+'heavy-slash/heavy-slash-main.png';
  const motions=attackMotions('player',[{path},{path:slashPath}],slashPath);
  assert.equal(motions[0].path,slashPath);
  assert.equal(motions.find(entry=>entry.path===path)?.label,'롱소드 강베기');
});
test('라이트아머 올려베기를 기본 베기와 별도로 선택할 수 있다',()=>{
  const path=actorFolder('player')+'rising-slash/rising-slash-main.png';
  const motions=attackMotions('player',[{path},{path:slashPath}],slashPath);
  assert.equal(motions[0].path,slashPath);
  assert.equal(motions.find(entry=>entry.path===path)?.label,'롱소드 올려베기');
});
test('라이트아머 찌르기를 기본 베기와 별도로 선택할 수 있다',()=>{
  const path=actorFolder('player')+'thrust/thrust-main.png';
  const motions=attackMotions('player',[{path},{path:slashPath}],slashPath);
  assert.equal(motions[0].path,slashPath);
  assert.equal(motions.find(entry=>entry.path===path)?.label,'롱소드 찌르기');
});
test('라이트아머 강격를 기본 베기와 별도로 선택할 수 있다',()=>{
  const path=actorFolder('player')+'strong-strike/strong-strike-main.png';
  const motions=attackMotions('player',[{path},{path:slashPath}],slashPath);
  assert.equal(motions[0].path,slashPath);
  assert.equal(motions.find(entry=>entry.path===path)?.label,'롱소드 강격');
});

test('동작 등록표와 버전명, 미등록 기본 공격의 폴더명을 구분한다', () => {
  const folder = actorFolder('beast');
  const items = ['other', 'heavy-slash', 'push-kick', 'attack-v12', 'attack', 'attack-experimental']
    .map(action => ({path:folder + action + '/sheet.png'}));
  assert.deepEqual(attackMotions('beast', items, items[0].path).map(item => item.label),
    ['other', '롱소드 강베기', '롱소드 밀치기', '공격 v12', '공격', 'attack-experimental']);
});
