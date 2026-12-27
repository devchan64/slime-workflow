import { storyEpisode, storyErrorArea, storyInput, storyMapKind, storyMode, storyScope, storyStatus, storySyncStatus, storyWorkspaceAction, storyWorkspaceKind } from './storyIds.mjs';
import {managementRequestPaths} from './managementPaths.mjs';
import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import SegmentedControl from "./SegmentedControl.jsx";
import {currentStoryIds,storyLabel,storySelection,storySelectionUrl,playbackPath,followPlaybackPath} from "./ui/story/episode.mjs";
import ManuscriptReader from "./ui/story/ManuscriptReader.jsx";
import {garamStory, manuscriptLocation, manuscriptUrl, storyLabels} from "./ui/story/manuscript.mjs";
import StoryImage from "./ui/story/StoryImage.jsx";
import OpeningReview from "./ui/story/OpeningReview.jsx";
import EpisodeReview,{useEpisode} from "./ui/story/EpisodeReview.jsx";
import StoryConnections from "./StoryConnections.jsx";
import {currentStoryMapView} from "./storyMapViews.mjs";
import StoryBindings from "./StoryBindings.jsx";
import StoryTimeline from "./StoryTimeline.jsx";
import ToggleSwitch from "./ToggleSwitch.jsx";
import React,{useEffect,useRef,useState} from "react";
import {StoryField,StoryStage,StepForm} from "./StoryStage.jsx";
import usePageTitle from "./usePageTitle.js";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import Markdown from "react-markdown";
import storyUsage from "../docs/tools/story-editor/README.md";
import storyChangelog from "../docs/tools/story-editor/CHANGELOG.md";
import {ReviewActions,ReviewLayout} from "./ReviewLayout.jsx";
import {inputChoices,previewRevision,restoreStoryPortraits,storyPreviewPage,storyNavigationOptions,buildStorySceneOptions,findStoryErrorLocation,findStorySourceLocation,getStoryPreviewTiming,parseStoryPreviewFacts,readStoryPreviewResult} from "./storyEditorState.mjs";
import "./storyEditor.css";
import {managementCommand} from "./managementCommand.js";
import {createStoryDraftQueue} from "./storyDraftQueue.mjs";
import StoryDraftPanel from "./StoryDraftPanel.jsx";

const sendWorkspaceCommand=currentEditorRequest=>managementCommand(managementServiceIds.storyEditor,managementCommandIds.dialogueWorkspace,currentEditorRequest);


const storyDraftStorageKey = "slime.story-editor.draft.v1";
const defaultOpeningFacts = '{"openingPending": true}';
const storyPlaybackLabels = {WAIT_CHOICE:"선택 대기",WAIT_INPUT:"대사 확인 대기",WAIT_BATTLE:"전투 결과 대기",WAIT_EVENT:"검수 입력 대기",WAIT_ANIMATION:"연출 대기",COMPLETED:"검수 완료"};

function StoryPreviewPage({view}) {
  const [index,setIndex]=useState(0);
  const count=view.readingTurns?.length ?? 0;
  const page=Math.min(index,count);
  const {asset,alt,text}=storyPreviewPage(view,page);
  return <>
    {asset&&<StoryImage key={asset} alt={alt} asset={asset}/>}
    <p>{text===view.asset?storyLabel(text):text}</p>
    {count>0&&<div className="story-toolbar">
      <button disabled={!page} onClick={()=>setIndex(page-1)}>이전 쪽</button>
      <span>{page===count?"본 단계":(page+1)+" / "+count}</span>
      <button disabled={page===count} onClick={()=>setIndex(page+1)}>다음 쪽</button>
    </div>}
  </>;
}

export default function StoryEditor() {
  if(new URLSearchParams(location.search).get("storyStage")==="1")return <StoryField/>;
  return <StoryLibrary/>;
}

function StoryLibrary(){
  const [selection, setSelection] = useState(() => manuscriptLocation(location.href));
  const [visitedGaram, setVisitedGaram] = useState(selection.story === garamStory);
  const positions = useRef(new Map([[selection.story, selection.name]]));
  const isGaram = selection.story === garamStory;
  usePageTitle(isGaram ? "캐릭터 스토리 편집기" : storyLabels[selection.story] + " · 캐릭터 스토리 편집기");

  const open = React.useCallback((story, name = positions.current.get(story)) => {
    if (story === garamStory) setVisitedGaram(true);
    positions.current.set(story, name);
    window.history.replaceState(window.history.state, "", manuscriptUrl(location.href, story, name));
    setSelection({story, name});
  }, []);
  const picker = <div className="story-toolbar"><label>스토리 선택
    <select value={selection.story} onChange={event => open(event.target.value)}>
      {Object.entries(storyLabels).map(([key, title]) => <option key={key} value={key}>{title}</option>)}
    </select>
  </label></div>;

  // 다른 편을 읽는 동안에도 가람편의 미적용 편집 내용과 저장 대기열을 유지한다.
  return <>
    {visitedGaram && <div hidden={!isGaram}><Workbench active={isGaram} picker={isGaram && picker}/></div>}
    {!isGaram && <ManuscriptReader key={selection.story} {...selection} open={open} picker={picker}/>}
  </>;
}

