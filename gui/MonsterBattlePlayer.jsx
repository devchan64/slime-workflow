import {renderBattleSpriteFrame} from '../../slime-frontend/src/game/animation/battleSpriteFrame';
import {drawBattleBackdrop} from '../../slime-frontend/src/game/battle/battleBackdrop';
import {readBattleSpriteGeometry} from '../../slime-frontend/src/game/battle/spriteGeometry';
import React,{useEffect,useRef,useState} from 'react';
import {parse as parseYaml} from '../../slime-frontend/node_modules/yaml/dist/index.js';
import definitionText from '../../slime-frontend/src/game/battle/actionDefinitions.yaml';
import {CellAnimation} from '../../slime-frontend/src/game/animation/cellAnimation';
import {createBoardActorAnimation} from '../../slime-frontend/src/game/animation/boardAnimation';
import {bindCellTexture} from '../../slime-frontend/src/game/animation/cellActor';
import {calculateMonsterIdleScale} from '../../slime-frontend/src/game/animation/actorScale';
import {battleSpriteScale} from '../../slime-frontend/src/game/battle/battleSpriteScale';
import {resolveActorArtworkDirection} from '../../slime-frontend/src/game/animation/facing';
import {calculatePresentationActorLayout,shouldMirrorPresentationActor,calculateBattleViewport} from '../../slime-frontend/src/game/battle/actionLayout';
import {calculatePresentationReactionOffset,presentationContactTime,calculateBattleApproach} from '../../slime-frontend/src/game/battle/actionTimeline';
import StatusTag from './StatusTag.jsx';
import GeneratorSectionCard from './GeneratorSectionCard.jsx';
import {managementCommand} from './managementCommand.js';

