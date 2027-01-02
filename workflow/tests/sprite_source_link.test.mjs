import test from 'node:test';
import assert from 'node:assert/strict';
import {linkedSpriteSheet,findLinkedSprite,preferRegisteredMonsterIdle,sheetCategory,sheetSource,sheetCategoryNames,sheetTitle} from '../../gui/spriteSourceLink.mjs';
test('links preserve valid source and select only one exact animation match',()=>{
  assert.deepEqual(linkedSpriteSheet('?sprite_path=rest.png&sprite_source=baseline'),{path:'rest.png',source:'baseline'});
  assert.ok(linkedSpriteSheet('?sprite_path=rest.png&sprite_source=outside').error);
  assert.deepEqual(linkedSpriteSheet('?action=asset%3Acharacter.rest'),{source:'assets',animation:'character.rest'});
  assert.ok(linkedSpriteSheet('?action=asset%3A').error);
  const rows=[{path:'rest.png',animationIds:['character.rest']},{path:'other.png',animationIds:['character.rest.extra']}];
  assert.equal(findLinkedSprite(rows,'character.rest'),'rest.png');
  assert.equal(findLinkedSprite([...rows,{path:'another.png',animationIds:['character.rest']}],'character.rest'),null);
  assert.equal(findLinkedSprite([null,{path:'bad',animationIds:'character.rest'}],'character.rest'),null);
});

test('시트 경로와 검색 분류가 원본 저장 위치를 유지한다',()=>{
  assert.equal(sheetTitle('assets/sprites/monsters/registered/slime/hurt-v1/sheet.png'),'slime · 피격 v1 · 등록본');
  const samples=[
    ['baseline','player/garam/sprite-sheets/garam-rest-front-right-60frames-v1.png'],
    ['baselineBattle','player/trace/sprite-sheets/trace-spear-ready-right-28frames-main.png'],
    ['baselineBattle','player/trace/sprite-sheets/trace-spear-attack-right-24frames-main.png'],
    ['baselineBattle','player/trace/sprite-sheets/trace-spear-hurt-right-20frames-main.png'],
    ['baseline','player/trace/sprite-sheets/trace-idle-front-right-28frames-main.png'],
    ['baselineBattle','player/garam/sprite-sheets/garam-longsword-slash-return-left-12fps-v1-p04.png'],
    ['baselineBattle','player/garam/sprite-sheets/garam-longsword-ready-right-29frames-v1.png'],
    ['baselineBattle','player/garam/sprite-sheets/garam-longsword-push-kick-right-24frames-v1.png'],
    ['baselineBattle','player/garam/sprite-sheets/garam-longsword-push-kick-right-22frames-main.png'],
    ['baselineBattle','player/garam/sprite-sheets/garam-longsword-thrust-right-56frames-v1.png'],
    ['baselineBattle','player/garam/sprite-sheets/garam-longsword-strong-strike-right-107frames-v1.png'],
    ['baselineBattle','player/garam/sprite-sheets/garam-longsword-strong-strike-right-42frames-main.png'],
    ['baselineBattle','player/garam/sprite-sheets/garam-longsword-hurt-right-12frames-main.png'],
    ['character','assets/characters/garam/animations/light-leather/idle/idle-26frames-v1.png'],

    ['characterBattle','assets/characters/garam/animations/light-leather/hurt/hurt-main.png'],
    ['characterBattle','assets/characters/garam/animations/light-leather/longsword-hurt/hurt-main.png'],
    ['characterBattle','assets/characters/mire/animations/attack/attack-v1.png'],
    ['characterBattle','assets/characters/garam/animations/light-leather/boxing/boxing-v1.png'],
    ['characterBattle','assets/characters/garam/animations/light-leather/heavy-slash/heavy-slash-main.png'],
    ['characterBattle','assets/characters/garam/animations/light-leather/rising-slash/rising-slash-main.png'],
    ['characterBattle','assets/characters/garam/animations/light-leather/thrust/thrust-main.png'],
    ['characterBattle','assets/characters/garam/animations/light-leather/strong-strike/strong-strike-main.png'],
    ['characterBattle','assets/characters/garam/animations/light-leather/longsword-ready/ready-v1.png'],
    ['humanEnemy','assets/sprites/monsters/registered/guard/idle-v1/sheet.png'],
    ['humanEnemyBattle','assets/sprites/monsters/registered/captain/ready-v1/sheet.png'],
    ['monster','assets/sprites/monsters/standing-v1/down-left-v1/slime-idle-v1.png'],
    ['monsterBattle','assets/sprites/monsters/registered/slime/attack-v1/sheet.png'],
    ['monsterBattle','assets/sprites/monsters/registered/slime/hurt-v1/sheet.png'],
    ['monster','assets/sprites/monsters/registered/slime/idle-v1/sheet.png'],
    ['monsterBattle','assets/sprites/monsters/attack-v1/field-rabbit/attack-v1.png'],
    ['effect','assets/sprites/effects/field-battle/field-battle-active-v1.png'],
  ];
  assert.deepEqual(Object.keys(sheetCategoryNames),[...new Set(samples.map(([category])=>category))]);
  for(const [category,path] of samples){
    const source=path.startsWith('player/')?'baseline':'assets';
    assert.equal(sheetCategory(path,source),category);
    assert.equal(sheetSource(category),source);
  }
});

