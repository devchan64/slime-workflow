import StoryConnections from "./StoryConnections.jsx";
import {currentStoryMapView} from "./storyMapViews.mjs";
import StoryBindings from "./StoryBindings.jsx";
import StoryTimeline from "./StoryTimeline.jsx";
import ToggleSwitch from "./ToggleSwitch.jsx";
import React,{useEffect,useRef,useState} from "react";
import {FieldFrame,StoryStage,StepForm} from "./StoryStage.jsx";
import usePageTitle from "./usePageTitle.js";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import Markdown from "react-markdown";
import storyUsage from "../docs/tools/story-editor/README.md";
import storyChangelog from "../docs/tools/story-editor/CHANGELOG.md";
import {ReviewActions,ReviewLayout} from "./ReviewLayout.jsx";
import {storyPreviewPage,buildStorySceneOptions,findStoryErrorLocation,findStorySourceLocation,getStoryPreviewTiming,parseStoryPreviewFacts,readStoryPreviewResult} from "./storyEditorState.mjs";
import "./storyEditor.css";

const storyDraftStorageKey = "slime.story-editor.draft.v1";
const defaultOpeningFacts = '{"openingPending": true}';
const storyPlaybackLabels = {WAIT_CHOICE:"선택 대기",WAIT_INPUT:"대사 확인 대기",WAIT_BATTLE:"전투 결과 대기",WAIT_EVENT:"검수 입력 대기",WAIT_ANIMATION:"연출 대기",COMPLETED:"검수 완료"};

function inputChoices(view) {
  switch (view.status) {
    case "WAIT_CHOICE": return view.options.map(option=>[option.label,"choice",option.id]);
    case "WAIT_INPUT": return [["대사 확인","continue"]];
    case "WAIT_BATTLE": return [["승리","battle","victory"],["패배","battle","defeat"],["도주","battle","escape"]];
    case "WAIT_EVENT": return [[view.op==="complete"?"장면 종료":view.trigger==="exit"?"영역 이탈 승인":view.op==="arrive"?"영역 도착 승인":"승인 결과 입력","approved"]];
    case "WAIT_ANIMATION": return view.children?.map(child=>[child.id+" 완료","child",child.id]) ?? [["연출 완료","shown"]];
    default: return [];
  }
}

function StoryPreviewPage({view}) {
  const [index,setIndex]=useState(0);
  const count=view.readingTurns?.length ?? 0;
  const page=Math.min(index,count);
  const {asset,alt,text}=storyPreviewPage(view,page);
  return <>
    {asset&&<img key={asset} alt={alt} src={"/management/assistant/story-image/"+encodeURIComponent(asset)}/>}
    <p>{text}</p>
    {count>0&&<div className="story-toolbar">
      <button disabled={!page} onClick={()=>setIndex(page-1)}>이전 쪽</button>
      <span>{page===count?"본 단계":(page+1)+" / "+count}</span>
      <button disabled={page===count} onClick={()=>setIndex(page+1)}>다음 쪽</button>
    </div>}
  </>;
}

