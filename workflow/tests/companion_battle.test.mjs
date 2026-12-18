import test from 'node:test';
import assert from 'node:assert/strict';
import {loadCompanionBattleActor,isHumanActor,companionCatalog} from '../../gui/companionBattle.mjs';

import {actorFolder,attackMotions,attackClipFor} from '../../gui/battleMotions.mjs';

const binding=action=>({path:'assets/characters/guest/animations/'+action+'/custom.png',
  animationId:'character.guest.'+action,version:'v1.edit-test',clipId:action+'.down_right'});
const profile={id:'guest',name:'손님',direction:'down_right',idle:binding('idle'),attack:binding('attack')};

test('동료와 같은 ID의 몬스터는 별개로 처리한다',()=>{
  const catalog=companionCatalog([profile]);
  assert.equal(catalog.get('companion:guest'),profile);
  assert.equal(isHumanActor('guest'),false);
  assert.equal(isHumanActor('player'),true);
  assert.equal(actorFolder('companion:guest'),'assets/characters/guest/animations/');
  assert.equal(attackMotions('companion:guest',[profile.attack,profile.idle],profile.attack.path).length,1);
  assert.throws(()=>companionCatalog([profile,profile]));
  assert.throws(()=>companionCatalog([{...profile,idle:null}]));
});

function command(name,{path}){
  assert.equal(name,'sheet-image');
  const key=path.split('/').at(-2);
  assert.equal(path,profile[key].path);
  return {animation:{animationId:'character.guest.'+key,version:'v1.edit-test',clips:[{action:key,clipId:key+'.down_right'}]},runtimeDimensions:{referenceBodyHeight:key==='idle'?243:628}};
}
const height=d=>d.referenceBodyHeight;

test('동료 공격은 동작별 신체 높이를 유지한다',async()=>{
  const actor=await loadCompanionBattleActor(profile,'attack',command,height);
  assert.ok(isHumanActor(actor.id));
  assert.equal(actor.attack.runtimeDimensions.referenceBodyHeight,628);
  assert.equal(actor.idle.runtimeDimensions.referenceBodyHeight,243);
});
test('동료 피격은 대기를 사용하고 공격을 읽지 않는다',async()=>{
  const actor=await loadCompanionBattleActor(profile,'hurt',(name,payload)=>{
    assert.notEqual(payload.path,profile.attack.path);
    return command(name,payload);
  },height);
  assert.equal(actor.hurt,null);
  assert.equal(actor.fallbackIdle,actor.idle);
});
test('등록 버전이 다르면 잘못된 시트를 재생하지 않는다',async()=>{
  await assert.rejects(loadCompanionBattleActor(profile,'attack',(name,payload)=>{
    const result=command(name,payload);
    if(result.animation)result.animation.version='v2';
    return result;
  },height),/등록 정보와 시트/);
});

test('동료의 대기와 공격은 배열 순서와 무관하게 등록 동작과 클립을 사용한다',async()=>{
  const read=(name,payload)=>{
    const sheet=command(name,payload);
    sheet.animation.clips.unshift({action:'walk',clipId:'walk.down_right'});
    return sheet;
  };
  const actor=await loadCompanionBattleActor(profile,'attack',read,height);
  assert.equal(actor.idle.clipId,profile.idle.clipId);
  assert.equal(attackClipFor(actor.attack).clipId,profile.attack.clipId);
  const invalid={...profile,attack:{...profile.attack,clipId:'walk.down_right'}};
  await assert.rejects(loadCompanionBattleActor(invalid,'attack',read,height),/등록 정보와 시트/);
});