const definition=parseYaml(definitionText);
const monsters=[['slime','슬라임'],['field-rabbit','들토끼'],['beast','야수'],['giant','거인'],['stone-crab','돌게'],['ridge-boar','멧돼지'],['lantern-moth','등불나방'],['reed-crawler','갈대 몬스터'],['ash-fox','잿빛 여우'],['crystal-lizard','수정 도마뱀'],['moss-turtle','이끼거북'],['mist-frog','안개 개구리'],['sand-scorpion','모래 전갈'],['ember-hedgehog','불씨 고슴도치'],['crystal-bat','수정 박쥐']];
const actorOptions=[['player','기본 캐릭터'],...monsters];
const activeAttack={'slime':'attack-v2','field-rabbit':'attack-v2','beast':'attack-v2','giant':'attack-v3','stone-crab':'attack-v2','ridge-boar':'attack-v2','lantern-moth':'attack-v1','reed-crawler':'attack-v3','ash-fox':'attack-v3','crystal-lizard':'attack-v3','moss-turtle':'attack-v3','mist-frog':'attack-v3','sand-scorpion':'attack-v2','ember-hedgehog':'attack-v2','crystal-bat':'attack-v2'};
const activeHurt=new Set(monsters.map(([id])=>id));
const rootPath=monster=>`assets/sprites/monsters/registered/${monster}/`;
function pickSheet(items,monster,action){const prefix=rootPath(monster)+action+'-v';return items.filter(item=>item.path.startsWith(prefix)&&/^\d+\/sheet\.png$/.test(item.path.slice(prefix.length))).sort((a,b)=>Number(b.path.slice(prefix.length).split('/')[0])-Number(a.path.slice(prefix.length).split('/')[0]))[0]?.path;}
function loadImage(source){return new Promise((resolve,reject)=>{const image=new Image();image.onload=()=>resolve(image);image.onerror=()=>reject(new Error('전투 이미지 로딩에 실패했습니다.'));image.src=source;});}
const imageFromData=data=>loadImage('data:image/png;base64,'+data);
async function loadActor(id,role,stance,signal){
  const load=path=>managementCommand('character-animation','sheet-image',{source:'assets',path},{signal});
  if(id==='player'){
    const [idle,attack]=await Promise.all([load('assets/characters/default/animations/light-leather/idle/idle-26frames-v1.png'),role==='attack'?load('assets/characters/default/animations/light-leather/longsword-slash/slash-v1.png'):null]);
    return {id,idle,attack,hurt:null};
  }
  const {items}=await managementCommand('character-animation','sheet-search',{source:'assets',query:id},{signal});
  const idlePath=rootPath(id)+(id==='ash-fox'?'idle-v2':'idle-v1')+'/sheet.png';
  const attackPath=activeAttack[id]?rootPath(id)+activeAttack[id]+'/sheet.png':pickSheet(items,id,'attack');
  const hurtPath=activeHurt.has(id)?rootPath(id)+'hurt-v1/sheet.png':pickSheet(items,id,'hurt');
  const readyPath=pickSheet(items,id,'ready');
  if(stance==='ready'&&!readyPath)throw new Error('등록된 전투 준비 시트가 없습니다: '+id);
  const [registeredIdle,attack,ready]=await Promise.all([load(idlePath),role==='attack'&&attackPath?load(attackPath):null,stance==='ready'?load(readyPath):null]);
  const idle=ready?{...ready,isReady:true,runtimeDimensions:{...ready.runtimeDimensions,gameBodyHeight:registeredIdle.runtimeDimensions?.gameBodyHeight}}:registeredIdle;
  let hurt=role==='hurt'&&hurtPath?await load(hurtPath):null,candidateError='';
  if(role==='hurt'&&!hurt){try{hurt=await managementCommand('character-animation','sheet-image',{source:'candidate',path:id},{signal});}catch(error){if(signal.aborted)throw error;candidateError=error.message;}}
  return {id,idle,attack,hurt,candidateError};
}
function BattleCanvas({actors,request,zoom,backgroundId,paused,heightGuide,anchorGuide,onFrame,onError}){
  const holder=useRef(null),requestRef=useRef(request),zoomRef=useRef(zoom),pausedRef=useRef(paused),guideRef=useRef({heightGuide,anchorGuide}),callbacks=useRef({onFrame,onError});requestRef.current=request;zoomRef.current=zoom;pausedRef.current=paused;guideRef.current={heightGuide,anchorGuide};callbacks.current={onFrame,onError};
  useEffect(()=>{let disposed=false,game;
    (async()=>{
      const Phaser=await import('../../slime-frontend/node_modules/phaser/dist/phaser.esm.js');
      const background=await loadImage('/management/map-assets/files/assets/backgrounds/battle/'+backgroundId+'-v1.png');
      const entries=await Promise.all(actors.map(async actor=>{const sheets={};for(const action of ['idle','attack','hurt']){const record=actor[action];if(record)sheets[action]={...record,animation:action==='idle'?createBoardActorAnimation(record.animation):new CellAnimation(record.animation),image:await imageFromData(record.image)};}return {...actor,sheets};}));
      if(disposed)return;
      let renders=[],serial=-1,startedAt=0,playing=false,lastFrame='',impact,guides,guideLabels=[],guideScale=1,playbackTime=0,lastTick=null;
      const sizes=entries.map(actor=>actor.id==='player'?1:(actor.sheets.idle.runtimeDimensions?.gameBodyHeight||80)/80);
      const viewport=calculateBattleViewport(720,540,Math.max(...sizes),definition.heightViewportRatio,definition.groundViewportRatio);
      const ground=viewport.ground, baseHeight=viewport.baseHeight;
      const labelFor=id=>actorOptions.find(option=>option[0]===id)?.[1]||id;
      game=new Phaser.Game({type:Phaser.AUTO,parent:holder.current,width:720,height:540,backgroundColor:'#07131b',audio:{noAudio:true},scale:{mode:Phaser.Scale.FIT,autoCenter:Phaser.Scale.CENTER_BOTH},scene:{
        create(){
          this.textures.addImage('background',background);
          drawBattleBackdrop(this,'background',{x:0,y:0},720,540,viewport.backgroundHeight,0);
          entries.forEach((actor,index)=>Object.entries(actor.sheets).forEach(([action,sheet])=>{const key=`actor-${index}-${action}`;this.textures.addImage(key,sheet.image);bindCellTexture(this,key,sheet.animation);}));
          const leftIndex=entries[1].id==='player'&&entries[0].id!=='player'?1:0;
          const heights=sizes.map(size=>baseHeight*size*zoomRef.current);
          const scales=entries.map((actor,index)=>actor.id==='player'?heights[index]/actor.sheets.idle.runtimeDimensions.referenceBodyHeight:calculateMonsterIdleScale(heights[index],actor.sheets.idle.animation.data.frames[0].rect.height));
          const bounds=entries.map((actor,index)=>{const sheet=actor.sheets.idle,mirror=shouldMirrorPresentationActor(resolveActorArtworkDirection(actor.id==='player'?'human':actor.id),index===leftIndex);const geometry=[...readBattleSpriteGeometry(sheet.image,sheet.animation).values()];return {side:index===leftIndex?'ally':'enemy',minimumOffsetX:Math.min(...geometry.map(frame=>(mirror?frame.anchorX-frame.maximumX:frame.minimumX-frame.anchorX)*scales[index])),maximumOffsetX:Math.max(...geometry.map(frame=>(mirror?frame.anchorX-frame.minimumX:frame.maximumX-frame.anchorX)*scales[index]))};});
          const contactGap=baseHeight*definition.contactBodyGapRatio,initialGap=Math.max(contactGap,720*definition.initialGapViewportRatio),layout=calculatePresentationActorLayout(720,bounds,initialGap);
          guideScale=baseHeight/80*zoomRef.current*layout.scale;
          renders=entries.map((actor,index)=>{const shadow=this.add.ellipse(0,ground,heights[index]*0.48,heights[index]*0.1,0x000000,1);const image=this.add.image(layout.positions[index],ground,`actor-${index}-idle`);const name=actor.id==='player'?null:this.add.text(layout.positions[index],ground+baseHeight*0.12,labelFor(actor.id),{fontFamily:'"Pretendard Variable", system-ui, sans-serif',fontSize:Math.max(10,baseHeight*0.11)+'px',color:index===leftIndex?'#9eeaff':'#ffbfad',stroke:'#10251b',strokeThickness:3}).setOrigin(0.5,0).setScale(layout.scale);return {actor,image,name,shadow,baseX:layout.positions[index],height:heights[index]*layout.scale,scale:scales[index]*layout.scale,mirror:shouldMirrorPresentationActor(resolveActorArtworkDirection(actor.id==='player'?'human':actor.id),index===leftIndex),approach:(initialGap-contactGap)*layout.scale};});
          impact=this.add.graphics();
          guides=this.add.graphics();
          guideLabels=[40,80,120,160].map(value=>this.add.text(5,0,value+' px',{fontSize:'12px',color:'#ffffff',backgroundColor:'#102d33'}));
        },
        update(now){if(!renders.length)return;if(lastTick!==null&&!pausedRef.current)playbackTime+=Math.max(0,now-lastTick);lastTick=now;
          if(serial!==requestRef.current.serial){serial=requestRef.current.serial;playing=requestRef.current.action==='attack';if(requestRef.current.action==='seek')playbackTime=Math.round((requestRef.current.frame-1)*1000/6)+1;startedAt=playbackTime;}
          const attack=renders[0].actor.sheets.attack,attackClip=attack?.animation.data.clips[0];
          const durations=attackClip?.frames.map(frame=>frame.durationMs)||[167,167,167,167,167,167,167,167];
          const hitTime=presentationContactTime(durations,renders[0].actor.id==='player');
          const attackDuration=durations.reduce((a,b)=>a+b,0),hurtClip=renders[1].actor.sheets.hurt?.animation.data.clips[0],hurtDuration=hurtClip?.frames.reduce((sum,frame)=>sum+frame.durationMs,0)||0;
          const elapsed=playing?Math.max(0,playbackTime-startedAt-definition.layoutDurationMs):0;
          const total=definition.layoutDurationMs+Math.max(attackDuration,hitTime+Math.max(definition.recoveryDurationMs,hurtDuration,definition.effectDurationMs))+definition.layoutDurationMs;
          if(playing&&playbackTime-startedAt>=total)playing=false;
          const progress=playing?Math.min(1,elapsed/Math.max(hitTime,1)):0,smooth=progress*progress*(3-2*progress),recovery=playing&&elapsed>hitTime?Math.max(0,1-(elapsed-hitTime)/definition.recoveryDurationMs):1;
          const direction=Math.sign(renders[1].baseX-renders[0].baseX);impact.clear();
          guides.clear();
          guideLabels.forEach((label,i)=>{const y=ground-[40,80,120,160][i]*guideScale;label.setVisible(guideRef.current.heightGuide && y>=0 && y<540).setY(Math.max(0,y-14));if(guideRef.current.heightGuide && y>=0){guides.lineStyle(1,0x64e8d1,0.85).lineBetween(0,y,720,y);}});
          const labels=[];
          renders.forEach((render,index)=>{
            let action='idle',time=playbackTime;if(playing&&index===0&&attack&&elapsed<attackDuration){action='attack';time=elapsed;}
            if(playing&&index===1&&render.actor.sheets.hurt&&elapsed>=hitTime&&elapsed<hitTime+hurtDuration){action='hurt';time=elapsed-hitTime;}
            const sheet=render.actor.sheets[action],clip=sheet.animation.data.clips[0],sample=sheet.animation.sample(clip.clipId,time),frame=sample.frame;
            const reaction=playing&&index===1?calculatePresentationReactionOffset(elapsed-hitTime,0,definition.hitBodyRatio,definition.reactionRiseMs,definition.recoveryDurationMs)*render.height:0;
            const approach=playing&&index===0?calculateBattleApproach(elapsed,hitTime,definition.recoveryDurationMs,render.approach,render.height,definition.preparationBodyRatio,definition.attackBodyRatio):0;
            const position=render.baseX+direction*(index===0?approach:reaction);
            const actionScale=action==='attack'&&render.actor.id==='player'?render.height/sheet.runtimeDimensions.referenceBodyHeight:render.scale*(render.actor.id==='player'?1:battleSpriteScale(render.actor.id,action==='idle'?'ready':action,sheet.animation.data.version));
            renderBattleSpriteFrame(render.image,`actor-${index}-${action}`,sheet.animation,frame,render.mirror);render.image.setPosition(position,ground).setFlipX(render.mirror).setScale(actionScale);render.name?.setX(position);const currentShadow=sheet.runtimeDimensions?.battleShadow ?? {width:0.48,height:0.1,opacity:0.45};render.shadow.setPosition(position,ground).setDisplaySize(render.height*currentShadow.width,render.height*currentShadow.height).setAlpha(currentShadow.opacity);
            if(guideRef.current.anchorGuide){guides.lineStyle(1,0xff6767,0.95).lineBetween(position,0,position,540).lineBetween(position-10,ground,position+10,ground).strokeCircle(position,ground,5);}
            if(index===1&&playing&&elapsed>=hitTime&&elapsed<hitTime+definition.effectDurationMs){const alpha=1-(elapsed-hitTime)/definition.effectDurationMs;impact.lineStyle(4,0xffe4a1,alpha).strokeCircle(position,ground-render.height*0.5,render.height*0.18);}
            const number=sheet.animation.data.frames.indexOf(frame)+1;
            labels.push(action==='idle'?(sheet.isReady?'준비 '+number+'번':'대기'):(index===0?'공격':'피격')+' '+number+'번');
          });
          const text='공격자 '+labels[0]+' · 피격자 '+labels[1];
          if(text!==lastFrame){lastFrame=text;callbacks.current.onFrame(text);}
        }} });
    })().catch(error=>{if(!disposed)callbacks.current.onError(error.message);});return()=>{disposed=true;game?.destroy(true);};
  },[actors,zoom,backgroundId]);
  return <div ref={holder} className="sprite-battle-canvas" role="img" aria-label="전투 액션 미리보기"/>;
}
function ActorField({label,value,onChange}){
  return <label>{label}<select value={value} onChange={event=>onChange(event.target.value)}>
    {actorOptions.map(([id,name])=><option key={id} value={id}>{name}</option>)}
  </select></label>;
}