export default function StoryEditor() {
  if(new URLSearchParams(location.search).get("storyStage")==="1")return <FieldFrame/>;
  return <Workbench/>;
}
function Workbench(){
  const [catalog,setCatalog]=useState([]),[catalogError,setCatalogError]=useState("");
  useEffect(()=>{
    const controller=new AbortController();
    fetch("/management/assistant/story-preview",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({catalog:true}),signal:controller.signal}).then(async response=>{
        const data=await response.json();
        if(!response.ok||!Array.isArray(data.scenes))throw Error(data.error||"장면 목록을 불러올 수 없습니다.");
        setCatalog(data.scenes);
      }).catch(error=>{if(!controller.signal.aborted)setCatalogError(error.message);});
    return ()=>controller.abort();
  },[]);
  const [selected,select]=useState(""),[blocked,setBlocked]=useState(true);
  usePageTitle("메인스토리 편집기");
  const [source,setSource]=useState(""),[facts,setFacts]=useState(defaultOpeningFacts);
  const [result,setResult]=useState(null),[history,setHistory]=useState([]);
  const [selectedMapId,setSelectedMapId]=useState("");
  const selectedMapView=currentStoryMapView(result,history,selectedMapId);
  const activeStageView=result?.stage??selectedMapView;
  const [busy,setBusy]=useState(false),[error,setError]=useState(null),[notice,setNotice]=useState("");
  const [running,setRunning]=useState(false),[stops,setStops]=useState([]);
  const [needsStoryCheck,setNeedsStoryCheck]=useState(false);
  const [sceneSearchText,setSceneSearchText]=useState(""),[sceneOptionKey,setSceneOptionKey]=useState("opening");
  const [sceneReplacement,setSceneReplacement]=useState(null),[loadedSceneInfo,setLoadedSceneInfo]=useState(null);
  const [savedDraftSnapshot,setSavedDraftSnapshot]=useState("");
  const requestNumber=useRef(0), editor=useRef(null), sceneReviewRef=useRef(null), sceneLoadRef=useRef(null);
  const draftSnapshot=JSON.stringify({source,facts,inputs:history,stops,scene:loadedSceneInfo});
  const isBrowserDraftSaved=draftSnapshot===savedDraftSnapshot;
  const sceneOptions=buildStorySceneOptions(catalog,sceneSearchText);
  const selectedSceneOption=sceneOptions.find(option=>option.key===sceneOptionKey)??sceneOptions[0];

  function invalidate() {
    requestNumber.current++;
    setBusy(false);setRunning(false);setResult(null);setHistory([]);setError(null);setNotice("");setNeedsStoryCheck(true);
  }
  async function run(inputs=[],script=source,conditions=facts,{sceneOption,routeRequest,audit=false,restoredStops,seekStep}={}) {
    const id=++requestNumber.current;
    const errorArea=sceneOption ? "load" : "preview";
    setBusy(true);setError(null);setNotice("");
    try {
      let parsedFacts;
      try {parsedFacts=parseStoryPreviewFacts(conditions);}
      catch(problem){
        setError({area:"facts",message:problem instanceof SyntaxError?"검수 조건의 JSON 문법을 확인하세요.":problem.message});
        return;
      }
      const response=await fetch("/management/assistant/story-preview",{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({sceneId:sceneOption?.sceneId,routeRequest,audit,seekStep,draft:sceneOption?.draft,rehearsal:sceneOption?.rehearsal,source:script===null?undefined:script,facts:parsedFacts,inputs}),
      });
      const data=await readStoryPreviewResult(response);
      if(id!==requestNumber.current)return;
      // 교체 상태는 서버가 새 장면을 검사한 뒤에만 반영한다.
      if(sceneOption){
        setLoadedSceneInfo({id:data.header.sceneId,title:data.header.title,kind:sceneOption.kind});
        setFacts(conditions);select("");setStops([]);setRunning(false);
        setNotice(`${sceneOption.label} 장면을 불러왔습니다.`);
      }
      if(routeRequest||script===null||typeof script==="object")setSource(data.source);
      if(seekStep){
        if(!Array.isArray(data.inputs)||data.cursor!==seekStep)throw Error("서버의 검수 위치와 입력 기록을 확인하세요.");
        inputs=data.inputs;
        select(seekStep);setNotice(seekStep+" · 검수 입력 "+inputs.length+"개 재생");
      }
      if(seekStep||!data.mapViews?.some(item=>item.mapId===selectedMapId)||sceneOption)setSelectedMapId("");
      setBlocked(!!data.stage);setHistory(inputs);setResult(data);setNeedsStoryCheck(false);
      if((restoredStops??stops).includes(data.cursor)||data.view.status!=="WAIT_ANIMATION"||data.view.children)setRunning(false);
    } catch(problem) {
      if(id===requestNumber.current){
        setRunning(false);
        setError({area:errorArea,message:problem.message,location:typeof script==="string"&&!routeRequest?findStoryErrorLocation(problem.message):null});
      }
    } finally {if(id===requestNumber.current)setBusy(false);}
  }
  useEffect(()=>{
    try {
      const savedText=localStorage.getItem(storyDraftStorageKey);
      if(savedText){
        const savedDraft=JSON.parse(savedText);
        if(typeof savedDraft?.source!=="string"||typeof savedDraft.facts!=="string")throw new Error();
        const savedInputs=Array.isArray(savedDraft.inputs)?savedDraft.inputs:[];
        const savedStops=Array.isArray(savedDraft.stops)?savedDraft.stops:[];
        const savedScene=savedDraft.scene??null;
        setSource(savedDraft.source);setFacts(savedDraft.facts);setHistory(savedInputs);setStops(savedStops);setLoadedSceneInfo(savedScene);
        setSavedDraftSnapshot(JSON.stringify({source:savedDraft.source,facts:savedDraft.facts,inputs:savedInputs,stops:savedStops,scene:savedScene}));
        setNeedsStoryCheck(true);
        run(savedInputs,savedDraft.source,savedDraft.facts,{restoredStops:savedStops});
      } else loadStoryScene(buildStorySceneOptions([],"")[0]);
    } catch {setError({area:"load",message:"브라우저에 저장한 초안을 읽을 수 없습니다. 오프닝이나 다른 장면을 직접 불러오세요."});}
    return ()=>{requestNumber.current++;};
  },[]);
  useEffect(()=>{if(sceneReplacement)sceneReviewRef.current?.focus();},[sceneReplacement]);

  function loadStoryScene(sceneOption) {
    const conditions=sceneOption.sceneId==="opening"?defaultOpeningFacts:JSON.stringify(sceneOption.facts??{});
    run([],null,conditions,{sceneOption,audit:!!sceneOption.rehearsal});
  }
  function closeSceneReview() {
    setSceneReplacement(null);
    sceneLoadRef.current?.focus();
  }
  function saveBrowserDraft() {
    try {
      localStorage.setItem(storyDraftStorageKey,draftSnapshot);
      setSavedDraftSnapshot(draftSnapshot);setNotice("이 브라우저에 초안을 저장했습니다.");
      if(error?.area==="save")setError(null);
    } catch {setError({area:"save",message:"초안을 저장할 수 없습니다. 브라우저 저장 공간을 확인하거나 장면 대본 YAML을 내려받으세요."});}
  }
  function step(event,value) {
    run([...history,{step:result.cursor,event,value}]);
  }
  useEffect(()=>{
    if(!running||busy||!result)return;
    const timer=setTimeout(()=>step("shown"),getStoryPreviewTiming(result.view).durationMs);
    return ()=>clearTimeout(timer);
  },[busy,running,result]);
  function apply(changes,preserveStoryHistory=false){
    setRunning(false);
    run(changes.stage||preserveStoryHistory?history:[],{...result.header,...(result.field?{field:result.field}:{}),...(result.stage?{stage:result.stage}:{}),steps:result.steps,...changes});
  }
  function focusStorySource(sourceLocation) {
    const sourceInput=editor.current;
    if(!sourceLocation||!sourceInput)return;
    sourceInput.focus();
    sourceInput.setSelectionRange(sourceLocation.start,sourceLocation.end);
  }
  function locate(stepId) {
    select(stepId);
    focusStorySource(findStorySourceLocation(source,stepId));
  }
  const current=result?.view;
  const activeStep=result?.steps.find(step=>step.id===result.cursor);
  const editStep=result?.steps.find(item=>item.id===selected)||activeStep;
  const currentSceneId=result?.header.sceneId??loadedSceneInfo?.id;
  const currentSceneTitle=result?.header.title??loadedSceneInfo?.title;
  return <article className="generator-page-common story-workbench">
    <header><h1>메인스토리 편집기</h1><p>장면을 편집하고 검수합니다. 초안 저장과 검수 입력은 서버 원본·캐릭터 진행·보상을 변경하지 않습니다.</p>
      <div className="story-toolbar">
        <strong>{[currentSceneId,currentSceneTitle].filter(Boolean).join(" · ")||"장면 미확인"}</strong>
        <span>{loadedSceneInfo?.kind??(source?"브라우저 초안":"장면을 불러오세요")}</span>
        {source&&<span>{isBrowserDraftSaved?"브라우저에 저장됨":"현재 작업 내용이 브라우저에 저장되지 않음"}</span>}
      </div>
    </header>
    <GeneratorSectionCard title="생성기 변경 기록" summary="업데이트 내역"><div className="assistant-markdown"><Markdown>{storyChangelog}</Markdown></div></GeneratorSectionCard>
    <GeneratorSectionCard title="사용설명서" summary="사용 방법과 제한 사항"><div className="assistant-markdown"><Markdown>{storyUsage}</Markdown></div></GeneratorSectionCard>
    <section className="story-workbench-panel" aria-labelledby="story-scene-picker">
      <h2 id="story-scene-picker">장면 불러오기</h2>
      <div className="story-scene-picker">
        <label>장면 검색<input type="search" value={sceneSearchText} placeholder="장면 ID 또는 종류" onChange={event=>setSceneSearchText(event.target.value)}/></label>
        <label>불러올 장면<select value={selectedSceneOption?.key??""} disabled={!sceneOptions.length} onChange={event=>setSceneOptionKey(event.target.value)}>
          {!sceneOptions.length&&<option value="">검색 결과 없음</option>}
          {sceneOptions.map(option=><option key={option.key} value={option.key}>{option.label}</option>)}
        </select></label>
        <button ref={sceneLoadRef} disabled={busy||running||!selectedSceneOption} onClick={()=>source||facts!==defaultOpeningFacts?setSceneReplacement(selectedSceneOption):loadStoryScene(selectedSceneOption)}>선택한 장면 불러오기</button>
      </div>
      {!sceneOptions.length&&<p role="status">검색 결과가 없습니다. 검색어를 지우거나 장면 ID를 확인하세요.</p>}
      {catalogError&&<p role="alert">장면 목록: {catalogError} 콘텐츠 API 연결을 확인한 후 다시 시도하세요.</p>}
      {sceneReplacement&&<ReviewLayout ref={sceneReviewRef} label="장면 교체 확인" className="story-replace-review">
        <p><strong>{sceneReplacement.label}</strong>으로 교체하면 열린 대본·조건·검수 위치와 중단점을 초기화합니다. {isBrowserDraftSaved?"브라우저에 저장한 초안은 덮어쓰지 않습니다.":"저장하지 않은 내용을 남기려면 먼저 브라우저에 초안을 저장하거나 대본을 내보내세요."}</p>
        <ReviewActions>
          <button disabled={busy||running} onClick={()=>{closeSceneReview();loadStoryScene(sceneReplacement);}}>교체하고 불러오기</button>
          <button onClick={closeSceneReview}>취소</button>
        </ReviewActions>
      </ReviewLayout>}
      {error?.area==="load"&&<p role="alert">장면 불러오기: {error.message}{source&&" 기존 대본과 검수 위치는 바뀌지 않았습니다."}</p>}
    </section>
    <section className="story-workbench-panel" aria-label="검사와 초안 작업">
      <div className="story-toolbar">
        <button disabled={busy||!source.trim()} onClick={()=>{setRunning(false);run();}}>검사 후 처음부터</button>
        <button disabled={!source} onClick={saveBrowserDraft}>브라우저에 초안 저장</button>
        <button disabled={!source} onClick={()=>{const link=document.createElement("a");link.href=URL.createObjectURL(new Blob([source],{type:"text/yaml"}));link.download="story.yaml";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);}}>장면 대본 YAML 내보내기</button>
      </div>
      <p role="status">{busy?"검수 요청 처리 중…":!source.trim()?"장면을 불러오거나 대본을 입력하면 검사할 수 있습니다.":needsStoryCheck||!result?"재검사 필요 · 대본 또는 조건을 확인한 뒤 ‘검사 후 처음부터’를 실행하세요.":error?.area==="preview"?"요청 실패 · 마지막으로 성공한 검수 위치를 표시합니다.":"검사 완료 · 단계별로 검수할 수 있습니다."}{notice&&<> · {notice}</>}</p>
      {error?.area==="save"&&<p role="alert">{error.message}</p>}
    </section>
    {result&&<StoryConnections key={result.digest} result={result} busy={busy||running} apply={apply} select={locate}
      seek={seekStep=>run([],source,facts,{seekStep})}/>}
    <div className="story-columns">
      <section><h2>장면 대본</h2><textarea ref={editor} spellCheck={false} aria-label="장면 대본 YAML" aria-describedby={error?.location?"story-yaml-error":undefined} value={source} onChange={e=>{invalidate();setSource(e.target.value);}}/>
        {error?.location&&<div id="story-yaml-error"><p role="alert">{error.message}</p><button onClick={()=>focusStorySource(findStorySourceLocation(source,undefined,error.location.line,error.location.column))}>YAML {error.location.line}행으로 이동</button></div>}
        <label>검수 조건 (JSON)<textarea aria-invalid={error?.area==="facts"} aria-describedby={error?.area==="facts"?"story-facts-error":undefined} value={facts} onChange={e=>{const value=e.target.value;invalidate();setFacts(value);try{parseStoryPreviewFacts(value);}catch(problem){setError({area:"facts",message:problem instanceof SyntaxError?"검수 조건의 JSON 문법을 확인하세요.":problem.message});}}}/></label>
        {error?.area==="facts"&&<p id="story-facts-error" role="alert">{error.message}</p>}
      </section>
      <section><h2>단계와 연결</h2><p>단계 이름을 누르면 대본에서 해당 단계를 찾습니다.</p>
        {!result&&<p>검사를 마치면 단계와 분기가 표시됩니다.</p>}
        {result?.steps.map(item=><div className="story-node" key={item.id} aria-current={result.cursor===item.id?"step":undefined}>
          <ToggleSwitch className="story-breakpoint" label={item.id+" 중단점"} checked={stops.includes(item.id)} onChange={checked=>setStops(old=>checked ? [...old.filter(key=>key!==item.id),item.id] : old.filter(key=>key!==item.id))}><span aria-hidden="true">중단점 {stops.includes(item.id)?"켜짐":"꺼짐"}</span></ToggleSwitch>
          <button onClick={()=>locate(item.id)}><b>{item.id}</b> · {item.op}<small>{[result.cursor===item.id&&"검수 위치",editStep===item&&"편집 대상"].filter(Boolean).join(" · ")}</small><small>{[item.next,item.nextScene,item.victory,item.defeat,item.escape,item.fallback,...(item.options||item.cases||[]).map(o=>o.next)].filter(Boolean).join(" · ")||"종료"}</small></button>
        </div>)}
      </section>
      <section><h2>재생 디버거</h2>
        {error?.area==="preview"&&!error.location&&<p role="alert">검수: {error.message}</p>}
        {!result?<p>대본을 검사하면 현재 명령과 가능한 입력이 표시됩니다.</p>:<>
          <p role="status"><strong>{result.cursor||"종료"} · {running?"연출 연속 재생 중":storyPlaybackLabels[current.status]??current.status}</strong>{!running&&stops.includes(result.cursor)&&" · 중단점이 설정된 단계"}</p>
          {result.stage&&blocked&&<p>필드가 로딩 또는 재생 중이거나 검수 준비가 되지 않았습니다. 아래 필드 검수 상태를 확인하세요.</p>}
          <StoryPreviewPage key={[result.header.sceneId,result.cursor,current.requestId].join("/")} view={current}/>
          <div className="story-toolbar">{inputChoices(current).map(([label,event,value])=><button key={label+value} disabled={busy||running||(result.stage&&blocked)} onClick={()=>step(event,value)}>{label}</button>)}
          {["WAIT_ANIMATION","WAIT_INPUT"].includes(current.status)&&current.skippable!==false&&!current.children?.some(c=>c.skippable===false)&&<button disabled={busy||running||(result.stage&&blocked)} onClick={()=>step("skip")}>연출 생략</button>}
          {!result.stage&&current.status==="WAIT_ANIMATION"&&!current.children&&<button disabled={busy} onClick={()=>setRunning(value=>!value)}>{running?"일시정지":"연출 연속 재생"}</button>}
          <button disabled={!history.length||busy||running} onClick={()=>run(history.slice(0,-1))}>이전 입력</button></div>
          {result.header.requires&&<details><summary>장면 시작 조건</summary>
            <StepForm key={result.digest} step={{id:result.header.sceneId,op:"requires",requires:result.header.requires}} busy={busy} apply={({requires})=>apply({requires})}/>
          </details>}
          {editStep&&<StepForm key={result.digest+editStep.id} step={editStep} busy={busy} apply={updated=>apply({steps:result.steps.map(item=>item===editStep?updated:item)})}/>}
          <h3>현재 명령</h3><pre>{JSON.stringify(activeStep,null,2)}</pre>
          <h3>실행 기록 · {history.length}</h3><p>이전 입력이나 기록을 선택하면 검수 위치만 되감습니다. 대본은 바뀌지 않습니다.</p><div className="story-toolbar">{history.map((entry,index)=><button disabled={busy||running} key={index} onClick={()=>run(history.slice(0,index))}>{index+1}. {entry.step} · {entry.value||entry.event}</button>)}</div>
        </>}
      </section>
    </div>
    {result?.mapViews?.length>0&&<section className="story-workbench-panel">
      <label>검수 지도 <select value={selectedMapId} disabled={busy||running} onChange={event=>setSelectedMapId(event.target.value)}>
        <option value="">진행 위치 따라가기</option>
        {result.mapViews.map(item=><option key={item.mapId} value={item.mapId}>{item.mapKind==="town"?"마을":"야외필드"} · {item.mapId} · 지점 {Object.keys(item.anchors).length}개</option>)}
      </select></label>
    </section>}
    {activeStageView&&<StoryStage key={activeStageView.mapId} result={result.stage?result:{...result,stage:activeStageView}} history={history} apply={apply} busy={busy} blocked={setBlocked}
      audit={()=>run(history,source,facts,{audit:true})}
      requestRoute={request=>run(history,source,facts,{routeRequest:request})}
      advance={()=>current.children?run([...history,...current.children.map(child=>({step:result.cursor,event:"child",value:child.id}))]):step("shown")}/>}
    {result?.field&&<StoryBindings result={result} busy={busy||running} apply={apply}/>}
    {result&&<StoryTimeline result={result} busy={busy||running} apply={apply}/>}
  </article>;
}
