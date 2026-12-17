export const isHumanActor=id=>id==='player'||id==='mire';

export async function loadMireBattleActor(role,command,resolveHeight){
  const id='mire';
  async function read(action){
    const {binding}=await command('sheet-register',{companionPreview:id,action});
    const animationId='character.mire.'+action;
    const version=binding?.[4]?.match(/^v[1-9]\d*(?=\.edit-|$)/)?.[0];
    if(!version||binding[0]!==id||binding[2]!==action||binding[3]!==animationId)
      throw Error('미레의 동작 등록 정보를 확인하세요. '+action);
    const path='assets/characters/mire/animations/'+action+'/'+action+'-'+version+'.png';
    const sheet=await command('sheet-image',{source:'assets',path});
    const {animation,runtimeDimensions}=sheet;
    if(animation.animationId!==animationId||animation.version!==binding[4]||animation.clips[0]?.clipId!==binding[5])
      throw Error('미레의 등록 정보와 시트가 다릅니다. '+action);
    return {...sheet,path,runtimeDimensions:{...runtimeDimensions,referenceBodyHeight:resolveHeight(runtimeDimensions,animation)}};
  }
  const [idle,attack]=await Promise.all([read('idle'),role==='attack'?read('attack'):null]);
  return {id,idle,attack,hurt:null,fallbackIdle:idle};
}
