import type {Position, State, Unit} from '../src/client/types';
import {ACTOR_SIZES} from '../src/game/terrain/sizes';
import {BATTLE_UNIT_SIDE} from '../src/client/actorContract';


const targets = [
  {size: 'small', kind: 'slime', name: '슬라임', columnRatio: 0.38, rowRatio: 0.76},
  {size: 'medium', kind: 'beast', name: '야수', columnRatio: 0.58, rowRatio: 0.55},
  {size: 'large', kind: 'giant', name: '거인', columnRatio: 0.76, rowRatio: 0.32},
] as const;

// 기존 지형과 플레이어 시작점을 보존하고, 비교할 몬스터만 통행 가능한 칸에 분산한다.
export function createTargetReview(source: State): State {
  const state = structuredClone(source);
  const battle = state.battle;
  const player = battle?.units.find(unit => unit.side === BATTLE_UNIT_SIDE.ally);
  const enemy = battle?.units.find(unit => unit.side === BATTLE_UNIT_SIDE.enemy);
  if (!battle || !player || !enemy) throw new Error('체급 검수에 필요한 전투 참가자가 없습니다.');
  const {field} = battle;
  const key = ({column,row}:Position) => column + ',' + row;
  const occupied = new Set([player.position,...field.blocked ?? []].map(key));
  const cells = field.cells ?? [];
  const positions = new Map<string, Position>();
  // 넓은 자리가 필요한 대형부터 배치한다. 전장 가장자리에서도 표시 셀을 보드 안에 둔다.
  for (const {size,columnRatio,rowRatio} of [...targets].reverse()) {
    const span = ACTOR_SIZES[size].tiles;
    const distance = (p:Position) => (p.column-(field.columns-span)*columnRatio)**2 +
      (p.row-(field.rows-span)*rowRatio)**2;
    for (const {column,row} of [...cells].sort((a,b)=>distance(a)-distance(b))) {
      const area = Array.from({length:span*span},(_,i)=>({column:column+i%span,row:row+Math.floor(i/span)}));
      if (area.some(cell=>cell.column>=field.columns || cell.row>=field.rows || occupied.has(key(cell)))) continue;
      positions.set(size,{column,row});
      area.forEach(cell=>occupied.add(key(cell)));
      break;
    }
    if (!positions.has(size)) throw new Error(field.name+'에 세 체급을 배치할 공간이 없습니다.');
  }
  const enemies = targets.map(({size, kind, name}): Unit => ({
    ...enemy, id: 'target-' + size, monsterTypeId: kind, appearance: kind, sizeClass: size,
    name: ACTOR_SIZES[size].label + ' · ' + name, position: positions.get(size)!,
  }));
  battle.units = [player, ...enemies];
  battle.order = battle.units.map(unit => unit.id);
  battle.tactics.attacks = enemies.map(unit => ({targetId: unit.id, damage: 0}));
  return state;
}
