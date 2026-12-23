import {isCompanion} from './companionBattle.mjs';
export const slashPath='assets/characters/default/animations/light-leather/longsword-slash/slash-v1.png';

export function actorFolder(id){
  if(id==='player')return 'assets/characters/default/animations/light-leather/';
  if(isCompanion(id))return 'assets/characters/'+id.slice('companion:'.length)+'/animations/';
  return 'assets/sprites/monsters/registered/'+id+'/';
}

export function attackMotions(id,items,defaultPath){
  const folder=actorFolder(id);
  const motions=[];
  for(const item of items){
    if(!item.path.startsWith(folder))continue;
    const action=item.path.slice(folder.length).split('/')[0];
    if(item.path!==defaultPath && !/(^|-)(attack|boxing|slash|thrust|strike|kick|push|stab)(-|$)/.test(action))continue;
    const label=item.path===slashPath?'롱소드 베기':action==='boxing'?'복싱':action==='push-kick'?'롱소드 밀치기':action==='heavy-slash'?'롱소드 강베기':action==='rising-slash'?'롱소드 올려베기':action==='thrust'?'롱소드 찌르기':action==='strong-strike'?'롱소드 강격':
      action==='attack'?'공격':action.replace(/^attack-v(\d+)$/,'공격 v$1');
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