function Workbench({active, picker}){
  const [initial]=useState(()=>storySelection(location.search));
  const [catalog,setCatalog]=useState([]),[catalogError,setCatalogError]=useState("");
  useEffect(()=>{
    const controller=new AbortController();
    fetch(managementRequestPaths.storyPreview,{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({catalog:true}),signal:controller.signal}).then(async response=>{
        const data=await response.json();
        if(!response.ok||!Array.isArray(data.scenes))throw Error(data.error||"장면 목록을 불러올 수 없습니다.");
        setCatalog(data.scenes);
      }).catch(error=>{if(!controller.signal.aborted)setCatalogError(error.message);});
    return ()=>controller.abort();
  },[]);
  const [selected,select]=useState(""),[blocked,setBlocked]=useState(true);
  const [source,setSource]=useState(""),[facts,setFacts]=useState(defaultOpeningFacts);
  const [result,setResult]=useState(null),[history,setHistory]=useState([]);
  const [selectedMapId,setSelectedMapId]=useState("");
  const selectedMapView=currentStoryMapView(result,history,selectedMapId);
  const activeStageView=result?.stage??selectedMapView;
  const stageResult=React.useMemo(()=>result?.stage?result:activeStageView?{...result,stage:activeStageView}:null,[result,activeStageView]);
  const [timelineDirty,setTimelineDirty]=useState(false);
  const [requestBusy,setBusy]=useState(false),[error,setError]=useState(null),[notice,setNotice]=useState("");
  // 미적용 구간은 타임라인 내부에만 있으므로 결과를 교체하는 조작을 잠근다.
  const busy=requestBusy||timelineDirty;
  const [running,setRunning]=useState(false),[stops,setStops]=useState([]);
  const [needsStoryCheck,setNeedsStoryCheck]=useState(false);
  const [sceneSearchText,setSceneSearchText]=useState(""),[sceneOptionKey,setSceneOptionKey]=useState(initial.scene);
  const [sceneReplacement,setSceneReplacement]=useState(null),[loadedSceneInfo,setLoadedSceneInfo]=useState(null);
  const [currentWorkspaceData,setCurrentWorkspaceData]=useState(null);
  const [syncWorkspaceBusy,setSyncWorkspaceBusy]=useState(false);
  const currentDraftQueue=useRef(null),currentSceneOption=useRef(null),previewChangeTimer=useRef(null);
  const [savedDraftSnapshot,setSavedDraftSnapshot]=useState("");
  const loadError=useRef(null);
  useEffect(()=>{if(error?.area===storyErrorArea.load)loadError.current?.focus();},[error]);
  const requestNumber=useRef(0), editor=useRef(null), sceneReviewRef=useRef(null), sceneLoadRef=useRef(null);
  const draftSnapshot=JSON.stringify({source,facts,inputs:history,stops,scene:loadedSceneInfo});
  const isBrowserDraftSaved=draftSnapshot===savedDraftSnapshot;
  useEffect(()=>{
    const savedInWorkspace=currentWorkspaceData&&!currentWorkspaceData.saving&&!currentWorkspaceData.saveErrorMessage&&source===currentWorkspaceData.savedSceneSource;
    if(!timelineDirty&&(!currentWorkspaceData||isBrowserDraftSaved||savedInWorkspace))return;
    function confirmLeavingEditor(currentUnloadEvent){currentUnloadEvent.preventDefault();currentUnloadEvent.returnValue=true;}
    window.addEventListener("beforeunload",confirmLeavingEditor);
    return ()=>window.removeEventListener("beforeunload",confirmLeavingEditor);
  },[source,currentWorkspaceData,isBrowserDraftSaved,timelineDirty]);
  const {episode,setEpisode,episodes,data,error:episodeError,retry,loading}=useEpisode(initial.episode);
  const [mode,setMode]=useState(initial.mode),[scope,setScope]=useState(initial.scope),[route,setRoute]=useState("");
  const selection=scope===storyScope.episode?episode:scope;
  useEffect(()=>{
    const href=storySelectionUrl(location.href,selection);
    if(href!==location.href)window.history.replaceState(window.history.state,"",href);
  },[selection]);
  // 탭 안에서만 탐색 위치를 기억한다. 열린 대본과 실행 기록은 별도로 유지한다.
  const [positions]=useState(()=>new Map([[storyEpisode.defaultEpisode,{}],[episode,{}]]));
  function changeScope(key){
    if(scope===storyScope.episode){
      positions.get(episode).navigation={sceneSearchText,sceneOptionKey,route};
    }
    const special=key===storyScope.all||key===storyScope.special;
    if(key===storyScope.opening){
      setScope(key);
      switchMode(storyMode.review);
    }else if(special){
      setScope(key);
      if(mode===storyMode.review)switchMode(storyMode.edit);
    }else{
      if(!positions.has(key))positions.set(key,{});
      setScope(storyScope.episode);setEpisode(key);
    }
    const saved=positions.get(key)?.navigation;
    setSceneSearchText(saved?.sceneSearchText??"");
    chooseScene(key===storyScope.opening?key:saved?.sceneOptionKey??"");
    setRoute(saved?.route??"");
  }
  const reviewing=mode===storyMode.review,editing=mode===storyMode.edit;
  const playback=useRef(null),reviewTrigger=useRef(null);
  const sceneOptions=React.useMemo(()=>storyNavigationOptions(catalog,data?.scenes,scope,sceneSearchText),[catalog,data,scope,sceneSearchText]);
  const selectedSceneOption=sceneOptions.find(option=>option.key===sceneOptionKey);
  const scene=selectedSceneOption?.sceneId??"";
  const routes=[...new Set(data?.rows.filter(r=>r.scene===scene).map(r=>r.route))];
  const validRoute=routes.includes(route)?route:"";
  function chooseScene(key){
    reviewTrigger.current=null;
    setSceneReplacement(null);setSceneOptionKey(key);setRoute("");
  }
  function switchMode(next){
    setRunning(false);setSceneReplacement(null);setMode(next);
    if(next===storyMode.review&&reviewTrigger.current){
      const trigger=reviewTrigger.current;
      reviewTrigger.current=null;
      requestAnimationFrame(()=>{
        if(!trigger.isConnected)return;
        trigger.focus({preventScroll:true});
        trigger.scrollIntoView({block:"nearest"});
      });
    }
  }
  async function loadSelection(option){
    const data=await loadStoryScene(option);
    if(data){
      switchMode(storyMode.edit);
      requestAnimationFrame(()=>editor.current?.focus());
    }
  }

  function attachDraftWorkspace(sceneOption,sceneWorkspaceKey,initialWorkspaceData){
    currentSceneOption.current=sceneOption;
    currentDraftQueue.current=null;
    if(!initialWorkspaceData){setCurrentWorkspaceData(null);return;}
    const nextDraftQueue=createStoryDraftQueue(sceneWorkspaceKey,initialWorkspaceData,sendWorkspaceCommand,
      nextWorkspaceData=>{
        if(currentDraftQueue.current===nextDraftQueue)setCurrentWorkspaceData({...nextWorkspaceData,sceneWorkspaceKey});
      });
    currentDraftQueue.current=nextDraftQueue;
    setCurrentWorkspaceData({...initialWorkspaceData,sceneWorkspaceKey,savedSceneSource:initialWorkspaceData.source});
  }
  async function synchronizeDialogueWorkspace(currentSyncAction){
    const {sceneWorkspaceKey,baseRevision,editVersion,workspaceHash,managementId}=currentWorkspaceData;
    if(!window.confirm(managementId+" 원장 전체를 "+(currentSyncAction===storyWorkspaceAction.export?
      "검수 후보로 내보낼까요? 다른 장면의 저장분도 포함되고 게임 채택본은 유지됩니다.":
      "Git에서 가져올까요? 양쪽 변경이 다르면 중단합니다.")))return;
    setSyncWorkspaceBusy(true);
    setNotice("");setError(null);
    try{
      const nextWorkspaceData=await sendWorkspaceCommand({...sceneWorkspaceKey,baseRevision,editVersion,workspaceHash,action:currentSyncAction});
      if(currentSyncAction===storyWorkspaceAction.import){
        const nextSceneResult=await run([],null,facts,{sceneOption:currentSceneOption.current,workspaceResult:nextWorkspaceData});
        if(!nextSceneResult)return;
        setNotice(nextWorkspaceData.syncStatus===storySyncStatus.draft?"DEV 초안 변경분을 유지했습니다.":"Git 원장 대조를 마쳤습니다.");
      }else{
        setCurrentWorkspaceData(previous=>({...previous,...nextWorkspaceData}));
        setNotice(nextWorkspaceData.syncStatus===storySyncStatus.unchanged?"원장과 같습니다.":nextWorkspaceData.syncStatus+" 검수 후보를 기록했습니다.");
      }
    }catch(currentSyncError){
      setError({area:storyErrorArea.save,message:currentSyncError.message});
    }finally{setSyncWorkspaceBusy(false);}
  }
  function invalidate() {
    clearTimeout(previewChangeTimer.current);
    requestNumber.current++;
    setBusy(false);setRunning(false);setResult(null);setHistory([]);setError(null);setNotice("");setNeedsStoryCheck(true);
  }
  async function run(inputs=[],script=source,conditions=facts,{sceneOption,routeRequest,audit=false,restoredStops,seekStep,path,restoreSource=false,workspaceResult,fromTimeline=false}={}) {
    if(timelineDirty&&!fromTimeline)return;
    clearTimeout(previewChangeTimer.current);
    if(sceneOption&&currentWorkspaceData?.saving){
      setError({area:storyErrorArea.load,message:"현재 장면 저장이 끝나면 다시 불러오세요."});return;
    }
    if(syncWorkspaceBusy&&!workspaceResult)return;
    const id=++requestNumber.current;
    const errorArea=sceneOption ? storyErrorArea.load : storyErrorArea.preview;
    setBusy(true);setError(null);setNotice("");
    try {
      let parsedFacts;
      try {parsedFacts=parseStoryPreviewFacts(conditions);}
      catch(problem){
        setError({area:storyErrorArea.facts,message:problem instanceof SyntaxError?"검수 조건의 JSON 문법을 확인하세요.":problem.message});
        return;
      }
      const sceneWorkspaceKey=sceneOption&&sceneOption.sceneId!==storyScope.opening?{
        sceneId:sceneOption.sceneId,kind:sceneOption.rehearsal?storyWorkspaceKind.rehearsal:sceneOption.draft?storyWorkspaceKind.preview:storyWorkspaceKind.registered,
      }:null;
      if(sceneWorkspaceKey){
        workspaceResult??=await sendWorkspaceCommand({...sceneWorkspaceKey,action:storyWorkspaceAction.open});
        if(id!==requestNumber.current)return;
        script=workspaceResult.source;
      }
      const revision=sceneOption
        ? previewRevision(sceneWorkspaceKey,workspaceResult)
        : previewRevision(currentWorkspaceData?.sceneWorkspaceKey,currentWorkspaceData);
      async function preview(entries,target){
        if(id!==requestNumber.current)throw Error("검수가 취소됐습니다.");
        const response=await fetch(managementRequestPaths.storyPreview,{
          method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({previewRevision:revision,sceneId:sceneOption?.sceneId,routeRequest,audit,seekStep:target,draft:sceneOption?.draft,
            rehearsal:sceneWorkspaceKey?undefined:sceneOption?.rehearsal,source:script===null?undefined:script,facts:parsedFacts,inputs:entries}),
        });
        return readStoryPreviewResult(response);
      }
      let data=await preview(inputs,seekStep);
      if(id!==requestNumber.current)return;
      if(seekStep){
        if(path)data=await followPlaybackPath(data,path,preview,inputChoices);
        if(id!==requestNumber.current)return;
        if(!Array.isArray(data.inputs)||data.cursor!==seekStep)throw Error("서버의 검수 위치와 입력 기록을 확인하세요.");
      }
      // 교체 상태는 서버가 새 장면을 검사한 뒤에만 반영한다.
      if(sceneOption){
        attachDraftWorkspace(sceneOption,sceneWorkspaceKey,workspaceResult);
        setLoadedSceneInfo({id:data.header.sceneId,title:data.header.title,kind:sceneOption.kind,key:sceneOption.key});
        setFacts(conditions);select("");setStops([]);setRunning(false);
        setNotice(`${sceneOption.label} 장면을 불러왔습니다.`);
      }
      if(sceneOption||restoreSource||routeRequest||script===null||typeof script==="object")setSource(data.source);
      if(!sceneOption&&currentDraftQueue.current){
        currentDraftQueue.current.submit(data.source);
      }
      if(seekStep){
        inputs=data.inputs;
        select(seekStep);setNotice(seekStep+" · 검수 입력 "+inputs.length+"개 재생");
      }
      if(seekStep||!data.mapViews?.some(item=>item.mapId===selectedMapId)||sceneOption)setSelectedMapId("");
      setBlocked(!!data.stage);setHistory(inputs);setResult(data);setNeedsStoryCheck(false);
      if((restoredStops??stops).includes(data.cursor)||data.view.status!==storyStatus.WAIT_ANIMATION||data.view.children)setRunning(false);
      return data;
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
        const savedDraft=JSON.parse(currentStoryIds(savedText));
        if(typeof savedDraft?.source!=="string"||typeof savedDraft.facts!=="string")throw new Error();
        const savedInputs=Array.isArray(savedDraft.inputs)?savedDraft.inputs:[];
        const savedStops=Array.isArray(savedDraft.stops)?savedDraft.stops:[];
        const savedScene=savedDraft.scene??null;
        const restoredSource=restoreStoryPortraits(savedDraft.source);
        setSource(restoredSource);setFacts(savedDraft.facts);setHistory(savedInputs);setStops(savedStops);setLoadedSceneInfo(savedScene);
        setSavedDraftSnapshot(JSON.stringify({source:savedDraft.source,facts:savedDraft.facts,inputs:savedInputs,stops:savedStops,scene:savedScene}));
        setNeedsStoryCheck(true);
        run(savedInputs,restoredSource,savedDraft.facts,{restoredStops:savedStops});
        if(restoredSource!==savedDraft.source)setNotice("이전 초안의 참조를 갱신했습니다. 브라우저에 초안을 저장하면 갱신한 내용을 유지합니다.");
      } else loadStoryScene(buildStorySceneOptions([],"")[0]);
    } catch {setError({area:storyErrorArea.load,message:"브라우저에 저장한 초안을 읽을 수 없습니다. 오프닝이나 다른 장면을 직접 불러오세요."});}
    return ()=>{requestNumber.current++;clearTimeout(previewChangeTimer.current);currentDraftQueue.current=null;};
  },[]);
  useEffect(()=>{if(sceneReplacement)sceneReviewRef.current?.focus();},[sceneReplacement]);

  function loadStoryScene(sceneOption) {
    const conditions=sceneOption.sceneId===storyScope.opening?defaultOpeningFacts:JSON.stringify(sceneOption.facts??{});
    return run([],null,conditions,{sceneOption,audit:!!sceneOption.rehearsal});
  }
  function closeSceneReview() {
    setSceneReplacement(null);
    const trigger=sceneReplacement?.trigger??sceneReplacement?.reloadTrigger;
    (trigger?.isConnected?trigger:sceneLoadRef.current)?.focus();
  }
  function saveBrowserDraft() {
    try {
      localStorage.setItem(storyDraftStorageKey,draftSnapshot);
      setSavedDraftSnapshot(draftSnapshot);setNotice("이 브라우저에 검수 상태와 대본 사본을 저장했습니다.");
      if(error?.area===storyErrorArea.save)setError(null);
    } catch {setError({area:storyErrorArea.save,message:"초안을 저장할 수 없습니다. 브라우저 저장 공간을 확인하거나 장면 대본 YAML을 내려받으세요."});}
  }
  function step(event,value) {
    run([...history,{step:result.cursor,event,value}]);
  }
  useEffect(()=>{
    if(!active||!running||busy||!result)return;
    const timer=setTimeout(()=>step(storyInput.shown),getStoryPreviewTiming(result.view).durationMs);
    return ()=>clearTimeout(timer);
  },[active,busy,running,result]);
  function apply(changes,preserveStoryHistory=false){
    return applyStoryChanges(changes,preserveStoryHistory,false);
  }
  function applyTimeline(changes){
    return applyStoryChanges(changes,false,true);
  }
  function applyStoryChanges(changes,preserveStoryHistory,fromTimeline){
    setRunning(false);
    return run(changes.stage||preserveStoryHistory?history:[],{...result.header,...(result.field?{field:result.field}:{}),...(result.stage?{stage:result.stage}:{}),steps:result.steps,...changes},facts,{fromTimeline});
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

  async function openEpisodeScene(sceneId,step,play,trigger,branch){
    const option=scene===sceneId?selectedSceneOption:sceneOptions.find(item=>item.sceneId===sceneId);
    const same=result?.header.sceneId===sceneId&&!needsStoryCheck&&loadedSceneInfo?.kind!=="게임 검수본"&&
      (!loadedSceneInfo?.key||loadedSceneInfo.key===option?.key);
    if(!same&&(!option||option.missing)){setError({area:storyErrorArea.load,message:"장면 목록에서 해당 장면을 찾지 못했습니다."});return;}

    if(!same&&trigger&&(source||facts!==defaultOpeningFacts)){
      setSceneReplacement({...option,trigger,step,play,branch,label:option.label+" · "+(step??"장면 처음")});
      return;
    }
    const seekStep=play?step??undefined:undefined;
    let path;
    if(seekStep&&branch){
      try{path=playbackPath(data.rows,sceneId,branch,seekStep);}
      catch(error){setError({area:storyErrorArea.load,message:error.message});return;}
    }
    const opened=same&&!play?result:await run([],same?source:null,same?facts:sceneId===storyScope.opening?defaultOpeningFacts:JSON.stringify(option.facts??{}),
      {sceneOption:same?undefined:option,seekStep,path});
    if(!opened)return;
    reviewTrigger.current=trigger??sceneReplacement?.trigger;
    switchMode(play?storyMode.play:storyMode.edit);
    if(play&&sceneId===storyScope.opening&&opened.view.status===storyStatus.WAIT_ANIMATION&&!opened.view.children&&
      !opened.stage&&!(same&&stops.includes(opened.cursor)))setRunning(true);
    select(step??opened.cursor);
    requestAnimationFrame(()=>{
      if(play){playback.current?.focus();return;}
      editor.current?.scrollIntoView({block:"center"});
      focusStorySource(findStorySourceLocation(opened.source,step??opened.cursor));
    });
  }
  const current=result?.view;
  const activeStep=result?.steps.find(step=>step.id===result.cursor);
  const editStep=result?.steps.find(item=>item.id===selected)||activeStep;
  const currentSceneId=result?.header.sceneId??loadedSceneInfo?.id;
  const currentSceneTitle=result?.header.title??loadedSceneInfo?.title;
  return <article className="generator-page-common story-workbench">
    <header><h1>캐릭터 스토리 편집기</h1>{picker}
      {reviewing?<p>장면과 경로를 고른 뒤 대사를 선택해 검수하거나 해당 단계부터 재생하세요.</p>:<>
      <p>장면을 편집하고 검수합니다. 초안 저장과 검수 입력은 서버 원본·캐릭터 진행·보상을 변경하지 않습니다.</p>
      <div className="story-toolbar">
        <strong>열린 대본 · {[currentSceneId,currentSceneTitle].filter(Boolean).join(" · ")||"장면 미확인"}</strong>
        <span>{loadedSceneInfo?.kind??(source?"브라우저 초안":"장면을 불러오세요")}</span>
        {source&&<span>{isBrowserDraftSaved?"브라우저에 저장됨":"현재 작업 내용이 브라우저에 저장되지 않음"}</span>}
      </div>
      </>}
    </header>
    <GeneratorSectionCard title="편집기 변경 기록" summary="업데이트 내역"><div className="assistant-markdown"><Markdown>{storyChangelog}</Markdown></div></GeneratorSectionCard>
    <GeneratorSectionCard title="사용설명서" summary="사용 방법과 제한 사항"><div className="assistant-markdown"><Markdown>{storyUsage}</Markdown></div></GeneratorSectionCard>
    <section className="story-workbench-panel" aria-label="장면 탐색">
      <h2>장면 탐색</h2>
      <div className="story-scene-picker">
        <label>에피소드<select disabled={timelineDirty} value={selection} onChange={e=>changeScope(e.target.value)}>
          <option value={storyScope.opening}>오프닝</option>
          {Object.entries(episodes??{[episode]:""}).map(([id,title])=><option key={id} value={id}>{storyLabel(id)} {title}</option>)}
          <option value={storyScope.all}>전체 대본</option><option value={storyScope.special}>오프닝 · 초안 · 검수본</option>
        </select></label>
        {scope!==storyScope.opening&&<><label>장면 검색<input type="search" value={sceneSearchText} placeholder="장면 ID 또는 제목" onChange={e=>{setSceneSearchText(e.target.value);chooseScene("");}}/></label>
        <label>탐색 장면<select value={selectedSceneOption?.key??""} onChange={e=>chooseScene(e.target.value)}>
          <option value="">{sceneSearchText.trim()?"검색 결과 "+sceneOptions.length+"건":scope===storyScope.episode?"모든 장면":"장면 선택"}</option>
          {sceneOptions.map(option=><option key={option.key} value={option.key}>{option.label}</option>)}
        </select></label>
        </>}
        {scope===storyScope.episode&&<label>검수 경로<select disabled={!scene} value={validRoute} onChange={e=>setRoute(e.target.value)}>
          <option value="">{scene?"모든 경로":"먼저 장면을 선택하세요"}</option>
          {routes.map(r=><option key={r}>{r}</option>)}
        </select></label>}
        {!reviewing&&<button ref={sceneLoadRef} disabled={busy||running||!selectedSceneOption||selectedSceneOption.missing}
          onClick={()=>source||facts!==defaultOpeningFacts?setSceneReplacement(selectedSceneOption):loadSelection(selectedSceneOption)}>대본 불러와 편집</button>}
      </div>
      {!reviewing&&<p>탐색은 열린 대본을 바꾸지 않습니다. {scope===storyScope.episode?"단계부터 재생하면 선택한 검수 경로를 따릅니다. 게임 검수본은 ‘오프닝 · 초안 · 검수본’에서 여세요.":scope===storyScope.opening||scene===storyScope.opening?"검수에서 삽화를 확대하거나 원하는 단계부터 재생할 수 있습니다.":"검수를 누르면 직전 에피소드로 돌아갑니다."}</p>}
      {!!sceneSearchText.trim()&&!sceneOptions.length&&<p role="status">검색 결과가 없습니다. 검색어를 지우거나 장면 ID를 확인하세요.</p>}
      {selectedSceneOption?.missing&&<p role="status">이 장면의 대본이 콘텐츠 목록에 없습니다.</p>}
      {scope===storyScope.episode&&!data&&(episodeError?<p role="alert">{episodeError} <button onClick={retry}>다시 시도</button></p>:<p role="status">경로표와 대본을 읽고 있습니다…</p>)}
      {requestBusy&&<p role="status">현재 작업이 끝나면 모드를 바꿀 수 있습니다.</p>}
      {timelineDirty&&<p role="status">타임라인 변경을 적용하거나 수정 취소하면 장면과 모드를 바꿀 수 있습니다.</p>}
      <SegmentedControl label="작업 모드" value={mode} options={[
        {value:storyMode.review,label:"검수",disabled:busy},
        {value:storyMode.edit,label:"편집",disabled:busy},
        {value:storyMode.play,label:"재생",disabled:busy},
      ]} onChange={id=>{
        if(id===storyMode.review&&scope!==storyScope.episode&&scope!==storyScope.opening){
          changeScope(scene===storyScope.opening?storyScope.opening:episode);
        }
        switchMode(id);
      }}/>
      {!reviewing&&<p>현재 {editing?"편집":"재생"} 대상 · {currentSceneId} {currentSceneTitle}</p>}
      {catalogError&&<p role="alert">장면 목록: {catalogError} 콘텐츠 API 연결을 확인한 후 다시 시도하세요.</p>}
      {sceneReplacement&&<ReviewLayout ref={sceneReviewRef} label="장면 교체 확인" className="story-replace-review">
        <p><strong>{sceneReplacement.label}</strong>으로 교체하면 열린 대본·조건·검수 위치와 중단점을 초기화합니다. {isBrowserDraftSaved?"브라우저에 저장한 초안은 덮어쓰지 않습니다.":"저장하지 않은 내용을 남기려면 취소한 뒤 편집 모드에서 초안을 저장하거나 대본을 내보내세요."}</p>
        <ReviewActions>
          <button disabled={busy||running||syncWorkspaceBusy||currentWorkspaceData?.saving} onClick={()=>{closeSceneReview();
            if(sceneReplacement.trigger)openEpisodeScene(sceneReplacement.sceneId,sceneReplacement.step,sceneReplacement.play,undefined,sceneReplacement.branch);
            else loadSelection(sceneReplacement);}}>교체하고 불러오기</button>
          <button onClick={closeSceneReview}>취소</button>
        </ReviewActions>
      </ReviewLayout>}
      {error?.area===storyErrorArea.load&&<p role="alert" tabIndex={-1} ref={loadError}>장면 불러오기: {error.message}{source&&" 기존 대본과 검수 위치는 바뀌지 않았습니다."}</p>}
    </section>
    {!reviewing&&<section className="story-workbench-panel" aria-label="검사와 초안 작업">
      <StoryDraftPanel workspace={currentWorkspaceData} source={source} busy={requestBusy||running} timelineDirty={timelineDirty} syncing={syncWorkspaceBusy}
        onRetry={()=>run()} onSync={synchronizeDialogueWorkspace}
        onReload={event=>setSceneReplacement({...currentSceneOption.current,reloadTrigger:event.currentTarget})}/>
      {!currentWorkspaceData&&source&&<p>브라우저에서만 편집 중입니다. DEV DB에 저장하려면 등록 장면·초안·검수본을 목록에서 여세요. 오프닝은 별도 파일입니다.</p>}
      <div className="story-toolbar">
        <button disabled={busy||!source.trim()} onClick={()=>{setRunning(false);run();}}>검사 후 처음부터</button>
        <button disabled={!source||timelineDirty} onClick={saveBrowserDraft}>브라우저에 초안 저장</button>
        <button disabled={!source||timelineDirty} onClick={()=>{const link=document.createElement("a");link.href=URL.createObjectURL(new Blob([source],{type:"text/yaml"}));link.download="story.yaml";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);}}>장면 대본 YAML 내보내기</button>
      </div>
      <p role="status">{requestBusy?"검수 요청 처리 중…":timelineDirty?"타임라인 변경을 적용하거나 수정 취소한 뒤 검사·저장·내보내기를 진행하세요.":!source.trim()?"장면을 불러오거나 대본을 입력하면 검사할 수 있습니다.":needsStoryCheck||!result?"재검사 필요 · 대본 또는 조건을 확인한 뒤 ‘편집’에서 ‘검사 후 처음부터’를 실행하세요.":error?.area===storyErrorArea.preview?"요청 실패 · 마지막으로 성공한 검수 위치를 표시합니다.":"검사 완료 · 단계별로 검수할 수 있습니다."}{notice&&<> · {notice}</>}</p>
    </section>}
    {reviewing&&currentWorkspaceData?.saveErrorMessage&&<p role="alert">{currentWorkspaceData.saveErrorMessage} 편집 모드에서 다시 저장하세요.</p>}
    {error?.area===storyErrorArea.save&&<p role="alert">{error.message}</p>}
    {error?.area===storyErrorArea.preview&&(!error.location||!editing)&&<p role="alert">{error.message}</p>}
    {!editing&&error?.area===storyErrorArea.facts&&<p role="alert">{error.message} 편집에서 검수 조건을 수정하세요.</p>}
    {scope===storyScope.opening&&<section hidden={!reviewing} className="story-workbench-panel" aria-label="오프닝 검수">
      <OpeningReview current={currentSceneId===storyScope.opening?result:null} stale={currentSceneId===storyScope.opening&&needsStoryCheck}
        busy={busy||running} openScene={openEpisodeScene}/>
    </section>}
    <section hidden={!reviewing||scope!==storyScope.episode} className="story-workbench-panel" aria-label="에피소드 검수">
      {scope===storyScope.episode&&data&&<EpisodeReview key={episode} refresh={retry} refreshing={loading} refreshError={episodeError} position={positions.get(episode)} active={active&&reviewing} {...{episode,data,scene,apply}} route={validRoute} search={sceneSearchText} matches={sceneOptions.map(o=>o.sceneId)}
        restore={text=>run(history,text,facts,{restoreSource:true})} openScene={openEpisodeScene} busy={busy||running} result={needsStoryCheck||loadedSceneInfo?.kind==="게임 검수본"?null:result}/>}
    </section>
    <div hidden={reviewing}>
    <div hidden={!editing}>
    {result&&<StoryConnections key={result.digest} result={result} busy={busy||running} apply={apply} select={locate}
      seek={async seekStep=>{if(await run([],source,facts,{seekStep})){switchMode(storyMode.play);requestAnimationFrame(()=>playback.current?.focus());}}}/>}
    <div className="story-columns">
      <section><h2>장면 대본</h2><textarea ref={editor} spellCheck={false} aria-label="장면 대본 YAML" aria-invalid={!!error?.location} aria-describedby={error?.location?"story-yaml-error":undefined} value={source} readOnly={syncWorkspaceBusy||timelineDirty} onChange={e=>{
        const nextSceneSource=e.target.value;
        invalidate();setSource(nextSceneSource);
        if(currentDraftQueue.current&&nextSceneSource.trim()){
          previewChangeTimer.current=setTimeout(()=>run([],nextSceneSource,facts),300);
        }
      }}/>
        {error?.location&&<div id="story-yaml-error"><p role="alert">{error.message}</p><button onClick={()=>focusStorySource(findStorySourceLocation(source,undefined,error.location.line,error.location.column))}>YAML {error.location.line}행으로 이동</button></div>}
        <label>검수 조건 (JSON)<textarea readOnly={timelineDirty} aria-invalid={error?.area===storyErrorArea.facts} aria-describedby={error?.area===storyErrorArea.facts?"story-facts-error":undefined} value={facts} onChange={e=>{const value=e.target.value;invalidate();setFacts(value);try{parseStoryPreviewFacts(value);}catch(problem){setError({area:storyErrorArea.facts,message:problem instanceof SyntaxError?"검수 조건의 JSON 문법을 확인하세요.":problem.message});}}}/></label>
        {error?.area===storyErrorArea.facts&&<p id="story-facts-error" role="alert">{error.message}</p>}
      </section>
      <section><h2>단계와 연결</h2><p>단계 이름을 누르면 대본에서 해당 단계를 찾습니다.</p>
        {!result&&<p>검사를 마치면 단계와 분기가 표시됩니다.</p>}
        {result?.steps.map(item=><div className="story-node" key={item.id} aria-current={result.cursor===item.id?"step":undefined}>
          <ToggleSwitch className="story-breakpoint" label={item.id+" 중단점"} checked={stops.includes(item.id)} onChange={checked=>setStops(old=>checked ? [...old.filter(key=>key!==item.id),item.id] : old.filter(key=>key!==item.id))}><span aria-hidden="true">중단점 {stops.includes(item.id)?"켜짐":"꺼짐"}</span></ToggleSwitch>
          <button onClick={()=>locate(item.id)}><b>{item.id}</b> · {item.op}<small>{[result.cursor===item.id&&"검수 위치",editStep===item&&"편집 대상"].filter(Boolean).join(" · ")}</small><small>{[item.next,item.nextScene,item.victory,item.defeat,item.escape,item.fallback,...(item.options||item.cases||[]).map(o=>o.next)].filter(Boolean).join(" · ")||"종료"}</small></button>
        </div>)}
      </section>
      <section><h2>단계 편집</h2>
        {result?<>
          {result.header.requires&&<details><summary>장면 시작 조건</summary>
            <StepForm key={result.digest} step={{id:result.header.sceneId,op:"requires",requires:result.header.requires}} busy={busy} apply={({requires})=>apply({requires})}/>
          </details>}
          {editStep&&<StepForm key={result.digest+editStep.id} step={editStep} busy={busy} apply={updated=>apply({steps:result.steps.map(item=>item===editStep?updated:item)})}/>}
        </>:<p>대본을 검사하면 단계별 편집 양식이 표시됩니다.</p>}
      </section>
    </div>
    </div>
    <div hidden={editing} className="story-columns story-playback">
      <section><h2 ref={playback} tabIndex={-1}>재생 디버거</h2>
        {!result?<p>대본을 검사하면 현재 명령과 가능한 입력이 표시됩니다.</p>:<>
          <p role="status"><strong>{result.cursor||"종료"} · {running?"연출 연속 재생 중":storyPlaybackLabels[current.status]??current.status}</strong>{!running&&stops.includes(result.cursor)&&" · 중단점이 설정된 단계"}</p>
          {result.stage&&blocked&&<p>필드가 로딩 또는 재생 중이거나 검수 준비가 되지 않았습니다. 아래 필드 검수 상태를 확인하세요.</p>}
          <StoryPreviewPage key={[result.header.sceneId,result.cursor,current.requestId].join("/")} view={current}/>
          <div className="story-toolbar">{inputChoices(current).map(([label,event,value])=><button key={label+value} disabled={busy||running||(result.stage&&blocked)} onClick={()=>step(event,value)}>{label}</button>)}
          {[storyStatus.WAIT_ANIMATION,storyStatus.WAIT_INPUT].includes(current.status)&&current.skippable!==false&&!current.children?.some(c=>c.skippable===false)&&<button disabled={busy||running||(result.stage&&blocked)} onClick={()=>step(storyInput.skip)}>연출 생략</button>}
          {!result.stage&&current.status===storyStatus.WAIT_ANIMATION&&!current.children&&<button disabled={busy} onClick={()=>setRunning(value=>!value)}>{running?"일시정지":"연출 연속 재생"}</button>}
          <button disabled={!history.length||busy||running} onClick={()=>run(history.slice(0,-1))}>이전 입력</button></div>
          {!history.length&&<small>첫 단계입니다. 입력을 진행한 뒤 되감을 수 있습니다.</small>}
          <h3>현재 명령</h3><pre>{JSON.stringify(activeStep,null,2)}</pre>
          <h3>실행 기록 · {history.length}</h3><p>이전 입력이나 기록을 선택하면 검수 위치만 되감습니다. 대본은 바뀌지 않습니다.</p><div className="story-toolbar">{history.map((entry,index)=><button disabled={busy||running} key={index} onClick={()=>run(history.slice(0,index))}>{index+1}. {entry.step} · {entry.value||entry.event}</button>)}</div>
        </>}
      </section>
    </div>
    {result?.mapViews?.length>0&&<section className="story-workbench-panel">
      <label>검수 지도 <select value={selectedMapId} disabled={busy||running} onChange={event=>setSelectedMapId(event.target.value)}>
        <option value="">진행 위치 따라가기</option>
        {result.mapViews.map(item=><option key={item.mapId} value={item.mapId}>{item.mapKind===storyMapKind.town?"마을":"야외필드"} · {item.mapId} · 지점 {Object.keys(item.anchors).length}개</option>)}
      </select></label>
    </section>}
    {activeStageView&&<StoryStage mode={mode} key={activeStageView.mapId} result={stageResult} history={history} apply={apply} busy={busy} blocked={setBlocked}
      audit={()=>run(history,source,facts,{audit:true})}
      requestRoute={request=>run(history,source,facts,{routeRequest:request})}
      advance={()=>current.children?run([...history,...current.children.map(child=>({step:result.cursor,event:storyInput.child,value:child.id}))]):step(storyInput.shown)}/>}
    <div hidden={!editing}>
    {result?.field&&<StoryBindings result={result} busy={busy||running} apply={apply}/>}
    {result&&<StoryTimeline result={result} busy={requestBusy||running||syncWorkspaceBusy} apply={applyTimeline}
        dirty={timelineDirty} setDirty={setTimelineDirty}/>}
    </div>
    </div>
  </article>;
}
