import type {State,Battlefield} from '../src/client/types';
import {BATTLE_UNIT_SIDE} from '../src/client/actorContract';


export function createOfficialBattlefieldFixtures(currentBattlefields:Battlefield[], currentDefaultFixtures:State[]):State[]{
 if(!Array.isArray(currentBattlefields)||!currentBattlefields.length)throw new Error('서버 전투필드 목록이 비어 있습니다.');
 return currentBattlefields.map(currentBattlefield=>{
  if(!currentBattlefield||typeof currentBattlefield.sourceMapId!=='string'||!currentBattlefield.sourceMapId.trim()||!Array.isArray(currentBattlefield.allySpawns)||!currentBattlefield.allySpawns.length||!Array.isArray(currentBattlefield.enemySpawns)||!currentBattlefield.enemySpawns.length||!Array.isArray(currentBattlefield.cells)||!Array.isArray(currentBattlefield.blocked))throw new Error('서버 전투필드 지형 또는 시작 위치가 없습니다.');
  const currentFixture=structuredClone(currentDefaultFixtures[0]);
  if(!currentFixture.battle||currentFixture.battle.units.length<2)throw new Error('공개 검수 기본 상태가 잘못되었습니다.');
  currentFixture.battle.field=currentBattlefield;
  currentFixture.battle.blocked=currentBattlefield.blocked;
  const currentAllyUnit=currentFixture.battle.units.find(currentUnit=>currentUnit.side===BATTLE_UNIT_SIDE.ally);
  const currentEnemyUnit=currentFixture.battle.units.find(currentUnit=>currentUnit.side===BATTLE_UNIT_SIDE.enemy);
  if(!currentAllyUnit||!currentEnemyUnit)throw new Error('공개 검수 기본 참가자 상태가 잘못되었습니다.');
  currentAllyUnit.position={...currentBattlefield.allySpawns[0]};
  currentEnemyUnit.position={...currentBattlefield.enemySpawns[0]};
  currentFixture.map.id=currentBattlefield.sourceMapId;
  currentFixture.me.position={...currentBattlefield.allySpawns[0]};
  return currentFixture;
 });
}

