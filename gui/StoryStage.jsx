import { storyBinding, storyFacing, storyInput, storyMode, storyMusicAction, storyOp, storyPlayerMode, storyStageGroup, storyStatus, storyTrigger } from './storyIds.mjs';
import {managementRequestPaths} from './managementPaths.mjs';
import {battleReturnAnchor,bindStoryContact,placeStoryActor,moveStoryReference,storyStepAnchor} from "./storyMapViews.mjs";
import React,{useEffect,useRef,useState} from "react";

async function loadDirector(steps,cast){
  const catalog=await (await fetch(managementRequestPaths.managerSourceJson)).json();
  const page=catalog.pages.find(item=>item.path.endsWith("/battlefield-preview.html"));
  const requestedBundleDigest=new URLSearchParams(location.search).get("storyBundle");
  if(requestedBundleDigest!==null&&!/^[a-f0-9]{16}$/.test(requestedBundleDigest))
    throw Error("storyBundle은 검수 manifest의 SHA-256 앞 16자리여야 합니다.");
  const base=requestedBundleDigest
    ? new URL("/ui-"+requestedBundleDigest+"/",location.origin)
    : new URL("../",new URL(page.path,location.origin));
  if(base.origin!==location.origin||!/^\/ui-[a-f0-9]{16}\/$/.test(base.pathname))throw Error("검수 번들 경로 오류");
  const bundleManifestResponse=await fetch(new URL("manifest.json",base));
  if(!bundleManifestResponse.ok)throw Error("요청한 검수 빌드가 없습니다. storyBundle 값을 확인하세요.");
  const bundleManifestBytes=await bundleManifestResponse.arrayBuffer();
  const bundleManifestHash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bundleManifestBytes)),
    byte=>byte.toString(16).padStart(2,"0")).join("").slice(0,16);
  if(base.pathname!=="/ui-"+bundleManifestHash+"/")throw Error("검수 빌드 주소와 manifest 해시가 다릅니다.");
  const manifest=JSON.parse(new TextDecoder().decode(bundleManifestBytes));
  const path="assets/story-director.js";
  if(!manifest.files.some(file=>file.path===path&&/^[a-f0-9]{64}$/.test(file.sha256)))throw Error("스토리 플레이어 번들을 갱신하세요.");
  const actors=manifest.files.find(file=>/^assets\/story-actors-[\w-]+\.js$/.test(file.path)&&/^[a-f0-9]{64}$/.test(file.sha256));
  if(!actors)throw Error("필드 배우 모듈을 갱신하세요.");
  const [director,module]=await Promise.all([import(new URL(path,base).href),import(new URL(actors.path,base).href)]);
  const names=steps.flatMap(step=>step.children??[step]).filter(step=>step.op===storyOp.appear).map(step=>step.actor);
  if(!module.storyActorClips||!director.storyEffects)throw Error("스토리 플레이어와 배우 번들을 갱신하세요.");
  return {...director,bundleManifestHash,storyActorNames:module.storyActorNames??Object.keys(module.storyActorClips).filter(name=>/[가-힣]/.test(name)),storyActorClips:module.storyActorClips,drawActor:await module.loadStoryActors([...names,...Object.keys(cast??{})])};
}

const STORY_MAP_MODULE="/isloon-map-review/block-map-review.js?story";
const STORY_CELL_EVENT="story-cell";
const STORY_MAP_PARAMETER="map";

// 지도 교체·재시도 시 이전 렌더러와 대기 중인 요청을 함께 종료한다.
export function StoryField({mapId=new URLSearchParams(location.search).get(STORY_MAP_PARAMETER),onReady,onError,onPick}){
  const root=useRef(null),canvas=useRef(null);
  const [failure,setFailure]=useState("");
  useEffect(()=>{
    const controller=new AbortController();
    const {signal}=controller;
    const host=root.current;
    async function load(){
      try{
        const renderer=await import(new URL(STORY_MAP_MODULE,location.origin).href);
        const field=await renderer.mountStoryField(host,mapId,signal);
        if(!signal.aborted)onReady?.(field);
      }catch(error){
        if(signal.aborted)return;
        setFailure(error.message);
        onError?.(error.message);
        controller.abort();
      }
    }
    load();
    return ()=>controller.abort();
  },[mapId,onReady,onError]);
  useEffect(()=>{
    const element=canvas.current;
    const pick=event=>onPick?.(event.detail);
    element.addEventListener(STORY_CELL_EVENT,pick);
    return ()=>element.removeEventListener(STORY_CELL_EVENT,pick);
  },[onPick]);
  return <div className="story-field-view" ref={root}>
    <canvas id="map" data-story-stage="true" aria-label="스토리 필드" ref={canvas} width="768" height="576" tabIndex={0}/>
    <div className="story-field-status">
      <span id="map-title"/> · <span id="zoom-level"/> · <span id="status"/>
      {failure&&!onError&&<span role="alert">{failure}</span>}
    </div>
  </div>;
}

