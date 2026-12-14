import React,{useEffect,useRef,useState} from 'react';
import {createBattleActorImage,renderBattleSceneFrame,placeBattleActors,createBattleActorLabel,calculateBattleActorBounds,createBattleStage,readBattleSpriteGeometry,BATTLE_PRESENTATION_DEFINITION,BATTLE_BACKGROUND_OPTIONS,CellAnimation,firstHitMarkerFrame,hitMarkerFrames,hurtMarkerOffset,createBoardActorAnimation,bindCellTexture,calculateMonsterIdleScale,resolveCharacterBodyHeight,calculateBattleActorSheetScale,ACTOR_SIZES,MONSTER_BATTLE_OPTIONS,registeredMonsterBattleSheetPath,resolveActorArtworkDirection,shouldMirrorPresentationActor,calculateBattleViewport,prepareBattlePlayback,sampleBattleCombatant,advanceBattlePlayback,hasPresentationPlaybackCompleted} from './ui/battle/vendor/battle-renderer/battle-renderer.mjs';
import StatusTag from './StatusTag.jsx';
import GeneratorSectionCard from './GeneratorSectionCard.jsx';
import {managementCommand} from './managementCommand.js';
import {DecimalStepField} from './RatioField.jsx';

const definition=BATTLE_PRESENTATION_DEFINITION;
const actorOptions=[['player','기본 캐릭터'],...MONSTER_BATTLE_OPTIONS];
const viewportOptions=[{id:'4:3',label:'4:3',width:720,height:540},{id:'16:9',label:'16:9',width:720,height:405},{id:'2:1',label:'2:1',width:720,height:360}];
const rootPath=monster=>`assets/sprites/monsters/registered/${monster}/`;
function loadImage(source){return new Promise((resolve,reject)=>{const image=new Image();image.onload=()=>resolve(image);image.onerror=()=>reject(new Error('전투 이미지 로딩에 실패했습니다.'));image.src=source;});}
const imageFromData=data=>loadImage('data:image/png;base64,'+data);
async function loadActor(id,role,stance,signal,hurtSource='registered'){
  const load=path=>managementCommand('character-animation','sheet-image',{source:'assets',path},{signal});
  if(id==='player'){
    const [fieldIdle,attack,ready]=await Promise.all([load('assets/characters/default/animations/light-leather/idle/idle-26frames-v1.png'),role==='attack'?load('assets/characters/default/animations/light-leather/longsword-slash/slash-v1.png'):null,stance==='ready'?load('assets/characters/default/animations/light-leather/longsword-ready/ready-v1.png'):null]);
    for(const sheet of [fieldIdle,attack,ready])if(sheet)sheet.runtimeDimensions={...sheet.runtimeDimensions,referenceBodyHeight:resolveCharacterBodyHeight(sheet.runtimeDimensions,sheet.animation)};
    const idle=ready?{...ready,isReady:true}:fieldIdle;
    return {id,idle,attack,hurt:null,fallbackIdle:fieldIdle};
  }
  const idlePath=rootPath(id)+(id==='ash-fox'?'idle-v2':'idle-v1')+'/sheet.png';
  const attackPath=registeredMonsterBattleSheetPath(id,'attack');
  const hurtPath=registeredMonsterBattleSheetPath(id,'hurt');
  const readyPath=registeredMonsterBattleSheetPath(id,'ready');
  if(stance==='ready'&&!readyPath)throw new Error('등록된 전투 준비 시트가 없습니다: '+id);
  const [registeredIdle,attack,ready]=await Promise.all([load(idlePath),role==='attack'&&attackPath?load(attackPath):null,stance==='ready'?load(readyPath):null]);
  const idle=ready?{...ready,isReady:true,runtimeDimensions:{...ready.runtimeDimensions,gameBodyHeight:registeredIdle.runtimeDimensions?.gameBodyHeight}}:registeredIdle;
  let hurt=null,candidateError='';
  if(role==='hurt'&&hurtSource==='candidate'){try{hurt=await managementCommand('character-animation','sheet-image',{source:'candidate',path:id},{signal});}catch(error){if(signal.aborted)throw error;candidateError=error.message;}}
  else if(role==='hurt'&&hurtPath)hurt=await load(hurtPath);
  return {id,idle,attack,hurt,candidateError,fallbackIdle:registeredIdle};
}
function BattleCanvas({actors,request,zoom,backgroundId,paused,heightGuide,anchorGuide,targetSize,viewportSize,onFrame,onError}){
  const holder=useRef(null),requestRef=useRef(request),zoomRef=useRef(zoom),pausedRef=useRef(paused),guideRef=useRef({heightGuide,anchorGuide}),callbacks=useRef({onFrame,onError});requestRef.current=request;zoomRef.current=zoom;pausedRef.current=paused;guideRef.current={heightGuide,anchorGuide};callbacks.current={onFrame,onError};
  useEffect(()=>{let disposed=false,game,sceneFailed=false;
    const reportSceneError=error=>{if(!disposed&&!sceneFailed){sceneFailed=true;callbacks.current.onError('전투 미리보기를 표시하지 못했습니다: '+(error instanceof Error?error.message:String(error)));}};
    (async()=>{
      const Phaser=await import('./ui/map/vendor/field-renderer/phaser.mjs');
      const backgroundOption=BATTLE_BACKGROUND_OPTIONS.find(option=>option.id===backgroundId);
      if(!backgroundOption)throw Error('등록된 전투 배경을 찾을 수 없습니다: '+backgroundId);
      const background=await loadImage('/management/map-assets/files/assets/backgrounds/battle/'+backgroundOption.imageId+'-v1.png');
      const impactImage=await loadImage('/management/map-assets/files/assets/sprites/effects/battle/impact-burst-v1.png');
      const entries=await Promise.all(actors.map(async actor=>{const sheets={};for(const action of ['idle','attack','hurt']){const record=actor[action];if(record)sheets[action]={...record,animation:action==='idle'&&!record.isReady?createBoardActorAnimation(record.animation):new CellAnimation(record.animation),image:await imageFromData(record.image)};}const fallbackClip=createBoardActorAnimation(actor.fallbackIdle.animation).data.clips.find(clip=>clip.action==='idle');if(!fallbackClip)throw Error('대기 애니메이션이 없습니다: '+actor.id);return {...actor,sheets,fallbackDurations:fallbackClip.frames.map(frame=>frame.durationMs)};}));
      if(disposed)return;
      const attackClip=entries[0].sheets.attack?.animation.data.clips[0];
      const durations=attackClip?.frames.map(frame=>frame.durationMs)||entries[0].fallbackDurations;
      const hurtAnimation=entries[1].sheets.hurt?.animation,hurtClip=hurtAnimation?.data.clips[0],hurtDuration=hurtClip?hurtClip.frames.reduce((sum,frame)=>sum+frame.durationMs,0)-hurtMarkerOffset(hurtAnimation.data,hurtClip.clipId):0;
      const contactFrameIndex=attackClip?firstHitMarkerFrame(entries[0].sheets.attack.animation.data,attackClip.clipId):undefined;
      const contactFrameIndices=attackClip?hitMarkerFrames(entries[0].sheets.attack.animation.data,attackClip.clipId):[];
      const result=contactFrameIndices.length>1?{presentationHits:contactFrameIndices.map(()=>({outcome:'hit'}))}:{};
      const plan=prepareBattlePlayback({frameDurations:durations,hasAttackClip:!!attackClip,playerSlash:entries[0].id==='player',contactFrameIndex,contactFrameIndices,result,layoutDuration:definition.layoutDurationMs,recoveryDuration:definition.recoveryDurationMs,effectDuration:definition.effectDurationMs,hurtDuration});
      const hitTime=plan.hitTimes[0],lastHitTime=plan.lastHitTime,attackDuration=plan.clipDuration,total=plan.totalDuration;
      let renders=[],serial=-1,startedAt=0,playing=false,lastFrame='',impact,shadows,guides,guideLabels=[],guideScale=1,playbackTime=0,lastTick=null,previousClip=-1,reaction={lastHitTime:null,lastObserved:null,initial:0,peak:0};
      const sizes=entries.map((actor,index)=>actor.id==='player'?1:index===1&&targetSize!=='registered'?ACTOR_SIZES[targetSize].scale:(actor.sheets.idle.runtimeDimensions?.gameBodyHeight||80)/80);
      const {width:viewportWidth,height:viewportHeight}=viewportSize;
      const viewport=calculateBattleViewport(viewportWidth,viewportHeight,Math.max(...sizes),definition.heightViewportRatio,definition.groundViewportRatio);
      const ground=viewport.ground, baseHeight=viewport.baseHeight;
      const labelFor=id=>actorOptions.find(option=>option[0]===id)?.[1]||id;
      game=new Phaser.Game({type:Phaser.AUTO,parent:holder.current,width:viewportWidth,height:viewportHeight,backgroundColor:'#07131b',audio:{noAudio:true},scale:{mode:Phaser.Scale.FIT,autoCenter:Phaser.Scale.CENTER_BOTH},scene:{
        create(){try{
          this.textures.addImage('background',background);
          this.textures.addImage('battle-impact',impactImage);
          const stage=createBattleStage(this,{backgroundKey:'background',effectKey:'battle-impact',origin:{x:0,y:0},width:viewportWidth,height:viewportHeight,backgroundHeight:viewport.backgroundHeight,depth:0});
          entries.forEach((actor,index)=>Object.entries(actor.sheets).forEach(([action,sheet])=>{const key=`actor-${index}-${action}`;sheet.key=key;this.textures.addImage(key,sheet.image);bindCellTexture(this,key,sheet.animation);}));
          const leftIndex=entries[1].id==='player'&&entries[0].id!=='player'?1:0;
          const heights=sizes.map(size=>baseHeight*size*zoomRef.current);
          const scales=entries.map((actor,index)=>actor.id==='player'?heights[index]/actor.sheets.idle.runtimeDimensions.referenceBodyHeight:calculateMonsterIdleScale(heights[index],actor.sheets.idle.animation.data.frames[0].rect.height));
          guideScale=baseHeight/80;
          shadows=stage.shadows;
          renders=entries.map((actor,index)=>{const image=createBattleActorImage(this,0,ground,`actor-${index}-idle`,{depth:2,scale:scales[index],mirror:shouldMirrorPresentationActor(resolveActorArtworkDirection(actor.id==='player'?'human':actor.id),index===leftIndex),outline:actor.id==='player'});const name=actor.id==='player'?null:createBattleActorLabel(this,{x:0,ground,baseHeight,text:labelFor(actor.id),side:index===leftIndex?'ally':'enemy',zoom:1,depth:4});actor.frameGeometry=readBattleSpriteGeometry(actor.sheets.idle.image,actor.sheets.idle.animation);actor.hitGeometry=actor.sheets.hurt?new Map([...actor.frameGeometry,...readBattleSpriteGeometry(actor.sheets.hurt.image,actor.sheets.hurt.animation)]):actor.frameGeometry;return {actor,image,name,mirror:image.flipX};});
          const layout=placeBattleActors({width:viewportWidth,originX:0,ground,baseHeight,contactBodyGapRatio:definition.contactBodyGapRatio,initialGapViewportRatio:definition.initialGapViewportRatio,actors:renders.map((render,index)=>({image:render.image,label:render.name,geometries:render.actor.frameGeometry.values(),side:index===leftIndex?'ally':'enemy',height:heights[index]}))});
          renders.forEach((render,index)=>Object.assign(render,{baseX:layout.actors[index].x,height:layout.actors[index].height,scale:layout.actors[index].scale,approach:layout.approachDistance}));
          impact=stage.effect;
          guides=this.add.graphics().setDepth(5);
          guideLabels=[40,80,120,160].map(value=>this.add.text(5,0,value+' px',{fontSize:'12px',color:'#ffffff',backgroundColor:'#102d33'}).setDepth(5));
        }catch(error){reportSceneError(error);}
        },
        update(now){if(sceneFailed)return;try{if(!renders.length)return;if(lastTick!==null&&!pausedRef.current)playbackTime+=Math.max(0,now-lastTick);lastTick=now;
          if(serial!==requestRef.current.serial){serial=requestRef.current.serial;playing=requestRef.current.action==='attack';if(requestRef.current.action==='seek'){const clip=entries[1].sheets.idle.animation.data.clips[0];playbackTime=clip.frames.slice(0,requestRef.current.frame-1).reduce((sum,frame)=>sum+frame.durationMs,0);}startedAt=playbackTime;previousClip=-1;reaction={lastHitTime:null,lastObserved:null,initial:0,peak:0};}
          const next=advanceBattlePlayback({active:playing,elapsed:playing?playbackTime-startedAt:0,layoutDuration:definition.layoutDurationMs,attackStart:plan.attackStart,clipDuration:attackDuration,markers:plan.hitMarkers,previousClip,reaction,riseMs:definition.reactionRiseMs,recoveryMs:definition.recoveryDurationMs,hitRatio:definition.hitBodyRatio,guardRatio:definition.guardBodyRatio,missRatio:definition.missBodyRatio});
          const clock=next.clock,elapsed=clock.clipElapsed;
          previousClip=clock.previousClip;
          reaction=next.reaction;
          const reactionElapsed=reaction.reactionElapsed;
          if(playing&&hasPresentationPlaybackCompleted(playbackTime-startedAt,total,reactionElapsed,definition.recoveryDurationMs,definition.effectDurationMs,hurtDuration))playing=false;
          const direction=Math.sign(renders[1].baseX-renders[0].baseX);
          guides.clear();
          guideLabels.forEach((label,i)=>{const y=ground-[40,80,120,160][i]*guideScale;label.setVisible(guideRef.current.heightGuide && y>=0 && y<viewportHeight).setY(Math.max(0,y-14));if(guideRef.current.heightGuide && y>=0){guides.lineStyle(1,0x64e8d1,0.85).lineBetween(0,y,viewportWidth,y);}});
          const renderActors=renders.map((render,index)=>{
            const {x:position,playback}=sampleBattleCombatant({active:playing,position:{baseX:render.baseX,direction,actorIndex:index,elapsed,firstHitTime:hitTime,lastHitTime,reactionElapsed,reactionInitial:reaction.initial,reactionPeak:reaction.peak,bodyHeight:render.height,approachDistance:render.approach,preparationRatio:definition.preparationBodyRatio,attackRatio:definition.attackBodyRatio,reactionRiseMs:definition.reactionRiseMs,recoveryMs:definition.recoveryDurationMs,melee:true},playback:{isAttacker:index===0,isTarget:playing&&index===1,attackActive:playing&&clock.attackActive,clipElapsed:playing?elapsed:playbackTime,attackElapsed:clock.attackElapsed,reactionElapsed:playing?reactionElapsed:Infinity,hurtDuration,outcome:'hit'}});
            if(guideRef.current.anchorGuide){guides.lineStyle(1,0xff6767,0.95).lineBetween(render.baseX,0,render.baseX,viewportHeight).lineBetween(position-10,ground,position+10,ground).strokeCircle(position,ground,5);}
            if(guideRef.current.anchorGuide){const bounds=calculateBattleActorBounds(render.actor.frameGeometry.values(),render.mirror,render.scale,index===0?'ally':'enemy');const edge=index===0?(direction>0?bounds.maximumOffsetX:bounds.minimumOffsetX):(direction>0?bounds.minimumOffsetX:bounds.maximumOffsetX);guides.lineStyle(1,0xffd36a,0.95).lineBetween(position+edge,0,position+edge,viewportHeight);}
            return {image:render.image,label:render.name,shadows,sheets:render.actor.sheets,playback,x:position,y:ground,bodyHeight:render.height,mirror:render.mirror,style:({action,sheet})=>({scale:calculateBattleActorSheetScale({actorKind:render.actor.id,action,version:sheet.animation.data.version,bodyHeight:render.height,baseScale:render.scale,playerAttackBodyHeight:sheet.runtimeDimensions?.referenceBodyHeight}),shadow:sheet.runtimeDimensions?.battleShadow??{width:0.48,height:0.1,opacity:0.45}})};
          });
          const rendered=renderBattleSceneFrame({actors:renderActors,targetGeometry:renders[1].actor.hitGeometry,effect:impact,effectState:{visible:playing&&reactionElapsed<definition.effectDurationMs,elapsed:reactionElapsed,duration:definition.effectDurationMs,healing:false,referenceHeight:baseHeight*zoomRef.current}});
          const labels=rendered.actors.map(({action,sheet,frame},index)=>{
            const number=sheet.animation.data.clips[0].frames.findIndex(item=>item.frameId===frame.frameId)+1;
            return action==='idle'?(sheet.isReady?'준비 '+number+'번':'대기'):(index===0?'공격':'피격')+' '+number+'번';
          });
          const text='공격자 '+labels[0]+' · 피격자 '+labels[1];
          if(text!==lastFrame){lastFrame=text;const target=rendered.actors[1];const targetFrame=target.action==='idle'&&target.sheet.isReady?target.sheet.animation.data.clips[0].frames.findIndex(item=>item.frameId===target.frame.frameId)+1:null;callbacks.current.onFrame(text,targetFrame);}
        }catch(error){reportSceneError(error);}
        }} });
    })().catch(error=>{if(!disposed)callbacks.current.onError(error.message);});return()=>{disposed=true;game?.destroy(true);};
  },[actors,zoom,backgroundId,targetSize,viewportSize]);
  return <div ref={holder} className="sprite-battle-canvas" style={{aspectRatio:`${viewportSize.width} / ${viewportSize.height}`}} role="img" aria-label="전투 액션 미리보기"/>;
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
  const [targetSize,setTargetSize]=useState('registered');
  const [reviewFrame,setReviewFrame]=useState(1);
  const [stance,setStance]=useState('ready');
  const [hurtSource,setHurtSource]=useState('registered');
  const [backgroundId,setBackgroundId]=useState('mist-lake');
  const [viewportId,setViewportId]=useState('4:3');
  const [customViewport,setCustomViewport]=useState({width:720,height:360});
  const [viewportDraft,setViewportDraft]=useState({width:'720',height:'360'});
  const [retry,setRetry]=useState(0);
  useEffect(()=>{if(!open)return;const controller=new AbortController();setBusy(true);setActors(null);setError('');setFrame('');setReviewFrame(1);setPaused(true);setRequest(previous=>({action:'idle',serial:previous.serial+1}));
    Promise.all([loadActor(attacker,'attack',stance,controller.signal),loadActor(target,'hurt',stance,controller.signal,target==='player'?'registered':hurtSource)]).then(result=>{if(!controller.signal.aborted){setActors(result);setBusy(false);}}).catch(problem=>{if(!controller.signal.aborted){setError(problem.message==='Failed to fetch'?'전투 시트를 불러오지 못했습니다. 연결을 확인하고 다시 시도하세요.':problem.message);setBusy(false);}});return()=>controller.abort();
  },[attacker,target,stance,hurtSource,open,retry]);
  const play=action=>{setPaused(false);setRequest(previous=>({action,serial:previous.serial+1}));};
  const seekReadyFrame=value=>{setReviewFrame(value);setPaused(true);setRequest(previous=>({action:'seek',frame:value,serial:previous.serial+1}));};
  const reportFrame=(value,targetFrame)=>{setFrame(value);if(targetFrame!==null)setReviewFrame(targetFrame);};
  const candidate=actors?.[1].hurt?.candidate;
  const customViewportValid=Object.values(viewportDraft).every(value=>/^\d+$/.test(value)&&Number(value)>=120&&Number(value)<=3840);
  const readyFrameCount=actors?.[1].idle.isReady?actors[1].idle.animation.clips[0].frames.length:0;
  return <GeneratorSectionCard title="몬스터 전투 액션 재생" open={open} onOpenChange={setOpen} summary="공격자 · 피격자 선택">
    {open&&<div className="ui-control-panel sprite-battle">
      <div className="ui-action-row ui-field-row">
        <ActorField label="공격자" value={attacker} onChange={setAttacker}/>
        <ActorField label="피격자" value={target} onChange={setTarget}/>
        <label>피격자 체급<select value={target==='player'?'registered':targetSize} disabled={target==='player'} onChange={event=>setTargetSize(event.target.value)}><option value="registered">시트 등록 기준</option>{Object.entries(ACTOR_SIZES).map(([id,size])=><option key={id} value={id}>{size.label} · {size.scale*80}px</option>)}</select></label>
        <label>피격 시트<select value={target==='player'?'registered':hurtSource} disabled={target==='player'} onChange={event=>setHurtSource(event.target.value)}><option value="registered">게임 등록본</option><option value="candidate">로컬 검수 후보</option></select></label>
        <label>전투 배경<select value={backgroundId} onChange={event=>setBackgroundId(event.target.value)}>{BATTLE_BACKGROUND_OPTIONS.map(option=><option key={option.id} value={option.id}>{option.label}{option.imageId==='forest-clearing'&&option.id!=='grove'?' · 기본 배경':''}</option>)}</select></label>
        <label>전투 화면 비율<select value={viewportId} onChange={event=>setViewportId(event.target.value)}>{viewportOptions.map(option=><option key={option.id} value={option.id}>{option.label}</option>)}<option value="custom">직접 입력</option></select></label>
        <label>전투자 기준 자세<select value={stance} onChange={event=>setStance(event.target.value)}><option value="idle">필드 대기 비교용</option><option value="ready">전투 준비 등록본</option></select></label>
        <label>확대<select value={zoom} onChange={event=>{setZoom(Number(event.target.value));play('idle');}}>
          {[0.5,1,1.5,2].map(value=><option key={value} value={value}>{value}배</option>)}
        </select></label>
      </div>
      {viewportId==='custom'&&<div className="ui-action-row ui-field-row" role="group" aria-label="전투 화면 크기">
        <DecimalStepField label="화면 너비" value={viewportDraft.width} onChange={value=>setViewportDraft(previous=>({...previous,width:value}))} min={120} max={3840} increment={1} inputStep={1} unit="px"/>
        <DecimalStepField label="화면 높이" value={viewportDraft.height} onChange={value=>setViewportDraft(previous=>({...previous,height:value}))} min={120} max={3840} increment={1} inputStep={1} unit="px"/>
        <button type="button" disabled={!customViewportValid} onClick={()=>setCustomViewport({width:Number(viewportDraft.width),height:Number(viewportDraft.height)})}>화면 크기 적용</button>
      </div>}
      {busy&&<p role="status">전투 시트를 불러오는 중입니다…</p>}
      {error&&<div className="ui-action-row"><span role="alert">{error}</span>
        <button type="button" onClick={()=>setRetry(value=>value+1)}>다시 불러오기</button>
      </div>}
      {actors&&!error&&<>
        {stance==='ready'&&<p>전투자는 공격·피격 전후에 전투 준비 자세를 표시합니다.</p>}
        <div className="ui-action-row" role="status">
          <SheetStatus label="공격" sheet={actors[0].attack} connected={attacker==='player'||!!registeredMonsterBattleSheetPath(attacker,'attack')}/>
          <SheetStatus label="피격" sheet={actors[1].hurt} connected={!!registeredMonsterBattleSheetPath(target,'hurt')}/>
        </div>
        {candidate&&<p>피격 후보는 6 FPS로 재생됩니다. 앵커와 머리 기준을 확인하세요.</p>}
        {actors[1].candidateError&&<p role="alert">피격 후보 · {actors[1].candidateError}</p>}
        <div className="ui-option-grid" role="group" aria-label="미리보기 기준선">
          <label><input type="checkbox" checked={heightGuide} onChange={event=>setHeightGuide(event.target.checked)}/>높이 기준선 · 40 / 80 / 120 / 160 px</label>
          <label><input type="checkbox" checked={anchorGuide} onChange={event=>setAnchorGuide(event.target.checked)}/>앵커·거리 기준선</label>
          {anchorGuide&&<small>빨간 선은 앵커, 노란 선은 준비 자세의 불투명 몸체에서 상대를 향한 X 경계입니다. 공격 접근 거리는 두 노란 선을 기준으로 계산합니다.</small>}
        </div>
    <BattleCanvas backgroundId={backgroundId} heightGuide={heightGuide} anchorGuide={anchorGuide} actors={actors} request={request} zoom={zoom} paused={paused} targetSize={target==='player'?'registered':targetSize} viewportSize={viewportId==='custom'?customViewport:viewportOptions.find(option=>option.id===viewportId)} onFrame={reportFrame} onError={setError}/>
        <div className="ui-action-row" role="group" aria-label="전투 재생">
          <button type="button" disabled={!frame} onClick={()=>play('attack')}>공격 재생</button>
          <button type="button" disabled={!frame} onClick={()=>setPaused(value=>!value)}>{paused?'재생':'일시정지'}</button>
          <button type="button" disabled={!frame} onClick={()=>play('idle')}>기준 자세</button>
          <span aria-live="off">{frame?(paused?'일시정지 · ':'')+frame:'장면 준비 중…'}</span>
        </div>
        {stance==='ready'&&readyFrameCount>0&&<label>준비 검수 프레임 <input type="range" min="1" max={readyFrameCount} step="1" disabled={!frame} value={reviewFrame} onChange={event=>seekReadyFrame(Number(event.target.value))}/> {reviewFrame} / {readyFrameCount}</label>}
        <GeneratorSectionCard title="재생 시트 경로" summary={candidate?'로컬 피격 후보 포함':null}>
          <div className="ui-control-panel">
            <SheetPaths role="공격자" actor={actors[0]} action="attack"/>
            <SheetPaths role="피격자" actor={actors[1]} action="hurt"/>
          </div>
        </GeneratorSectionCard>
        <p className="sprite-source-path">명중 이펙트는 게임과 같은 방식으로 표시합니다. 피해 판정과 서버 결과는 생성하지 않습니다.</p>
      </>}
    </div>}
  </GeneratorSectionCard>;
}