function SheetStatus({label,sheet,connected}){
  const tone=!sheet?'unknown':connected?'completed':'pending';
  const state=!sheet?'시트 없음 · 대기 동작 사용':sheet.candidate?'미등록 후보':connected?'게임 연결됨':'등록본 · 게임 미연결';
  return <span>{label} <StatusTag tone={tone}>{state}</StatusTag></span>;
}

function SheetPaths({role,actor,action}){
  const sheet=actor[action];
  const source=sheet?.candidate?'로컬 후보 · '+sheet.review.run+' / '+actor.id:sheet?.path;
  return <div>
    <strong>{role} · {actorOptions.find(([id])=>id===actor.id)[1]}</strong>
    <p className="sprite-source-path">{actor.idle.isReady?'전투 준비 등록본 · ':'대기 · '}{actor.idle.path}</p>
    <p className="sprite-source-path">{action==='attack'?'공격':'피격'} · {source||'시트 없음'}</p>
  </div>;
}

export default function MonsterBattlePlayer(){
  const [open,setOpen]=useState(false),[attacker,setAttacker]=useState('player'),[target,setTarget]=useState('slime'),[actors,setActors]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[frame,setFrame]=useState(''),[zoom,setZoom]=useState(1),[paused,setPaused]=useState(true),[request,setRequest]=useState({action:'idle',serial:0});
  const [heightGuide,setHeightGuide]=useState(true),[anchorGuide,setAnchorGuide]=useState(true);
  const [reviewFrame,setReviewFrame]=useState(1);
  const [stance,setStance]=useState('idle');
  const [backgroundId,setBackgroundId]=useState('mist-lake');
  const [retry,setRetry]=useState(0);
  useEffect(()=>{if(!open)return;const controller=new AbortController();setBusy(true);setActors(null);setError('');setFrame('');setReviewFrame(1);setPaused(true);setRequest(previous=>({action:'idle',serial:previous.serial+1}));
    Promise.all([loadActor(attacker,'attack',stance,controller.signal),loadActor(target,'hurt',stance,controller.signal)]).then(result=>{if(!controller.signal.aborted){setActors(result);setBusy(false);}}).catch(problem=>{if(!controller.signal.aborted){setError(problem.message==='Failed to fetch'?'전투 시트를 불러오지 못했습니다. 연결을 확인하고 다시 시도하세요.':problem.message);setBusy(false);}});return()=>controller.abort();
  },[attacker,target,stance,open,retry]);
  const play=action=>{setPaused(false);setRequest(previous=>({action,serial:previous.serial+1}));};
  const seekReadyFrame=value=>{setReviewFrame(value);setPaused(true);setRequest(previous=>({action:'seek',frame:value,serial:previous.serial+1}));};
  const reportFrame=value=>{setFrame(value);const match=value.match(/준비 (\d+)번/);if(match)setReviewFrame(Number(match[1]));};
  const candidate=actors?.[1].hurt?.candidate;
  return <GeneratorSectionCard title="몬스터 전투 액션 재생" open={open} onOpenChange={setOpen} summary="공격자 · 피격자 선택">
    {open&&<div className="ui-control-panel sprite-battle">
      <div className="ui-action-row ui-field-row">
        <ActorField label="공격자" value={attacker} onChange={setAttacker}/>
        <ActorField label="피격자" value={target} onChange={setTarget}/>
        <label>전투 배경<select value={backgroundId} onChange={event=>setBackgroundId(event.target.value)}><option value="mist-lake">안개 호수</option><option value="forest-clearing">숲 공터</option><option value="meadow">이슬 초원</option><option value="wind-hills">바람 구릉</option></select></label>
        <label>몬스터 기준 자세<select value={stance} onChange={event=>setStance(event.target.value)}><option value="idle">게임 대기 등록본</option><option value="ready">전투 준비 등록본</option></select></label>
        <label>확대<select value={zoom} onChange={event=>{setZoom(Number(event.target.value));play('idle');}}>
          {[0.5,1,1.5,2].map(value=><option key={value} value={value}>{value}배</option>)}
        </select></label>
      </div>
      {busy&&<p role="status">전투 시트를 불러오는 중입니다…</p>}
      {error&&<div className="ui-action-row"><span role="alert">{error}</span>
        <button type="button" onClick={()=>setRetry(value=>value+1)}>다시 불러오기</button>
      </div>}
      {actors&&!error&&<>
        {stance==='ready'&&<p>등록된 전투 준비 시트를 표시합니다. 게임 재생 연결과 앵커·전환은 별도로 확인하세요.</p>}
        <div className="ui-action-row" role="status">
          <SheetStatus label="공격" sheet={actors[0].attack} connected={attacker==='player'||activeAttack[attacker]}/>
          <SheetStatus label="피격" sheet={actors[1].hurt} connected={activeHurt.has(target)}/>
        </div>
        {candidate&&<p>피격 후보는 6 FPS로 재생됩니다. 앵커와 머리 기준을 확인하세요.</p>}
        {actors[1].candidateError&&<p role="alert">피격 후보 · {actors[1].candidateError}</p>}
        <div className="ui-option-grid" role="group" aria-label="미리보기 기준선">
          <label><input type="checkbox" checked={heightGuide} onChange={event=>setHeightGuide(event.target.checked)}/>높이 기준선 · 40 / 80 / 120 / 160 px</label>
          <label><input type="checkbox" checked={anchorGuide} onChange={event=>setAnchorGuide(event.target.checked)}/>앵커 기준선</label>
        </div>
    <BattleCanvas backgroundId={backgroundId} heightGuide={heightGuide} anchorGuide={anchorGuide} actors={actors} request={request} zoom={zoom} paused={paused} onFrame={reportFrame} onError={setError}/>
        <div className="ui-action-row" role="group" aria-label="전투 재생">
          <button type="button" disabled={!frame} onClick={()=>play('attack')}>공격 재생</button>
          <button type="button" disabled={!frame} onClick={()=>setPaused(value=>!value)}>{paused?'재생':'일시정지'}</button>
          <button type="button" disabled={!frame} onClick={()=>play('idle')}>기준 자세</button>
          <span aria-live="off">{frame?(paused?'일시정지 · ':'')+frame:'장면 준비 중…'}</span>
        </div>
        {stance==='ready'&&<label>준비 검수 프레임 <input type="range" min="1" max="8" step="1" disabled={!frame} value={reviewFrame} onChange={event=>seekReadyFrame(Number(event.target.value))}/> {reviewFrame} / 8</label>}
        <GeneratorSectionCard title="재생 시트 경로" summary={candidate?'로컬 피격 후보 포함':null}>
          <div className="ui-control-panel">
            <SheetPaths role="공격자" actor={actors[0]} action="attack"/>
            <SheetPaths role="피격자" actor={actors[1]} action="hurt"/>
          </div>
        </GeneratorSectionCard>
        <p className="sprite-source-path">이펙트는 간략하게 표시하며 피해 판정과 서버 결과는 생성하지 않습니다.</p>
      </>}
    </div>}
  </GeneratorSectionCard>;
}