export function StoryStage({mode,result,history,busy,apply,advance,blocked,requestRoute,audit}){
  const {stage,view}=result;
  const clock=useRef(0),audio=useRef(null);
  const tracks=useRef(new Map()),music=useRef(null),effects=useRef(new Set());
  const [playerMode,setPlayerMode]=useState(storyPlayerMode.auto);
  const [showMarkers,setShowMarkers]=useState(true);
  const stepsById=new Map(result.steps.map(item=>[item.id,item]));
  const at=storyStepAnchor(stepsById.get(result.cursor))??[...history].reverse().map(input=>{
    const step=stepsById.get(input.step);
    const returnAnchor = battleReturnAnchor(step, input);
    if (returnAnchor) return returnAnchor;
    return step?.op===storyOp.arrive&&input.event===storyInput.approved?step.region:step?.at;
  }).find(Boolean)??result.header.entryRegion;
  const playerKey=playerMode===storyPlayerMode.auto?at:playerMode;
  const playerCell=playerKey?stage.anchors[playerKey]:null;
  const [storyCaption,setStoryCaption]=useState("");
  const [storyPictures,setStoryPictures]=useState([]);
  const [actorInfo,setActorInfo]=useState("");
  const [trackNames,setTrackNames]=useState([]);
  function stopAudio(){
    music.current?.pause();
    effects.current.forEach(track=>track.pause());
    effects.current.clear();
  }
  function syncMusic(name){
    if(result.musicTracks?.includes(name)&&!tracks.current.has(name)){
      const registeredTrack=new Audio("/management/assistant/story-music/"+encodeURIComponent(name));
      registeredTrack.volume=.5;
      tracks.current.set(name,registeredTrack);
    }
    const track=tracks.current.get(name);
    if(track!==music.current){
      music.current?.pause();
      music.current=track;
      if(track){track.currentTime=0;track.loop=true;}
    }
    if(name&&!track)setHint(name+" 배경음 파일을 선택하세요.");
    if(track?.paused)track.play().catch(()=>setHint("배경음 파일과 재생 권한을 확인하세요."));
  }
  function bindAudio(files){
    stopAudio();
    for(const file of files){
      const name=file.name.replace(/\.[^.]+$/,"");
      if(result.musicTracks?.includes(name))continue;
      const old=tracks.current.get(name);
      if(old)URL.revokeObjectURL(old.src);
      tracks.current.set(name,new Audio(URL.createObjectURL(file)));
    }
    setHint("");setTrackNames([...tracks.current.keys()]);
  }
  const [field,setField]=useState(null),[loaded,setLoaded]=useState(null);
  // 같은 지도에서 장면을 교체한 첫 렌더에도 이전 배우 목록을 사용하지 않는다.
  const castKey=JSON.stringify([result.digest,stage.cast]);
  const director=loaded?.key===castKey?loaded.value:null;
  const [mapRevision,setMapRevision]=useState(0),[mapProblem,setMapProblem]=useState("");
  useEffect(()=>{
    setPlayerMode(storyPlayerMode.auto);setContactStepId("");setTarget("");setFrom("");setTo("");setHint("");
    setPlaying(false);setProblem("");stopAudio();
    tracks.current.forEach(track=>URL.revokeObjectURL(track.src));tracks.current.clear();
    music.current=null;setTrackNames([]);
    field?.fit();
  },[result.header.sceneId]);
  const missingAssets=new Set(result.audit?.assetIssues??[]);
  if(director){
    const registered=name=>Object.hasOwn(director.storyActorClips,name);
    for(const actor of Object.keys(stage.cast??{})){
      if(!registered(actor))missingAssets.add("초기 배우 미등록 "+actor);
    }
    for(const step of result.steps)for(const item of step.children??[step]){
      if((item.op===storyOp.sound&&!Object.hasOwn(director.storyEffects,item.asset))||
        (item.op===storyOp.music&&item.action===storyMusicAction.play&&!result.musicTracks?.includes(item.asset)))
        missingAssets.add(item.id+" · 게임 음원 미등록 "+item.asset+(trackNames.includes(item.asset)?" (검수 전용)":""));
      if(item.op===storyOp.appear&&!registered(item.actor))missingAssets.add(item.id+" · 배우 미등록 "+item.actor);
      if(item.op===storyOp.motion&&(!registered(item.actor)||!director.storyActorClips[item.actor].includes(item.clip)))
        missingAssets.add(item.id+" · 모션 미등록 "+item.actor+" / "+item.clip);
    }
  }
  const [from,setFrom]=useState(""),[to,setTo]=useState("");
  const [target,setTarget]=useState(""),[problem,setProblem]=useState(""),[hint,setHint]=useState("");
  const [playing,setPlaying]=useState(false),[elapsed,setElapsed]=useState(0);
  const [actorDirection,setActorDirection]=useState(storyFacing.right);
  const [group,key]=target.split(":");
  const contactSteps=stage.facilities?.length?result.steps.filter(step=>step.op===storyOp.interact&&stage.references?.[step.at]?.[0]===storyBinding.positions):[];
  const [contactStepId,setContactStepId]=useState("");
  const contactStep=contactSteps.find(item=>item.id===contactStepId)??contactSteps[0];
  const currentContact=result.field?.bindings?.contacts?.[contactStep?.id];
  const selectedFacility=stage.facilities?.find(item=>item.facilityId===currentContact?.facilityId);
  function updateContact(facility,npcId){
    try{
      if(facility)field.check([facility.entrance.column,facility.entrance.row]);
      apply({field:bindStoryContact(result.field,stage,contactStep,facility,npcId)},true);
      setTarget(storyStageGroup.anchors+":"+contactStep.at);setHint("");
    }catch(error){setHint(error.message);}
  }
  const route=group===storyStageGroup.paths?stage.paths[key]:null;
  const length=director?.duration(view)||500;
  useEffect(()=>()=>{stopAudio();tracks.current.forEach(track=>URL.revokeObjectURL(track.src));audio.current?.close();},[]);
  useEffect(()=>{
    let active=true;
    setLoaded(null);
    loadDirector(result.steps,stage.cast).then(value=>{if(active)setLoaded({key:castKey,value});}).catch(error=>{if(active)setProblem(error.message);});
    return ()=>{active=false;};
  },[castKey]);
  function sampleStoryDirection(){
    return director.prepareDirection(result,history,field);
  }
  function place(value){
    setHint("");
    if(stage.references){
      if(group===storyStageGroup.actors){
        apply({field:placeStoryActor(result.field,stage,key,actorDirection,value,result.steps)},true);
        setTarget("");return;
      }
      if(group===storyStageGroup.paths){
        const updatedStoryField=structuredClone(result.field);
        updatedStoryField.bindings.stages[stage.mapId].paths[key]=value;
        apply({field:updatedStoryField},true);
        return;
      }
      apply({field:moveStoryReference(result.field,stage,key,value)},true);
      return;
    }
    const updatedStage={...stage,[group]:{...stage[group],[key]:value}};
    const oldCell=stage.anchors[key];
    if(group===storyStageGroup.anchors&&value&&oldCell&&result.field){
      const fieldData=structuredClone(result.field);
      for(const region of Object.values(fieldData.bindings.regions??{})){
        if(region.position!==key)continue;
        for(const cell of region.cells??[]){
          cell.column+=value[0]-oldCell[0];cell.row+=value[1]-oldCell[1];
          field.check([cell.column,cell.row]);
        }
      }
      apply({stage:updatedStage,field:fieldData});return;
    }
    apply({stage:updatedStage});
  }
  function placeStoryCell(cellCoordinate) {
    if(mode!==storyMode.edit||!target||!field||busy||playing)return;
    try {
      if(!cellCoordinate.every(coordinateValue=>Number.isSafeInteger(coordinateValue)&&coordinateValue>=0)){
        throw new Error("열과 행은 0 이상의 정수로 입력하세요.");
      }
      field.check(cellCoordinate,route?.at(-1));
      if(stage.references?.[key]?.[2]===storyBinding.position){
        const regionBindingData=result.field.bindings.regions[stage.references[key][1]];
        for(const currentRegionCell of regionBindingData.cells??[]){
          field.check([currentRegionCell.column+cellCoordinate[0]-regionBindingData.position.column,
            currentRegionCell.row+cellCoordinate[1]-regionBindingData.position.row]);
        }
      }
      place(route?[...route,cellCoordinate]:cellCoordinate);
    } catch(error){setHint(error.message);}
  }
  const reviewing=mode===storyMode.review;
  useEffect(()=>{
    if(reviewing)return;
    clock.current=0;setElapsed(0);setPlaying(false);
    if(!field||!director)return;
    field.begin();
    try{
      const sample=sampleStoryDirection();
      const state=sample(0);
      draw(state,0);setProblem("");
      if(!state.music||music.current)syncMusic(state.music);
    }catch(error){
      setProblem(error.message);
      try{
        const previous=director.prepareDirection({...result,view:{status:storyStatus.COMPLETED}},history,field)(0);
        draw(previous,0);
      }catch{draw({actors:[],fade:0},0);}
    }
  },[field,director,result,playerMode,target,showMarkers,reviewing]);
  const unavailable=!field||!director||!!problem||!!mapProblem;
  useEffect(()=>blocked(unavailable||playing),[unavailable,playing,result]);
  function draw(state,time){
    const actors=playerCell?[...state.actors,{name:"주인공",cell:playerCell}]:state.actors;
    const labels=new Map();
    for(const [name,cell] of Object.entries(stage.anchors)){
      if(!cell)continue;
      const entry=labels.get(cell.join());
      if(entry)entry.extra++;
      else labels.set(cell.join(),{name,cell,extra:0});
    }
    const markers=showMarkers?Object.fromEntries([...labels.values()].map(({name,cell,extra})=>
      [extra?name+" +"+extra:name,cell])):{};
    field.draw({...state,actors,drawActor:director.drawActor,markers:{...markers,...Object.fromEntries((route||[]).map((cell,i)=>[i+1,cell]))}});
    setStoryCaption(state.caption??"");
    setStoryPictures(state.pictures??[]);
    setActorInfo(state.actors.map(actor=>[actor.name,actor.clip,actor.expression].filter(Boolean).join(" · ")).join(" / "));
    clock.current=time;setElapsed(Math.floor(time));
  }
  useEffect(()=>{
    if(mode===storyMode.review){stopAudio();setPlaying(false);return;}
    if(!playing||busy||unavailable)return;
    const sample=sampleStoryDirection();
    return director.playDirection(sample,{elapsed:clock.current,length,draw,audio:(name,sounds)=>{
      syncMusic(name);
      for(const sound of sounds){
        if(!Object.hasOwn(director.storyEffects,sound)&&tracks.current.has(sound)){
          const effect=tracks.current.get(sound).cloneNode();
          effect.loop=false;effects.current.add(effect);
          effect.onended=()=>effects.current.delete(effect);
          effect.play().catch(()=>setHint(sound+" 재생 실패"));
          continue;
        }
        if(!director.playStoryEffect(audio.current,sound))setHint(sound+" 게임 음원 미등록");
      }
    },done:()=>{setPlaying(false);advance();}});
  },[playing,busy,result,unavailable,mode]);
  return <section className="story-stage">
    <h2>필드 검수 · {stage.mapId}</h2>
    {stage.references&&<p>선택한 지점만 바뀝니다. 영역 중심을 옮기면 영역의 모든 칸이 함께 이동합니다.</p>}
    {director&&<small>스토리 플레이어 · {director.bundleManifestHash}{!director.confirmedDirection&&" · 구버전 검수본, 게임과 대조하려면 최신 빌드를 선택하세요."}</small>}
    <div className="story-toolbar">
      {mode===storyMode.edit&&<>
      <select aria-label="배치 대상" value={target} disabled={busy||playing} onChange={e=>{setTarget(e.target.value);setHint("");}}>
        <option value="">배치 대상 선택</option>
        {stage.references&&<optgroup label="배우 추가·이동">
          {director?.storyActorNames.map(name=><option key={name} value={storyStageGroup.actors+":"+name}>{name} · 필드에서 위치 지정</option>)}
        </optgroup>}
        {[storyStageGroup.anchors,storyStageGroup.paths].map(type=><optgroup key={type} label={type===storyStageGroup.anchors?"지점":"이동 경로"}>
          {Object.entries(stage[type]).map(([name,value])=><option key={name} value={type+":"+name}>{stage.references?.[name]?.join(" / ")??name} · {type===storyStageGroup.anchors?value?.join(", ")||"미배치":value.length+"칸"}</option>)}
        </optgroup>)}
      </select>
      {group===storyStageGroup.actors&&<label>바라보는 방향<select value={actorDirection} onChange={event=>setActorDirection(event.target.value)}>
        <option value={storyFacing.left}>왼쪽</option><option value={storyFacing.right}>오른쪽</option>
      </select></label>}
      <button disabled={busy||playing||!target||!!stage.references&&!route} onClick={()=>place(route?route.slice(0,-1):null)}>{route?"끝 셀 제거":"지점 해제"}</button>
      </>}
      <label><input type="checkbox" checked={showMarkers} disabled={busy||playing} onChange={e=>setShowMarkers(e.target.checked)}/> 지점 이름</label>
      <label>주인공 위치 <select aria-label="주인공 위치" value={playerMode} disabled={busy||playing} onChange={event=>setPlayerMode(event.target.value)}>
        <option value={storyPlayerMode.auto}>확인한 위치 자동 표시{at?" · "+at:""}</option>
        <option value="">숨김</option>
        {Object.entries(stage.anchors).filter(([,cell])=>cell).map(([name])=><option key={name} value={name}>{name}</option>)}
      </select></label>
      <button disabled={!field||playing} onClick={()=>field.fit()}>전체 보기</button>
      <button disabled={playing||busy} onClick={()=>{
        setField(null);setMapProblem("");setMapRevision(value=>value+1);
      }}>지도 다시 불러오기</button>
      <button disabled={busy||playing} onClick={audit}>필드 사전검사</button>
      <button disabled={busy||unavailable||view.status!==storyStatus.WAIT_ANIMATION} onClick={()=>{
        if(playing)stopAudio();else{audio.current??=new AudioContext();audio.current.resume();}setPlaying(!playing);
      }}>{playing?"일시정지":elapsed?"이어서 재생":"현재 연출 재생"}</button>
      <input aria-label="연출 시간 이동" type="range" min={0} max={length} value={elapsed} disabled={busy||playing||unavailable||view.status!==storyStatus.WAIT_ANIMATION}
        onChange={event=>{
          const ms=Number(event.target.value);
          draw(sampleStoryDirection()(ms),ms);
        }}/> {elapsed} / {length} ms
    </div>
    {playing?<p>편집하려면 연출을 일시정지하세요.</p>:view.status!==storyStatus.WAIT_ANIMATION&&<p>연출 단계에서 재생과 시간 이동을 사용할 수 있습니다.</p>}
    <div hidden={mode!==storyMode.edit}>
    {!target?<p>배치 대상을 먼저 선택하세요.</p>:stage.references&&!route&&<p>참조 지점은 해제할 수 없습니다.</p>}
    {contactStep&&<fieldset disabled={busy||playing||!field}>
      <legend>시설과 NPC 접점</legend>
      <div className="story-toolbar">
        <label>현장 행동<select value={contactStep.id} onChange={event=>setContactStepId(event.target.value)}>
          {contactSteps.map(step=><option key={step.id} value={step.id}>{step.id} · {step.label}</option>)}
        </select></label>
        <label>시설 입구<select value={currentContact?.facilityId??""} onChange={event=>
          updateContact(stage.facilities.find(item=>item.facilityId===event.target.value))}>
          <option value="">위치만 사용</option>
          {stage.facilities.map(item=><option value={item.facilityId} key={item.facilityId}>
            {item.name} · {item.entrance.column}, {item.entrance.row}
          </option>)}
        </select></label>
        {selectedFacility&&<label>상대<select value={currentContact?.npcId??""} onChange={event=>updateContact(selectedFacility,event.target.value)}>
          <option value="">시설</option>
          {selectedFacility.npcs.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>}
      </div>
      <small>시설을 선택하면 행동 위치가 입구로 이동합니다. 같은 지점을 공유하는 단계도 함께 이동합니다.</small>
    </fieldset>}
    {target&&<form onSubmit={event=>{
      event.preventDefault();
      const coordinateFields=new FormData(event.currentTarget);
      placeStoryCell([Number(coordinateFields.get("column")),Number(coordinateFields.get("row"))]);
    }}>
      <fieldset key={target+JSON.stringify(stage.anchors[key])} className="story-coordinate-input" disabled={!field||busy||playing}>
        <legend>{key} · 좌표 입력 (0부터)</legend>
        <label>열 <input type="number" name="column" required min="0" step="1" defaultValue={stage.anchors[key]?.[0]}/></label>
        <label>행 <input type="number" name="row" required min="0" step="1" defaultValue={stage.anchors[key]?.[1]}/></label>
        <button>{route?"경로 끝에 추가":"지점 좌표 적용"}</button>
      </fieldset>
      {!field&&<p>필드가 준비되면 좌표를 적용할 수 있습니다.</p>}
    </form>}
    {!target&&<p>지점이나 경로를 선택하면 좌표를 직접 입력할 수 있습니다.</p>}
    </div>
    {result.audit&&<section aria-label="필드 사전검사 결과">
      <strong>지형·경로 문제 {result.audit.issues.length}건 · 연출 에셋 확인 {missingAssets.size}건</strong>
      <ul>{result.audit.issues.map(({ref,reason},i)=><li key={i}>{ref} · {reason}</li>)}
        {[...missingAssets].map(message=><li key={message}>{message}</li>)}
        {Object.entries(result.audit.routes).map(([name,plan])=><li key={name}>{name} · 통행 가능 {plan.cells.length}칸</li>)}
      </ul>
      {result.audit.runtime?.error&&<p role="alert">{result.audit.runtime.error}</p>}
      {result.audit.runtime?.yaml&&<details>
        <summary>게임 로더 검사 통과 · 저장 단계 {result.audit.runtime.saveSlots.length}개</summary>
        <p>등록 전 검토용입니다. 서버와 캐릭터 데이터는 변경되지 않습니다.</p>
        <button disabled={busy||unavailable||missingAssets.size>0} onClick={()=>{
          const link=document.createElement("a");
          link.href=URL.createObjectURL(new Blob([result.audit.runtime.yaml],{type:"text/yaml"}));
          link.download=result.header.sceneId+".field.yaml";
          link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
        }}>게임 바인딩 YAML 내보내기</button>
        {result.audit.runtime.rehearsalYaml&&<button disabled={busy||unavailable||missingAssets.size>0} onClick={()=>{
          const link=document.createElement("a");
          link.href=URL.createObjectURL(new Blob([result.audit.runtime.rehearsalYaml],{type:"text/yaml"}));
          link.download=result.header.sceneId+".yaml";
          link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
        }}>실제 게임 검수본 내려받기</button>}
        <pre style={{whiteSpace:"pre-wrap",maxHeight:"38vh",overflow:"auto"}}>{result.audit.runtime.yaml}</pre>
      </details>}
      <p>주인공 표시는 위치 비교용입니다. 실제 전투·도착·엄폐 판정은 게임에서 확인하세요.</p>
    </section>}
    {mode===storyMode.edit&&route&&<fieldset disabled={busy||playing}>
      <legend>{key} · 게임 서버 경로 검사</legend>
      <div className="story-toolbar">
        {[["출발점",from,setFrom],["목적지",to,setTo]].map(([label,value,change])=><label key={label}>{label}
          <select value={value} onChange={event=>change(event.target.value)}>
            <option value="">지점 선택</option>
            {Object.entries(stage.anchors).map(([name,cell])=><option key={name} disabled={!cell} value={name}>{name} · {cell?.join(", ")||"미배치"}</option>)}
          </select>
        </label>)}
        <button disabled={!stage.anchors[from]||!stage.anchors[to]||from===to}
          onClick={()=>{if(route.length&&!confirm("현재 경로를 최단 칸수 경로로 교체할까요?"))return;setHint("");requestRoute({...(stage.references?{mapId:stage.mapId}:{}),path:key,from,to,mode:"plan"});}}>최단 경로 적용</button>
        <button disabled={!route.length||!stage.anchors[from]||!stage.anchors[to]}
          onClick={()=>{setHint("");requestRoute({...(stage.references?{mapId:stage.mapId}:{}),path:key,from,to,mode:"check"});}}>지정 경로 검사</button>
      </div>
      {(!stage.anchors[from]||!stage.anchors[to]||from===to)?<p>배치된 서로 다른 출발점과 도착점을 선택하세요.</p>:!route.length&&<p>경로를 지정한 뒤 검사하세요.</p>}
      {result.route?.path===key&&result.route.from===from&&result.route.to===to&&<p role="status">
        통행 가능 · {route.length}칸 · 예상 FP {Number(result.route.expectedFP.toFixed(2))} ({result.route.minimumFP}~{result.route.maximumFP}) · 필드 지형 기준, 실제 차감 없음
      </p>}
    </fieldset>}
    {view.children?.map(child=><div key={child.id} className="story-toolbar">
      <progress max={length} value={child.durationMs??500}/>{child.id} · {child.op} · {child.actor||child.focus||child.asset} {child.text}
    </div>)}
    <details><summary>검수용 음향 · {trackNames.join(", ")||"선택 없음"}</summary>
      <label>파일의 확장자를 제외한 이름을 sound 또는 music의 asset에 입력하세요. 파일은 이 탭에서만 사용합니다.
        <input type="file" multiple accept="audio/*" onChange={e=>bindAudio(e.target.files)}/>
      </label><button onClick={stopAudio}>음향 정지</button>
    </details>
    <p hidden={mode!==storyMode.edit}>열·행은 0부터 시작합니다. 경로는 배우의 시작 칸을 제외하고 한 칸씩 지정하세요. 필드 시트가 없는 배우는 기본 검수 캐릭터로 표시하며 게임 검수본 생성 전에 등록해야 합니다.</p>
    {(hint||problem)&&<p role="alert">{hint||problem}</p>}
    {actorInfo&&<p>{actorInfo}</p>}
    {storyPictures.map(picture=><img key={picture.actor} alt={picture.alt}
      style={{maxHeight:picture.actor?"5rem":"28vh",maxWidth:"100%"}}
      src={"/management/assistant/story-image/"+encodeURIComponent(picture.asset)}/>)}
    {storyCaption&&<p role="status">{storyCaption}</p>}
    {mapProblem&&<p role="alert">{mapProblem} · 대본과 진행 위치는 유지됩니다. 지도 다시 불러오기를 눌러 주세요.</p>}
    <StoryField key={mapRevision} mapId={stage.mapId} onReady={setField} onError={setMapProblem} onPick={placeStoryCell}/>
  </section>;
}

export function StepForm({step,apply,busy}){
  const [error,setError]=useState("");
  return <form onSubmit={event=>{
    event.preventDefault();
    if(busy)return;
    const values=new FormData(event.currentTarget);
    try{
      const updated=Object.fromEntries(Object.entries(step).map(([key,value])=>[key,!values.has(key)?value:
        typeof value==="string"?values.get(key):JSON.parse(values.get(key))]));
      if(step.op===storyOp.arrive)updated.trigger=values.get("trigger");
      setError("");apply(updated);
    }catch{setError("숫자와 목록의 JSON 형식을 확인하세요.");}
  }}>
    <h3>{step.id} · {step.op}</h3>
    {step.op===storyOp.arrive&&<label>영역 달성 조건<select name="trigger" defaultValue={step.trigger??storyTrigger.enter}>
      <option value={storyTrigger.enter}>영역 도착</option><option value={storyTrigger.exit}>영역 안에서 밖으로 이동</option>
    </select></label>}
    {Object.entries(step).filter(([key])=>!["id","op","trigger"].includes(key)).map(([key,value])=><label key={key}>{key}
      {typeof value==="object"?<textarea name={key} defaultValue={JSON.stringify(value,null,2)}/>:<input name={key} defaultValue={String(value)}/>}
    </label>)}
    <button disabled={busy}>대본에 반영 후 재검사</button>{error&&<p role="alert">{error}</p>}
  </form>;
}