test('전투 준비 시트는 전투 에셋으로 표시한다',()=>{
  const root = 'assets/characters/doyun/animations/';
  assert.equal(sheetCategory(root+'ready/ready-v1.png'),'characterBattle');
  assert.equal(sheetCategory(root+'idle/idle-v1.png'),'character');
  assert.equal(sheetCategory(root+'walk/walk-v1.png'),'character');
 const path='assets/sprites/monsters/registered/slime/ready-v1/sheet.png';
 assert.equal(sheetCategory(path),'monsterBattle');
 assert.equal(sheetTitle(path),'slime · 전투 준비 v1 · 등록본');
});

test('인간형 적은 등록 ID와 동작으로 구분하고 일반 몬스터와 섞이지 않는다',()=>{
  for(const id of ['guard','pursuer','captain','serk']){
    for(const action of ['idle','walk','ready','attack','hurt']){
      const path = `assets/sprites/monsters/registered/${id}/${action}-v2/sheet.png`;
      const link = linkedSpriteSheet('?sprite_path='+encodeURIComponent(path));
      assert.equal(sheetCategory(link.path,link.source),['idle','walk'].includes(action)?'humanEnemy':'humanEnemyBattle');
    }
  }
  assert.equal(sheetCategory('assets/sprites/monsters/registered/guard-beast/ready-v1/sheet.png'),'monsterBattle');
});

test('캐릭터 직접 링크는 같은 파일명을 구분하고 검색 라벨을 우선한다',()=>{
  const characterWalkPath='assets/characters/mire/animations/walk/walk-v1.png';
  assert.equal(sheetTitle(characterWalkPath),'mire · walk-v1');
  assert.equal(sheetTitle(characterWalkPath.replace('/mire/','/raon/')),'raon · walk-v1');
  assert.equal(sheetTitle(characterWalkPath,'미레 · 걷기'),'미레 · 걷기');
});

test('잿빛 여우의 전투 대기와 야외 대기를 구분한다',()=>{
  const root='assets/sprites/monsters/registered/ash-fox/';
  const battle=root+'idle-battle-v1/sheet.png';
  assert.equal(sheetCategory(battle),'monsterBattle');
  assert.equal(sheetTitle(battle),'ash-fox · 전투 대기 v1 · 등록본');
  assert.equal(sheetCategory(root+'idle-v1/sheet.png'),'monster');
  assert.equal(sheetCategory(root+'idle-v2/sheet.png'),'monster');
});

test('야외 대기 중복은 등록본을 우선하고 기존본 단독 검색과 다른 동작은 유지한다',()=>{
  const animationIds=['monster.ash-fox.idle'];
  const old={path:'assets/sprites/monsters/standing-v1/down-left-v1/ash-fox-idle-v1.png',animationIds};
  const active={path:'assets/sprites/monsters/registered/ash-fox/idle-v1/sheet.png',animationIds};
  const battle={...active,path:active.path.replace('idle-v1','idle-battle-v1')};
  assert.deepEqual(preferRegisteredMonsterIdle([old,active,battle]),[active,battle]);
  assert.deepEqual(preferRegisteredMonsterIdle([old,battle]),[old,battle]);
  assert.equal(preferRegisteredMonsterIdle([active,{...old,animationIds:['other']}]).length,2);
  assert.equal(findLinkedSprite(preferRegisteredMonsterIdle([old,active]),animationIds[0]),active.path);
});

test('등록된 인간형 적 피격 시트는 한국어 이름과 버전을 표시한다',()=>{
  for(const [enemyActorId,enemyDisplayName] of [['captain','경비대장'],['guard','병사'],['pursuer','도적 추격자'],['serk','세르크']]){
    const registeredSheetPath = `assets/sprites/monsters/registered/${enemyActorId}/hurt-v1/sheet.png`;
    assert.equal(sheetTitle(registeredSheetPath,'sheet.png'),`${enemyDisplayName} · 피격 v1 · 등록본`);
  }
});

test('인간형 적 걷기 시트는 영문 경로 대신 한국어 제목을 표시한다',()=>{
  for(const [enemyActorId,enemyDisplayName] of [['captain','경비대장'],['guard','병사'],['pursuer','도적 추격자']]){
    const registeredWalkPath = `assets/sprites/monsters/registered/${enemyActorId}/walk-v1/sheet.png`;
    const expectedWalkTitle = `${enemyDisplayName} · 걷기 v1 · 등록본`;
    assert.equal(sheetTitle(registeredWalkPath),expectedWalkTitle);
    assert.equal(sheetTitle(registeredWalkPath,'monsters · registered · '+enemyActorId+' · walk-v1 · sheet'),expectedWalkTitle);
  }
});

test('드렌의 공유 원본은 인간형 적 야외필드로, 조우 시트는 인간형 적 전투액션으로 분류한다',()=>{
  for(const action of ['idle','walk']){
    assert.equal(sheetCategory(`assets/characters/dren/animations/${action}/${action}-v1.png`),'humanEnemy');
  }
  for(const action of ['ready','attack','hurt']){
    const path = `assets/sprites/monsters/registered/dren-enemy/${action}-main/sheet.png`;
    assert.equal(sheetCategory(path),'humanEnemyBattle');
    assert.match(sheetTitle(path),/^드렌 · /);
  }
});

test('총병과 중장 호위는 같은 인간형 적의 야외와 전투 동작으로 구분한다',()=>{
  for(const [actor,name] of [['musketeer','총병'],['heavy-escort','중장 호위']]){
    for(const action of ['idle','walk','ready','attack','hurt']){
      const path = `assets/sprites/monsters/registered/${actor}/${action}-main/sheet.png`;
      assert.equal(sheetCategory(path), ['idle','walk'].includes(action) ? 'humanEnemy' : 'humanEnemyBattle');
      assert.ok(sheetTitle(path).startsWith(name+' · '));
    }
  }
});
