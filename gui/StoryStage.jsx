import React,{useEffect,useRef,useState} from "react";

async function loadDirector(steps,cast){
  const catalog=await (await fetch("/manager-source.json")).json();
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
  const names=steps.flatMap(step=>step.children??[step]).filter(step=>step.op==="appear").map(step=>step.actor);
  if(!module.storyActorClips||!director.storyEffects)throw Error("스토리 플레이어와 배우 번들을 갱신하세요.");
  return {...director,bundleManifestHash,storyActorClips:module.storyActorClips,drawActor:await module.loadStoryActors([...names,...Object.keys(cast??{})])};
}

export function FieldFrame(){
  const canvas=useRef(null);
  useEffect(()=>{
    let alive=true;
    import(new URL("/isloon-map-review/block-map-review.js",location.origin).href).then(module=>{
      if(!alive)return;
      const field=module.storyField();
      field.fit();
      canvas.current.addEventListener("story-cell",event=>window.frameElement?.dispatchEvent(new CustomEvent("pick",{detail:event.detail})));
      window.frameElement?.dispatchEvent(new CustomEvent("ready",{detail:field}));
    }).catch(error=>{if(alive)document.querySelector("#status").textContent=error.message;});
    return ()=>{alive=false;};
  },[]);
  return <div style={{position:"fixed",inset:0,background:"#111"}}>
    <canvas id="map" data-story-stage="true" ref={canvas} width="768" height="576" tabIndex="0" style={{display:"block",width:"100%",height:"100%"}}/>
    <div style={{position:"absolute",bottom:0,pointerEvents:"none",background:"#091b22dd",color:"white",fontSize:12}}>
      <span id="map-title"/> · <span id="zoom-level"/> · <span id="status"/>
    </div>
  </div>;
}

