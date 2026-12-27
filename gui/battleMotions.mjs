import { battleActorId, COMPANION_PREFIX } from './battlePreviewIds.mjs';
import { spriteAction } from './spriteSheetIds.mjs';
import {isCompanion} from './companionBattle.mjs';
export const slashPath='assets/characters/garam/animations/light-leather/longsword-slash/slash-v1.png';

export function actorFolder(id){
  if(id===battleActorId.player)return 'assets/characters/garam/animations/light-leather/';
  if(isCompanion(id))return 'assets/characters/'+id.slice(COMPANION_PREFIX.length)+'/animations/';
  return 'assets/sprites/monsters/registered/'+id+'/';
}

const motionLabels = new Map([
  ['boxing', '복싱'],
  [spriteAction.pushKick, '롱소드 밀치기'],
  [spriteAction.heavySlash, '롱소드 강베기'],
  [spriteAction.risingSlash, '롱소드 올려베기'],
  [spriteAction.thrust, '롱소드 찌르기'],
  [spriteAction.strongStrike, '롱소드 강격'],
  [spriteAction.attack, '공격'],
]);

function motionLabel(path, action) {
  if (path === slashPath) return '롱소드 베기';
  return motionLabels.get(action) ?? action.replace(/^attack-v(\d+)$/, '공격 v$1');
}

export function attackMotions(id,items,defaultPath){
  const folder=actorFolder(id);
  const motions=[];
  for(const item of items){
    if(!item.path.startsWith(folder))continue;
    const action=item.path.slice(folder.length).split('/')[0];
    if(item.path!==defaultPath && !/(^|-)(attack|boxing|slash|thrust|strike|kick|push|stab)(-|$)/.test(action))continue;
    const label = motionLabel(item.path, action);
    motions.push({path:item.path,label});
  }
  const labels=motions.map(item=>item.label);
  for(const item of motions){
    if(labels.indexOf(item.label)!==labels.lastIndexOf(item.label))
      item.label+=' · '+item.path.split('/').pop().replace(/\.png$/,'');
  }
  return motions.sort((a,b)=>Number(b.path===defaultPath)-Number(a.path===defaultPath));
}

export function attackClipFor(sheet){
  if(!sheet)return null;
  const clips=sheet.animation.data?.clips??sheet.animation.clips;
  const clip=sheet.clipId?clips.find(c=>c.clipId===sheet.clipId):clips[0];
  if(!clip)throw Error('선택한 공격 모션을 찾지 못했습니다.');
  return clip;
}
