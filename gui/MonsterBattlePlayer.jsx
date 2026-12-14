import React,{useEffect,useRef,useState} from 'react';
import {parse as parseYaml} from '../../slime-frontend/node_modules/yaml/dist/index.js';
import definitionText from '../../slime-frontend/src/game/battle/actionDefinitions.yaml';
import {CellAnimation} from '../../slime-frontend/src/game/animation/cellAnimation';
import {createBoardActorAnimation} from '../../slime-frontend/src/game/animation/boardAnimation';
import {bindCellTexture} from '../../slime-frontend/src/game/animation/cellActor';
import {calculateMonsterIdleScale} from '../../slime-frontend/src/game/animation/actorScale';
import {resolveActorArtworkDirection} from '../../slime-frontend/src/game/animation/facing';
import {calculatePresentationActorLayout,shouldMirrorPresentationActor} from '../../slime-frontend/src/game/battle/actionLayout';
import {calculatePresentationReactionOffset} from '../../slime-frontend/src/game/battle/actionTimeline';
import GeneratorSectionCard from './GeneratorSectionCard.jsx';
import {managementCommand} from './managementCommand.js';

const definition=parseYaml(definitionText);
const monsters=[['slime','슬라임'],['field-rabbit','들토끼'],['beast','야수'],['giant','거인'],['stone-crab','돌게'],['ridge-boar','멧돼지'],['lantern-moth','등불나방'],['reed-crawler','갈대 몬스터'],['ash-fox','잿빛 여우'],['crystal-lizard','수정 도마뱀'],['moss-turtle','이끼거북'],['mist-frog','안개 개구리'],['sand-scorpion','모래 전갈'],['ember-hedgehog','불씨 고슴도치'],['crystal-bat','수정 박쥐']];
const actorOptions=[['player','기본 캐릭터'],...monsters];
const activeAttack={'slime':'attack-v2','field-rabbit':'attack-v2','beast':'attack-v2','stone-crab':'attack-v2','ridge-boar':'attack-v2','lantern-moth':'attack-v1'};
const activeHurt=new Set(['slime','field-rabbit']);
const rootPath=monster=>`assets/sprites/monsters/registered/${monster}/`;
function pickSheet(items,monster,action){const prefix=rootPath(monster)+action+'-v';return items.filter(item=>item.path.startsWith(prefix)&&/^\d+\/sheet\.png$/.test(item.path.slice(prefix.length))).sort((a,b)=>Number(b.path.slice(prefix.length).split('/')[0])-Number(a.path.slice(prefix.length).split('/')[0]))[0]?.path;}
function loadImage(source){return new Promise((resolve,reject)=>{const image=new Image();image.onload=()=>resolve(image);image.onerror=()=>reject(new Error('전투 이미지 로딩에 실패했습니다.'));image.src=source;});}
const imageFromData=data=>loadImage('data:image/png;base64,'+data);
async function loadActor(id,signal){
  const load=path=>managementCommand('character-animation','sheet-image',{source:'assets',path},{signal});
  if(id==='player'){
    const [idle,attack]=await Promise.all([load('assets/characters/default/animations/light-leather/idle/idle-19frames-v1.png'),load('assets/characters/default/animations/light-leather/longsword-slash/slash-v1.png')]);
    return {id,idle,attack,hurt:null};
  }
  const {items}=await managementCommand('character-animation','sheet-search',{source:'assets',query:id},{signal});
  const idlePath=rootPath(id)+(id==='ash-fox'?'idle-v2':'idle-v1')+'/sheet.png';
  const attackPath=activeAttack[id]?rootPath(id)+activeAttack[id]+'/sheet.png':pickSheet(items,id,'attack');
  const hurtPath=activeHurt.has(id)?rootPath(id)+'hurt-v1/sheet.png':pickSheet(items,id,'hurt');
  const [idle,attack]=await Promise.all([load(idlePath),attackPath?load(attackPath):null]);
  let hurt=hurtPath?await load(hurtPath):null,candidateError='';
  if(!hurt){try{hurt=await managementCommand('character-animation','sheet-image',{source:'candidate',path:id},{signal});}catch(error){if(signal.aborted)throw error;candidateError=error.message;}}
  return {id,idle,attack,hurt,candidateError};
}
function BattleCanvas({actors,request,zoom,paused,onFrame,onError}){
  const holder=useRef(null),requestRef=useRef(request),zoomRef=useRef(zoom),pausedRef=useRef(paused),callbacks=useRef({onFrame,onError});requestRef.current=request;zoomRef.current=zoom;pausedRef.current=paused;callbacks.current={onFrame,onError};
  useEffect(()=>{let disposed=false,game;
    (async()=>{
      const Phaser=await import('../../slime-frontend/node_modules/phaser/dist/phaser.esm.js');
      const background=await loadImage('/management/map-assets/files/assets/backgrounds/battle/forest-clearing-v1.png');
      const entries=await Promise.all(actors.map(async actor=>{const sheets={};for(const action of ['idle','attack','hurt']){const record=actor[action];if(record)sheets[action]={...record,animation:action==='idle'?createBoardActorAnimation(record.animation):new CellAnimation(record.animation),image:await imageFromData(record.image)};}return {...actor,sheets};}));
      if(disposed)return;
      let renders=[],serial=-1,startedAt=0,playing=false,lastFrame='',impact,playbackTime=0,lastTick=null;
      const ground=360*definition.groundViewportRatio;
      const baseHeight=Math.min(360*definition.heightViewportRatio,720*0.22);
      const labelFor=id=>actorOptions.find(option=>option[0]===id)?.[1]||id;
      game=new Phaser.Game({type:Phaser.AUTO,parent:holder.current,width:720,height:360,backgroundColor:'#07131b',audio:{noAudio:true},scale:{mode:Phaser.Scale.FIT,autoCenter:Phaser.Scale.CENTER_BOTH},scene:{
        create(){
          this.textures.addImage('background',background);const backgroundScale=Math.max(720/background.width,(360*0.6)/background.height);this.add.image(360,180,'background').setScale(backgroundScale).setCrop((background.width-720/backgroundScale)/2,(background.height-360*0.6/backgroundScale)/2,720/backgroundScale,360*0.6/backgroundScale);
          entries.forEach((actor,index)=>Object.entries(actor.sheets).forEach(([action,sheet])=>{const key=`actor-${index}-${action}`;this.textures.addImage(key,sheet.image);bindCellTexture(this,key,sheet.animation);}));
          const leftIndex=entries[1].id==='player'&&entries[0].id!=='player'?1:0;
          const sizes=entries.map(actor=>actor.id==='player'?1:(actor.sheets.idle.runtimeDimensions?.gameBodyHeight||80)/80);
          const maxSize=Math.max(...sizes);const heights=sizes.map(size=>baseHeight*size/maxSize*zoomRef.current);
          const scales=entries.map((actor,index)=>actor.id==='player'?heights[index]/actor.sheets.idle.runtimeDimensions.referenceBodyHeight:calculateMonsterIdleScale(heights[index],actor.sheets.idle.animation.data.frames[0].rect.height));
          const bounds=entries.map((actor,index)=>{const frame=actor.sheets.idle.animation.data.frames[0],mirror=shouldMirrorPresentationActor(resolveActorArtworkDirection(actor.id==='player'?'human':actor.id),index===leftIndex);return {side:index===leftIndex?'ally':'enemy',minimumOffsetX:(mirror?frame.anchor.x-frame.rect.width:-frame.anchor.x)*scales[index],maximumOffsetX:(mirror?frame.anchor.x:frame.rect.width-frame.anchor.x)*scales[index]};});
          const contactGap=baseHeight*definition.contactBodyGapRatio,initialGap=Math.max(contactGap,720*definition.initialGapViewportRatio),layout=calculatePresentationActorLayout(720,bounds,initialGap);
          renders=entries.map((actor,index)=>{const shadow=this.add.ellipse(0,ground,heights[index]*0.48,heights[index]*0.1,0x000000,0.45);const image=this.add.image(layout.positions[index],ground,`actor-${index}-idle`);const name=this.add.text(layout.positions[index],ground+baseHeight*0.12,labelFor(actor.id),{fontFamily:'sans-serif',fontSize:'13px',color:index===leftIndex?'#9eeaff':'#ffbfad',stroke:'#10251b',strokeThickness:3}).setOrigin(0.5,0);return {actor,image,name,shadow,baseX:layout.positions[index],height:heights[index]*layout.scale,scale:scales[index]*layout.scale,mirror:shouldMirrorPresentationActor(resolveActorArtworkDirection(actor.id==='player'?'human':actor.id),index===leftIndex),approach:(initialGap-contactGap)*layout.scale};});
          impact=this.add.graphics();
        },
        update(now){if(!renders.length)return;if(lastTick!==null&&!pausedRef.current)playbackTime+=Math.max(0,now-lastTick);lastTick=now;
          if(serial!==requestRef.current.serial){serial=requestRef.current.serial;playing=requestRef.current.action==='attack';startedAt=playbackTime;}
          const attack=renders[0].actor.sheets.attack,attackClip=attack?.animation.data.clips[0];
          const durations=attackClip?.frames.map(frame=>frame.durationMs)||[167,167,167,167,167,167,167,167];
          const hitTime=durations.slice(0,renders[0].actor.id==='player'?16:4).reduce((a,b)=>a+b,0);
          const attackDuration=durations.reduce((a,b)=>a+b,0),hurtClip=renders[1].actor.sheets.hurt?.animation.data.clips[0],hurtDuration=hurtClip?.frames.reduce((sum,frame)=>sum+frame.durationMs,0)||0;
          const elapsed=playing?Math.max(0,playbackTime-startedAt-definition.layoutDurationMs):0;
          const total=definition.layoutDurationMs+Math.max(attackDuration,hitTime+Math.max(definition.recoveryDurationMs,hurtDuration,definition.effectDurationMs))+definition.layoutDurationMs;
          if(playing&&playbackTime-startedAt>=total)playing=false;
          const progress=playing?Math.min(1,elapsed/Math.max(hitTime,1)):0,smooth=progress*progress*(3-2*progress),recovery=playing&&elapsed>hitTime?Math.max(0,1-(elapsed-hitTime)/definition.recoveryDurationMs):1;
          const direction=Math.sign(renders[1].baseX-renders[0].baseX);impact.clear();
          renders.forEach((render,index)=>{
            let action='idle',time=playbackTime;if(playing&&index===0&&attack&&elapsed<attackDuration){action='attack';time=elapsed;}
            if(playing&&index===1&&render.actor.sheets.hurt&&elapsed>=hitTime&&elapsed<hitTime+hurtDuration){action='hurt';time=elapsed-hitTime;}
            const sheet=render.actor.sheets[action],clip=sheet.animation.data.clips[0],sample=sheet.animation.sample(clip.clipId,time),frame=sample.frame;
            const reaction=playing&&index===1?calculatePresentationReactionOffset(elapsed-hitTime,0,definition.hitBodyRatio,definition.reactionRiseMs,definition.recoveryDurationMs)*render.height:0;
            const approach=playing&&index===0?(render.approach*smooth+(-definition.preparationBodyRatio+(definition.preparationBodyRatio+definition.attackBodyRatio)*progress)*render.height)*recovery:0;
            const position=render.baseX+direction*(index===0?approach:reaction);
            const actionScale=action==='attack'&&render.actor.id==='player'?render.height/sheet.runtimeDimensions.referenceBodyHeight:render.scale;
            render.image.setPosition(position,ground).setTexture(`actor-${index}-${action}`,`cell:${sheet.animation.data.animationId}@${sheet.animation.data.version}:${frame.frameId}`).setOrigin(render.mirror?1-frame.anchor.x/frame.rect.width:frame.anchor.x/frame.rect.width,frame.anchor.y/frame.rect.height).setFlipX(render.mirror).setScale(actionScale);render.name.setX(position);render.shadow.setPosition(position,ground);
            if(index===1&&playing&&elapsed>=hitTime&&elapsed<hitTime+definition.effectDurationMs){const alpha=1-(elapsed-hitTime)/definition.effectDurationMs;impact.lineStyle(4,0xffe4a1,alpha).strokeCircle(position,ground-render.height*0.5,render.height*0.18);}
            if(index===0){const text=playing?`${action} · ${frame.frameId}`:'복귀 기준 자세';if(text!==lastFrame){lastFrame=text;callbacks.current.onFrame(text);}}
          });
        }} });
    })().catch(error=>{if(!disposed)callbacks.current.onError(error.message);});return()=>{disposed=true;game?.destroy(true);};
  },[actors,zoom]);
  return <div ref={holder} aria-label="전투 액션 미리보기" style={{width:'100%',maxWidth:720,aspectRatio:'2 / 1'}}/>;
}
export default function MonsterBattlePlayer(){
  const [open,setOpen]=useState(false),[attacker,setAttacker]=useState('player'),[target,setTarget]=useState('slime'),[actors,setActors]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[frame,setFrame]=useState(''),[zoom,setZoom]=useState(1),[paused,setPaused]=useState(true),[request,setRequest]=useState({action:'idle',serial:0});
  useEffect(()=>{if(!open)return;const controller=new AbortController();setBusy(true);setActors(null);setError('');setFrame('');setPaused(true);setRequest(previous=>({action:'idle',serial:previous.serial+1}));
    Promise.all([loadActor(attacker,controller.signal),loadActor(target,controller.signal)]).then(result=>{if(!controller.signal.aborted){setActors(result);setBusy(false);}}).catch(problem=>{if(!controller.signal.aborted){setError(problem.message);setBusy(false);}});return()=>controller.abort();
  },[attacker,target,open]);
  const play=action=>{setPaused(false);setRequest(previous=>({action,serial:previous.serial+1}));};
  return <GeneratorSectionCard title="몬스터 전투 액션 재생" open={open} onOpenChange={setOpen} summary="공격자 · 피격자 선택">{open&&<div className="ui-control-panel">
    <p>공격자와 피격자를 선택해 전투 장면을 재생합니다. 기존 대기 시트는 복귀 비교 기준입니다.</p>
    <div className="ui-action-row"><label>공격자 <select value={attacker} onChange={event=>setAttacker(event.target.value)}>{actorOptions.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label><label>피격자 <select value={target} onChange={event=>setTarget(event.target.value)}>{actorOptions.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label><label>확대 <select value={zoom} onChange={event=>{setZoom(Number(event.target.value));play('idle');}}><option value={0.5}>0.5배</option><option value={1}>1배</option><option value={1.5}>1.5배</option><option value={2}>2배</option></select></label></div>
    {busy&&<p role="status">전투 시트를 불러오는 중입니다…</p>}{error&&<p role="alert">{error}</p>}
    {actors&&<><p>공격자 공격: {actors[0].attack?(attacker==='player'||activeAttack[attacker]?'게임 연결됨':'등록본 · 게임 미연결'):'없음 · 대기 동작으로 표시'} · 피격자 피격: {actors[1].hurt?(actors[1].hurt.candidate?'미등록 후보 · 앵커 검수 필요':activeHurt.has(target)?'게임 연결됨':'등록본 · 게임 미연결'):'없음 · 대기 동작으로 반응'}</p>
    {actors[1].candidateError&&<p>피격 후보: {actors[1].candidateError}</p>}
    <div className="ui-action-row"><button type="button" onClick={()=>play('idle')}>기준 자세</button><button type="button" onClick={()=>play('attack')}>공격 재생</button><button type="button" onClick={()=>setPaused(value=>!value)}>{paused?'재생':'일시정지'}</button><span role="status">{paused?'일시정지 · ':''}{frame}</span></div>
    <BattleCanvas actors={actors} request={request} zoom={zoom} paused={paused} onFrame={setFrame} onError={setError}/>
    <details><summary>재생 시트 경로</summary>{actors.map((actor,index)=><p key={index}>{index===0?'공격자':'피격자'} · 기준: {actor.idle.path} · {index===0?'공격: '+(actor.attack?.path||'없음'):'피격: '+(actor.hurt?.candidate?`로컬 후보 ${actor.hurt.review?.run} / ${actor.id}`:actor.hurt?.path||'없음')}</p>)}</details>
    <p>게임의 Phaser와 배치·반동 계산, 재생 시간 설정을 사용한 시트 검수 화면입니다. 이펙트는 간략화되어 있으며 서버 결과와 피해 판정은 생성하지 않습니다.</p></>}
  </div>}</GeneratorSectionCard>;
}