export function StoryStage({result,history,busy,apply,advance,blocked,requestRoute,audit}){
  const {stage,view}=result;
  const frame=useRef(null),clock=useRef(0),audio=useRef(null);
  const tracks=useRef(new Map()),music=useRef(null),effects=useRef(new Set());
  const [playerMode,setPlayerMode]=useState("auto");
  const [showMarkers,setShowMarkers]=useState(true);
  const stepsById=new Map(result.steps.map(item=>[item.id,item]));
  const at=stepsById.get(result.cursor)?.at??[...history].reverse().map(input=>{
    const step=stepsById.get(input.step);
    return step?.op==="arrive"&&input.event==="approved"?step.region:step?.at;
  }).find(Boolean)??result.header.entryRegion;
  const playerKey=playerMode==="auto"?at:playerMode;
  const playerCell=playerKey?stage.anchors[playerKey]:null;
  const [actorInfo,setActorInfo]=useState("");
  const [trackNames,setTrackNames]=useState([]);
  function stopAudio(){
    music.current?.pause();
    effects.current.forEach(track=>track.pause());
    effects.current.clear();
  }
  function syncMusic(name){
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
      const old=tracks.current.get(name);
      if(old)URL.revokeObjectURL(old.src);
      tracks.current.set(name,new Audio(URL.createObjectURL(file)));
    }
    setHint("");setTrackNames([...tracks.current.keys()]);
  }
  const [field,setField]=useState(null),[director,setDirector]=useState(null);
  const missingAssets=new Set(result.audit?.assetIssues??[]);
  if(director){
    const registered=name=>Object.hasOwn(director.storyActorClips,name);
    for(const actor of Object.keys(stage.cast??{})){
      if(!registered(actor))missingAssets.add("초기 배우 미등록 "+actor);
    }
    for(const step of result.steps)for(const item of step.children??[step]){
      if((item.op==="sound"&&!Object.hasOwn(director.storyEffects,item.asset))||
        (item.op==="music"&&item.action==="play"))
        missingAssets.add(item.id+" · 게임 음원 미등록 "+item.asset+(trackNames.includes(item.asset)?" (검수 전용)":""));
      if(item.op==="appear"&&!registered(item.actor))missingAssets.add(item.id+" · 배우 미등록 "+item.actor);
      if(item.op==="motion"&&(!registered(item.actor)||!director.storyActorClips[item.actor].includes(item.clip)))
        missingAssets.add(item.id+" · 모션 미등록 "+item.actor+" / "+item.clip);
    }
  }
  const [from,setFrom]=useState(""),[to,setTo]=useState("");
  const [target,setTarget]=useState(""),[problem,setProblem]=useState(""),[hint,setHint]=useState("");
  const [playing,setPlaying]=useState(false),[elapsed,setElapsed]=useState(0);
  const [group,key]=target.split(":");
  const route=group==="paths"?stage.paths[key]:null;
  const length=director?.duration(view)||500;
  useEffect(()=>{
    const element=frame.current;
    const ready=e=>setField(e.detail);
    element.addEventListener("ready",ready);

    return ()=>{element.removeEventListener("ready",ready);stopAudio();tracks.current.forEach(track=>URL.revokeObjectURL(track.src));audio.current?.close();};
  },[]);
  useEffect(()=>{
    let active=true;
    setDirector(null);
    loadDirector(result.steps,stage.cast).then(value=>{if(active)setDirector(value);}).catch(error=>{if(active)setProblem(error.message);});
    return ()=>{active=false;};
  },[result.digest,JSON.stringify(stage.cast)]);
  function place(value){
    setHint("");
    apply({stage:{...stage,[group]:{...stage[group],[key]:value}}});
  }
  function placeStoryCell(cellCoordinate) {
    if(!target||!field||busy||playing)return;
    try {
      if(!cellCoordinate.every(coordinateValue=>Number.isSafeInteger(coordinateValue)&&coordinateValue>=0)){
        throw new Error("열과 행은 0 이상의 정수로 입력하세요.");
      }
      field.check(cellCoordinate,route?.at(-1));
      place(route?[...route,cellCoordinate]:cellCoordinate);
    } catch(error){setHint(error.message);}
  }
  useEffect(()=>{
    const element=frame.current;
    function pick(event){placeStoryCell(event.detail);}
    element.addEventListener("pick",pick);
    return ()=>element.removeEventListener("pick",pick);
  });
  useEffect(()=>{
    clock.current=0;setElapsed(0);setPlaying(false);
    if(!field||!director)return;
    field.begin();
    try{
      const sample=director.prepareDirection(result,history,field);
      const state=sample(0);
      draw(state,0);setProblem("");
      if(!state.music||music.current)syncMusic(state.music);
    }catch(error){
      setProblem(error.message);
      try{
        const previous=director.prepareDirection({...result,view:{status:"COMPLETED"}},history,field)(0);
        draw(previous,0);
      }catch{draw({actors:[],fade:0},0);}
    }
  },[field,director,result,playerMode,target,showMarkers]);
  const unavailable=!field||!director||!!problem;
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
    setActorInfo(state.actors.map(actor=>[actor.name,actor.clip,actor.expression].filter(Boolean).join(" · ")).join(" / "));
    clock.current=time;setElapsed(Math.floor(time));
  }
  useEffect(()=>{
    if(!playing||busy||unavailable)return;
    const sample=director.prepareDirection(result,history,field);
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
  },[playing,busy,result,unavailable]);
  return <section className="story-stage">
    <h2>필드 검수 · {stage.mapId}</h2>
    {director&&<small>스토리 플레이어 · {director.bundleManifestHash}{!director.confirmedDirection&&" · 구버전 검수본, 게임과 대조하려면 최신 빌드를 선택하세요."}</small>}
    <div className="story-toolbar">
      <select aria-label="배치 대상" value={target} disabled={busy||playing} onChange={e=>{setTarget(e.target.value);setHint("");}}>
        <option value="">배치 대상 선택</option>
        {["anchors","paths"].map(type=><optgroup key={type} label={type==="anchors"?"지점":"이동 경로"}>
          {Object.entries(stage[type]).map(([name,value])=><option key={name} value={type+":"+name}>{name} · {type==="anchors"?value?.join(", ")||"미배치":value.length+"칸"}</option>)}
        </optgroup>)}
      </select>
      <button disabled={busy||playing||!target} onClick={()=>place(route?route.slice(0,-1):null)}>{route?"끝 셀 제거":"지점 해제"}</button>
      <label><input type="checkbox" checked={showMarkers} disabled={busy||playing} onChange={e=>setShowMarkers(e.target.checked)}/> 지점 이름</label>
      <label>주인공 위치 <select aria-label="주인공 위치" value={playerMode} disabled={busy||playing} onChange={event=>setPlayerMode(event.target.value)}>
        <option value="auto">확인한 위치 자동 표시{at?" · "+at:""}</option>
        <option value="">숨김</option>
        {Object.entries(stage.anchors).filter(([,cell])=>cell).map(([name])=><option key={name} value={name}>{name}</option>)}
      </select></label>
      <button disabled={!field||playing} onClick={()=>field.fit()}>전체 보기</button>
      <button disabled={busy||playing} onClick={audit}>필드 사전검사</button>
      <button disabled={busy||unavailable||view.status!=="WAIT_ANIMATION"||view.children?.some(c=>c.op==="say")} onClick={()=>{
        if(playing)stopAudio();else{audio.current??=new AudioContext();audio.current.resume();}setPlaying(!playing);
      }}>{playing?"일시정지":elapsed?"이어서 재생":"현재 연출 재생"}</button>
      <input aria-label="연출 시간 이동" type="range" min={0} max={length} value={elapsed} disabled={busy||playing||unavailable||view.status!=="WAIT_ANIMATION"}
        onChange={event=>{
          const ms=Number(event.target.value);
          draw(director.prepareDirection(result,history,field)(ms),ms);
        }}/> {elapsed} / {length} ms
    </div>
    {target&&<form onSubmit={event=>{
      event.preventDefault();
      const coordinateFields=new FormData(event.currentTarget);
      placeStoryCell([Number(coordinateFields.get("column")),Number(coordinateFields.get("row"))]);
    }}>
      <fieldset key={target} className="story-coordinate-input" disabled={!field||busy||playing}>
        <legend>{key} · 좌표 입력 (0부터)</legend>
        <label>열 <input type="number" name="column" required min="0" step="1" defaultValue={stage.anchors[key]?.[0]}/></label>
        <label>행 <input type="number" name="row" required min="0" step="1" defaultValue={stage.anchors[key]?.[1]}/></label>
        <button>{route?"경로 끝에 추가":"지점 좌표 적용"}</button>
      </fieldset>
      {!field&&<p>필드가 준비되면 좌표를 적용할 수 있습니다.</p>}
    </form>}
    {!target&&<p>지점이나 경로를 선택하면 좌표를 직접 입력할 수 있습니다.</p>}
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
        <pre style={{whiteSpace:"pre-wrap",maxHeight:"38vh",overflow:"auto"}}>{result.audit.runtime.yaml}</pre>
      </details>}
      <p>주인공 표시는 위치 비교용입니다. 실제 전투·도착·엄폐 판정은 게임에서 확인하세요.</p>
    </section>}
    {route&&<fieldset disabled={busy||playing}>
      <legend>{key} · 게임 서버 경로 검사</legend>
      <div className="story-toolbar">
        {[["출발점",from,setFrom],["목적지",to,setTo]].map(([label,value,change])=><label key={label}>{label}
          <select value={value} onChange={event=>change(event.target.value)}>
            <option value="">지점 선택</option>
            {Object.entries(stage.anchors).map(([name,cell])=><option key={name} disabled={!cell} value={name}>{name} · {cell?.join(", ")||"미배치"}</option>)}
          </select>
        </label>)}
        <button disabled={!stage.anchors[from]||!stage.anchors[to]||from===to}
          onClick={()=>{if(route.length&&!confirm("현재 경로를 최단 칸수 경로로 교체할까요?"))return;setHint("");requestRoute({path:key,from,to,mode:"plan"});}}>최단 경로 적용</button>
        <button disabled={!route.length||!stage.anchors[from]||!stage.anchors[to]}
          onClick={()=>{setHint("");requestRoute({path:key,from,to,mode:"check"});}}>지정 경로 검사</button>
      </div>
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
    <p>열·행은 0부터 시작합니다. 경로는 배우의 시작 칸을 제외하고 한 칸씩 지정하세요. 미레·라온 이외의 배우는 기본 검수 캐릭터로 표시합니다.</p>
    {(hint||problem)&&<p role="alert">{hint||problem}</p>}
    {actorInfo&&<p>{actorInfo}</p>}
    <iframe ref={frame} title="스토리 필드" src={location.pathname+"?storyStage=1&mapKind=field&map="+encodeURIComponent(stage.mapId)} style={{width:"100%",height:"52vh",border:0}}/>
  </section>;
}

export function StepForm({step,apply,busy}){
  const [error,setError]=useState("");
  return <form onSubmit={event=>{
    event.preventDefault();
    const values=new FormData(event.currentTarget);
    try{
      const updated=Object.fromEntries(Object.entries(step).map(([key,value])=>[key,!values.has(key)?value:
        typeof value==="string"?values.get(key):JSON.parse(values.get(key))]));
      setError("");apply(updated);
    }catch{setError("숫자와 목록의 JSON 형식을 확인하세요.");}
  }}>
    <h3>{step.id} · {step.op}</h3>
    {Object.entries(step).filter(([key])=>!["id","op"].includes(key)).map(([key,value])=><label key={key}>{key}
      {typeof value==="object"?<textarea name={key} defaultValue={JSON.stringify(value,null,2)}/>:<input name={key} defaultValue={String(value)}/>}
    </label>)}
    <button disabled={busy}>대본에 반영 후 재검사</button>{error&&<p role="alert">{error}</p>}
  </form>;
}
