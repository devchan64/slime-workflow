import test from 'node:test';
import assert from 'node:assert/strict';
import {loadMireBattleActor,isHumanActor} from '../../gui/companionBattle.mjs';

function command(name,{action,path}){
  if(name==='sheet-register')return {binding:['mire',action==='idle'?'story':'battle',action,'character.mire.'+action,'v1.edit-test',action+'.down_right']};
  assert.equal(name,'sheet-image');
  const key=path.split('/').at(-2);
  assert.equal(path,'assets/characters/mire/animations/'+key+'/'+key+'-v1.png');
  return {animation:{animationId:'character.mire.'+key,version:'v1.edit-test',clips:[{clipId:key+'.down_right'}]},runtimeDimensions:{referenceBodyHeight:key==='idle'?243:628}};
}
const height=d=>d.referenceBodyHeight;

test('미레 공격은 동작별 신체 높이를 유지한다',async()=>{
  const actor=await loadMireBattleActor('attack',command,height);
  assert.ok(isHumanActor(actor.id));
  assert.equal(actor.attack.runtimeDimensions.referenceBodyHeight,628);
  assert.equal(actor.idle.runtimeDimensions.referenceBodyHeight,243);
});
test('미레 피격은 대기를 사용하고 공격을 읽지 않는다',async()=>{
  const actor=await loadMireBattleActor('hurt',(name,payload)=>{
    assert.notEqual(payload.action,'attack');
    return command(name,payload);
  },height);
  assert.equal(actor.hurt,null);
  assert.equal(actor.fallbackIdle,actor.idle);
});
test('등록 버전이 다르면 잘못된 시트를 재생하지 않는다',async()=>{
  await assert.rejects(loadMireBattleActor('attack',(name,payload)=>{
    const result=command(name,payload);
    if(result.animation)result.animation.version='v2';
    return result;
  },height),/등록 정보와 시트/);
});
