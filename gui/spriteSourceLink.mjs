import { sheetCategoryId, sheetSourceId, spriteAction } from './spriteSheetIds.mjs';
const REGISTERED_FOLDER = 'registered';
export const sheetCategoryNames = {
  baseline: "캐릭터 베이스라인 야외필드",
  baselineBattle: "캐릭터 베이스라인 전투액션",
  character: "캐릭터 에셋 야외필드",
  characterBattle: "캐릭터 에셋 전투액션",
  humanEnemy: "인간형 적 에셋 야외필드",
  humanEnemyBattle: "인간형 적 에셋 전투액션",
  monster: "몬스터 에셋 야외필드",
  monsterBattle: "몬스터 에셋 전투액션",
  effect: "이펙트 에셋",
};

// 실명 적의 야외 원본과 조우 키가 달라도 검수 목록에서는 같은 인물이다.
const enemyCharacterKeys = new Map([
  ['dren', 'dren-enemy'],
  ['barden', 'barden-enemy'],
  ['sabel', 'sabel-enemy'],
  ['orsen', 'orsen-enemy'],
]);
export function enemyKeyForCharacter(actor) {
  return enemyCharacterKeys.get(actor);
}

const humanEnemyKoreanNames = new Map([
  ["barden-enemy", "바르덴"], ["sabel-enemy", "사벨"], ["orsen-enemy", "오르센"],
  ["dren-enemy", "드렌"], ["guard", "병사"], ["pursuer", "도적 추격자"], ["captain", "경비대장"], ["serk", "세르크"],
]);

export function enemyDisplayName(key) {
  return Array.from(enemyCharacterKeys.values()).includes(key) ? humanEnemyKoreanNames.get(key) : undefined;
}

export function sheetSource(category){
  return category===sheetCategoryId.baseline || category===sheetCategoryId.baselineBattle ? sheetSourceId.baseline : sheetSourceId.assets;
}

// 검색어와 표시 이름에 관계없이 경로 바로가기와 검색 카드에 같은 분류를 적용한다.
export function sheetCategory(path="",source=sheetSourceId.assets){
  if(source===sheetSourceId.baseline){
    const file=path.split("/").pop();
    return /(?:^|-)(?:boxing|slash|attack|hurt|longsword-(?:ready|push-kick|thrust|strong-strike))(?:-|[.])/.test(file) ? sheetCategoryId.baselineBattle : sheetCategoryId.baseline;
  }
  if(path.startsWith("assets/sprites/effects/"))return sheetCategoryId.effect;
  if(path.startsWith("assets/sprites/monsters/")){
    const [, , , folder, actor] = path.split("/");
    const battle = /^assets\/sprites\/monsters\/(?:registered\/[^/]+\/)?(?:attack|hurt|ready|idle-battle)-[^/]+\//.test(path);
    if (folder === REGISTERED_FOLDER && humanEnemyKoreanNames.has(actor))
      return battle ? sheetCategoryId.humanEnemyBattle : sheetCategoryId.humanEnemy;
    return battle ? sheetCategoryId.monsterBattle : sheetCategoryId.monster;
  }
  const battle = /\/(?:boxing|push-kick|heavy-slash|rising-slash|thrust|strong-strike|longsword-(?:slash|ready|hurt)|ready|attack|hurt)\//.test(path);
  const character = path.match(/^assets\/characters\/([^/]+)\/animations\//)?.[1];
  if (enemyKeyForCharacter(character)) return battle ? sheetCategoryId.humanEnemyBattle : sheetCategoryId.humanEnemy;
  return battle ? sheetCategoryId.characterBattle : sheetCategoryId.character;
}

const registeredActionNames = new Map([
  [spriteAction.idle, "대기"], [spriteAction.walk, "걷기"], [spriteAction.ready, "전투 준비"],
  [spriteAction.idleBattle, "전투 대기"], [spriteAction.attack, "공격"], [spriteAction.hurt, "피격"],
]);

// 파일명이 sheet.png로 같은 등록 원본도 목록과 편집 화면에서 구분한다.
export function sheetTitle(path,fallback){
  const characterSheetMatch=path.match(/^assets\/characters\/([^/]+)\/animations\/[^/]+\/([^/]+)\.png$/);
  if(characterSheetMatch)return fallback || `${characterSheetMatch[1]} · ${characterSheetMatch[2]}`;
  const registered=path.match(/^assets\/sprites\/monsters\/registered\/([^/]+)\/([^/]+)-(main|v\d+)\/sheet\.png$/);
  const legacy=path.match(/^assets\/sprites\/monsters\/attack-(v\d+)\/([^/]+)\/attack-\1\.png$/);
  if(registered && registeredActionNames.has(registered[2])){
    const [,actorIdentifierText,actionIdentifierText,sheetVersionText] = registered;
    return `${humanEnemyKoreanNames.get(actorIdentifierText) ?? actorIdentifierText} · ${registeredActionNames.get(actionIdentifierText)} ${sheetVersionText} · 등록본`;
  }
  if(legacy)return `${legacy[2]} · 공격 ${legacy[1]} · 기존본`;
  return fallback ?? path.split("/").pop();
}

export function linkedSpriteSheet(search){
  const params=new URLSearchParams(search);
  const path=params.get('sprite_path') || '',action=params.get('action') || '';
  const source=params.get('sprite_source') ?? sheetSourceId.assets;
  if((path || action) && ![sheetSourceId.assets,sheetSourceId.baseline].includes(source))return {error:'지원하지 않는 링크 원본입니다.'};
  if(path)return {source,path};
  if(!action)return {};
  if(!action.startsWith('asset:') || action.length===6)return {error:'지원하지 않는 애니메이션 링크입니다.'};
  return {source:sheetSourceId.assets,animation:action.slice(6)};
}
export function findLinkedSprite(items,animation){
  const matches=items.filter(item=>Array.isArray(item?.animationIds) && item.animationIds.includes(animation));
  return matches.length===1 && typeof matches[0].path==='string' && matches[0].path ? matches[0].path : null;
}

// 경로로 기존본만 검색한 경우에도 편집할 수 있도록 현재 결과 안에서만 비교한다.
export function preferRegisteredMonsterIdle(items){
  const registered=new Set();
  for(const item of items){
    const actor=item.path.match(/^assets\/sprites\/monsters\/registered\/([^/]+)\/idle-(?:main|v\d+)\/sheet\.png$/)?.[1];
    if(actor && item.animationIds?.includes(`monster.${actor}.idle`))registered.add(actor);
  }
  return items.filter(item=>{
    const actor=item.path.match(/^assets\/sprites\/monsters\/standing-v1\/down-left-v1\/([^/]+)-idle-v1\.png$/)?.[1];
    return !registered.has(actor) || item.animationIds?.length!==1 || item.animationIds[0]!==`monster.${actor}.idle`;
  });
}
