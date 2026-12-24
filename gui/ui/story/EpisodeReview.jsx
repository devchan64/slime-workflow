import {writeClipboardText} from "../../clipboardWrite.mjs";
import {storySpeakerName} from "../../storyEditorState.mjs";
import StoryImage,{ImageRevision} from "./StoryImage.jsx";
import React,{useEffect,useLayoutEffect,useMemo,useRef,useState} from "react";
import {readEpisodeResponse,storyLabel,matchesStoryImage,reviewKind,productionRequest,choiceDisplay,currentReviewAssets,readNotes,needsIllustration,groups,routeKey,screenKey,screenLabel,displayScreenFor,screens,reviewStep,changePictures} from "./episode.mjs";

const kinds=["유지 확인","연결 수정","재생성","신규 제작","보완 선택"];
const states=["미검토","작업 대기","수정 완료","검수 완료","보류"];

function CopyLabel({value,label=value,kind}){
  const [message,setMessage]=useState("");
  const timer=useRef();
  useEffect(()=>()=>clearTimeout(timer.current),[]);
  async function copy(){
    clearTimeout(timer.current);
    setMessage("복사 중");
    try{
      await writeClipboardText(value);
      setMessage(label===value?"복사됨":value+" 복사됨");
    }catch{
      setMessage("복사 실패 · 클립보드 권한을 확인하세요.");
    }
    timer.current=setTimeout(()=>setMessage(""),3000);
  }
  return <>
    <button type="button" className="episode-copy" title={kind+" 복사 · "+value} aria-label={label===kind+" 복사"?label+" · "+value:label+" · "+kind+" 복사"}
      disabled={message==="복사 중"} onClick={copy}>{label}</button>
    <span role="status">{message}</span>
  </>;
}

function RefreshButton({title,label,disabled,onClick}){
  return <button type="button" title={title} aria-label={label} disabled={disabled} onClick={onClick}>
    <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 4v6h-6M21 10a9 9 0 1 0 0 5"/>
    </svg>
  </button>;
}

function download(name,value){
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:"application/json"}));
  link.download=name+".json";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}

export function useEpisode(initial){
  const [episode,setEpisode]=useState(initial),[retry,reload]=useState(null);
  const [loading,setLoading]=useState(false);
  const [data,setData]=useState(null),[error,setError]=useState("");
  useEffect(()=>{
    const controller=new AbortController();
    setError("");
    setLoading(true);
    fetch("/management/assistant/story-episode/"+episode,{signal:controller.signal,cache:"no-store"})
      .then(async response=>{
        const value=await readEpisodeResponse(response,episode,!data);
        if(controller.signal.aborted)return;
        if(value===null){
          setEpisode("CS-GARAM-EP01");
          return;
        }
        const revision=Date.now();
        setData(previous=>({...value,episode,revision:retry?.imageOnly&&previous?.episode===episode
          ?previous.revision:retry?revision:0}));
      }).catch(e=>{if(!controller.signal.aborted)setError(e instanceof TypeError?episode+" · 관리 서버에 연결할 수 없습니다. 연결을 확인하고 다시 시도하세요.":e.message);})
      .finally(()=>{if(!controller.signal.aborted)setLoading(false);});
    return ()=>controller.abort();
  },[episode,retry]);
  return {episode,setEpisode,loading,episodes:data?.episodes??{[episode]:"","CS-GARAM-EP01":""},data:data?.episode===episode?data:null,error,retry:(imageOnly=false)=>reload({imageOnly:imageOnly===true})};
}

export default function EpisodeReview({refresh,refreshing,refreshError,episode,position,active,data,scene,route,search,matches,openScene,busy,result,apply,restore}){
  const {assets,rows,scenes}=data;
  const [revisions,setRevisions]=useState({});
  function refreshImage(asset){
    refresh(true);
    const revision=Date.now();
    setRevisions(previous=>({...previous,[asset]:revision}));
  }
  const storage="story-review-v1/"+episode;
  const reader=useRef(null);
  const display=useMemo(()=>displayScreenFor(rows),[rows]);
  const all=useMemo(()=>screens(rows),[rows]);
  const {questions,branchNumber}=useMemo(()=>choiceDisplay(all),[all]);
  const [recorded,setNotes]=useState(()=>{
    try{return readNotes(localStorage.getItem(storage)??localStorage.getItem(storage.replace("/CS-GARAM-EP","/MS-S01-EP"))??"{}",all,assets);}catch{return null;}
  });
  const [message,setMessage]=useState(""),[undo,setUndo]=useState(null);
  const [error,setError]=useState("");
  const [filter,setFilter]=useState(position.filter??""),[selected,select]=useState(position.selected??""),[zoom,setZoom]=useState("");
  const [panel,setPanel]=useState(position.panel??"");
  const [branches,setBranches]=useState(position.branches??{});
  function toggleLine(key){
    setPanel("");
    select(selected===key?"":key);
    if(selected!==key)requestAnimationFrame(()=>{
      document.getElementById(key)?.scrollIntoView({block:"nearest"});
    });
  }
  const dialog=useRef(null);
  const routes=useMemo(()=>[...new Set(rows.map(routeKey))],[rows]);
  const criteria=JSON.stringify([scene,route,filter,search]);
  useLayoutEffect(()=>{
    Object.assign(position,{filter,selected,panel,branches});
  },[filter,selected,panel,branches,position]);
  useLayoutEffect(()=>{
    if(!active)return;
    const panel=reader.current;
    const top=panel.getBoundingClientRect().top;
    const offset=position.criteria===criteria?position.top??0:0;
    position.criteria=criteria;
    // 목록 위의 탐색 도구를 보고 있을 때는 페이지를 아래로 당기지 않는다.
    if(offset>0||top<0)window.scrollBy(0,top+offset);
    function remember(){
      if(panel.clientHeight)position.top=Math.max(0,-panel.getBoundingClientRect().top);
    }
    remember();
    window.addEventListener("scroll",remember,{passive:true});
    return ()=>window.removeEventListener("scroll",remember);
  },[active,criteria,position]);
  useEffect(()=>{
    const panel=reader.current;
    if(!panel)return;
    const controls=panel.querySelector(".episode-controls");
    const observer=new ResizeObserver(()=>panel.style.setProperty("--controls",controls.offsetHeight+"px"));
    observer.observe(controls);
    return ()=>observer.disconnect();
  },[]);
  const notes=useMemo(()=>currentReviewAssets(recorded??{},assets),[recorded,assets]);
  function save(changes,record=true){
    if(!recorded)return;
    setMessage("");
    const next={...notes};
    for(const [key,patch] of changes){
      const previous=next[key]||{};
      const {log=[],...snapshot}=previous;
      next[key]={...snapshot,...patch,log:record?[...log,{at:new Date().toISOString(),...snapshot}]:log};
    }
    try{localStorage.setItem(storage,JSON.stringify(next));setNotes(next);setError("");}
    catch{setError("브라우저 저장 공간이 부족해 변경을 저장하지 못했습니다.");}
  }
  function undoNote(key){
    const next={...notes};
    const log=notes[key].log.slice();
    const {at,...before}=log.pop();
    if(notes[key].memo!==undefined)before.memo=notes[key].memo;
    if(!log.length&&!Object.keys(before).length)delete next[key];
    else next[key]={...before,log};
    try{localStorage.setItem(storage,JSON.stringify(next));setNotes(next);setMessage("");setError("");}
    catch{setError("검수 기록을 복원하지 못했습니다.");}
  }
  const status=r=>notes[screenKey(r)]?.status||states[0];
  const kind=r=>reviewKind(notes[screenKey(r)]);
  const ordered=route?rows.filter(r=>r.scene===scene&&r.route===route)
    .map(r=>all.find(x=>x.scene===scene&&x.screen===r.screen&&x.asset===r.asset)):all;
  const visible=ordered.filter(r=>(!search.trim()||matches.includes(r.scene))&&(!scene||r.scene===scene)&&(!route||r.routes.includes(route))
    &&(!filter||(filter==="판정만"?kind(r):filter===kind(r)||filter===status(r))));
  const blocks=groups(visible,notes,episode);
  const battles=visible.filter(r=>r.battle);
  const marked=visible.filter(kind);
  const rowsByScene=useMemo(()=>{
    const counts=new Map();
    for(const path of routes){
      const id=path.split("/")[0];
      counts.set(id,(counts.get(id)||0)+1);
    }
    return counts;
  },[routes]);
  const starts=new Set();
  const labels=new Map();
  let previous;
  for(const row of visible){
    starts.add(row.scene);
    if(!route&&(previous?.scene!==row.scene||row.routes.join()!==previous.routes.join())){
      const count=rowsByScene.get(row.scene);
      if(row.routes.length<count){
        const number=branchNumber(row);
        labels.set(row,(number?"선택 "+number:"분기")+" · "+row.routes.join(", "));
      }
      else if(previous?.scene===row.scene)labels.set(row,"공통 진행");
    }
    previous=row;
  }
  function jump(delta){
    const index=marked.findIndex(r=>screenKey(r)===selected);
    const row=marked[index<0?(delta>0?0:marked.length-1):(index+delta+marked.length)%marked.length];
    setPanel("review");
    select(screenKey(row));
    requestAnimationFrame(()=>{
      const target=document.getElementById(screenKey(row));
      target?.querySelector("button[aria-expanded]")?.focus({preventScroll:true});
      target?.scrollIntoView({block:"start"});
    });
  }
  const changes=all.filter(r=>notes[screenKey(r)]?.asset&&r.scene===result?.header.sceneId&&(!scene||scene===r.scene))
    .map(r=>({screen:r.screen,asset:notes[screenKey(r)].asset}));
  async function commit(){
    setMessage("");
    try{
      const checked=await apply({field:changePictures(result.field,changes,episode,assets)},true);
      if(checked){
        setUndo({after:checked,source:result.source,notes});
        setMessage(checked.header.sceneId+" 대본 초안에 적용했습니다. 원본은 유지됩니다.");
      }
      setError("");
    }
    catch(e){setError(e.message);}
  }
  return <ImageRevision.Provider value={{episode:data.revision,images:revisions}}><div ref={reader} className="episode-reader">
    <div className="story-toolbar">
        <span>{all.length}화면 · 삽화 {new Set(all.map(r=>r.asset).filter(Boolean)).size}점 · {routes.length}경로 · 과거 권고 {data.archiveUnavailable?"조회 불가":all.filter(r=>r.prior).length+"건"} · 검수 완료 {all.filter(r=>status(r)==="검수 완료").length}건</span>
        <button disabled={!recorded} onClick={()=>download(episode,{episode,notes})}>검수 기록 내보내기</button>
      </div>
    <div className="episode-controls">
      <div className="story-toolbar">
        <select aria-label="판정 필터" value={filter} onChange={e=>setFilter(e.target.value)}>
          <option value="">전체 보기</option>{["판정만",...kinds,...states].map(x=><option key={x}>{x}</option>)}
        </select>
        {starts.size>1&&<select aria-label="장면 바로가기" value="" onChange={e=>{
          const heading=document.getElementById("review-"+e.target.value);
          heading?.focus({preventScroll:true});
          heading?.scrollIntoView({block:"start"});
        }}>
          <option value="" disabled>장면 바로가기</option>
          {[...starts].map(id=><option key={id} value={id}>{scenes[id]}</option>)}
        </select>}
        {!!battles.length&&<select aria-label="전투 바로가기" value="" onChange={e=>{
          const line=document.getElementById(e.target.value);
          line?.querySelector(".episode-dialogue")?.focus({preventScroll:true});
          line?.scrollIntoView({block:"center"});
        }}>
          <option value="" disabled>전투 바로가기 ({battles.length})</option>
          {battles.map(r=><option key={screenKey(r)} value={screenKey(r)}>{scenes[r.scene]} · {display(r)}</option>)}
        </select>}
        {!!marked.length&&<> <button onClick={()=>jump(-1)}>이전 판정</button>
        <button onClick={()=>jump(1)}>다음 판정</button></>}
        <span>{visible.length}화면</span>
        {undo&&undo.after===result&&<button disabled={busy} onClick={async()=>{
          if(await restore(undo.source)){setUndo(null);setMessage("직전 적용을 되돌렸습니다. 교체안은 남아 있습니다.");}
        }}>대본 적용 되돌리기</button>}
        {!!changes.length&&<button disabled={busy||undo?.after===result&&undo.notes===notes} onClick={commit}>{result.header.sceneId} 변경 {changes.length}건 대본에 적용</button>}
      </div>

      {busy&&!!changes.length&&<small>검사나 재생이 끝나면 대본을 변경할 수 있습니다.</small>}
      {refreshError&&<p role="alert">새로고침 실패 · {refreshError} 기존 내용을 표시합니다.</p>}
      {refreshing&&<small role="status">검수 내용을 다시 불러오는 중입니다…</small>}
      {message&&<p role="status">{message}</p>}
      {!recorded&&<p role="alert">저장된 검수 기록을 확인할 수 없어 읽기 전용으로 표시합니다. 기존 기록은 보존됩니다.</p>}
      {error&&<p role="alert">{error}</p>}
    </div>
    {!!visible.length&&<p>대사를 선택하면 작업 도구가 열립니다.</p>}
    {!visible.length&&<p>선택한 조건에 맞는 화면이 없습니다.</p>}
    {blocks.map(({scene,asset,pending,items},i)=><React.Fragment key={screenKey(items[0])}>
      {blocks[i-1]?.scene!==scene&&<h3 tabIndex={-1} id={"review-"+scene} className="episode-heading">
        <span><CopyLabel kind="장면 ID와 제목" value={scenes[scene]}/></span>
        <RefreshButton title="에피소드 검수 내용 새로고침" label={scenes[scene]+" 검수 내용 새로고침"}
          disabled={refreshing} onClick={refresh}/>
      </h3>}
      {items.map((r,index)=>{
        const key=screenKey(r),note=notes[key]||{};
        const branch=route||(r.routes.includes(branches[key])?branches[key]:r.routes[0]);
        const step=reviewStep(r);
        const choice=questions.get(r);
        const reviewing=selected===key&&panel==="review";
        const summary=[!reviewing&&kind(r),!reviewing&&status(r)!=="미검토"&&status(r),note.asset&&"교체안 있음"].filter(Boolean).join(" · ");
        return <div className="episode-line" key={key} id={key}>
          {labels.has(r)&&<strong className="episode-branch">{labels.get(r)}</strong>}
          <small className="episode-screen"><CopyLabel kind="단계 ID" value={r.screen} label={display(r)}/> {r.victory&&" · 전투 승리 후 진행 · "+r.victory}{summary&&" · "+summary}</small>
          <button type="button" className="episode-dialogue" aria-expanded={selected===key}
            onClick={()=>toggleLine(key)}>
            {r.battle?<span className="episode-battle">
              <strong>전투 진입 · {r.battle.encounter}</strong>
              <span>{r.text}</span>
              <span className="episode-outcomes">
                {[["victory","승리"],["defeat","패배"],["escape","도주"]].map(([outcome,label])=>{
                  const target=r.battle[outcome];
                  return target&&<span key={outcome}><b>{label}</b> → {target===r.screen?"재도전":display({scene:r.scene,screen:target})}</span>;
                })}
              </span>
            </span>:choice?<span className="episode-choice">
              <b>{choice.prompt||"선택지"}</b>
              {choice.options.map(({id,text,number})=><span className="episode-option" key={number} title={id}>
                <strong>{number}</strong><span>{text}</span>
              </span>)}
            </span>:<span><b>{storySpeakerName(r.actor)}</b>　{r.text}</span>}
          </button>
          {index===0&&asset&&<div className="episode-art">
            <StoryImage loading="lazy" asset={asset} alt={assets[asset]?.frame}
              onZoom={()=>{setZoom(asset);dialog.current.showModal();}}/>
            <span className="episode-art-copy">
              <CopyLabel key={asset} kind="삽화 ID" label="삽화 ID 복사" value={asset}/>
            </span>
            <details>
              <summary>삽화 정보</summary>
              <div className="episode-heading"><span>{storyLabel(asset)}</span>
                <RefreshButton title="삽화 새로고침" label={storyLabel(asset)+" 삽화 새로고침"}
                  disabled={refreshing} onClick={()=>refreshImage(asset)}/>
              </div>
              <details><summary>전체 사용처 {assets[asset]?.uses.length}곳</summary>{assets[asset]?.uses.join(" · ")}</details>
            </details>
          </div>}
          {index===0&&pending&&<small className="episode-screen">삽화 제작 대기</small>}
          {selected===key&&<div className="story-toolbar episode-actions" role="group" aria-label={screenLabel({...r,screen:display(r)})+" 대사 작업"}>
            <button aria-expanded={panel==="review"} onClick={()=>setPanel(panel==="review"?"":"review")}>검수</button>
            <button aria-expanded={panel==="picture"} onClick={()=>setPanel(panel==="picture"?"":"picture")}>삽화 교체</button>
            <button disabled={busy} onClick={e=>openScene(r.scene,step,false,e.currentTarget)}>대본 편집</button>
            <button disabled={busy} title={step===null?"장면 처음부터 재생":"이 단계부터 재생"}
              onClick={e=>openScene(r.scene,step,true,e.currentTarget,branch)}>{step===null?"처음부터 재생":"재생"}</button>
            {!route&&r.routes.length>1&&<select aria-label="재생 및 교체 경로" value={branch}
              onChange={e=>setBranches({...branches,[key]:e.target.value})}>
              {r.routes.map(x=><option key={x}>{x}</option>)}
            </select>}
          </div>}
          {r.prior&&<p>과거 권고 · {r.prior.kind} {storyLabel(r.prior.target)} — {r.prior.reason}
            {r.prior.original!==r.asset&&<strong> (당시 {storyLabel(r.prior.original)}에서 변경됨)</strong>}</p>}
          {selected===key&&panel&&<fieldset className="episode-edit" aria-label={screenLabel({...r,screen:display(r)})+(panel==="review"?" 검수":" 삽화 교체")} disabled={!recorded}><Inspector position={position} key={route} {...{r,note,rows,assets,episode,save,undoNote,panel,branch,route}}/></fieldset>}
        </div>;
      })}
    </React.Fragment>)}
    <dialog ref={dialog} onClose={()=>setZoom("")}><button onClick={()=>dialog.current.close()}>닫기</button>
      {zoom&&<StoryImage asset={zoom} alt={storyLabel(zoom)}/>}</dialog>
  </div></ImageRevision.Provider>;
}

function Inspector({position,r,note,rows,assets,episode,save,undoNote,panel,branch,route}){
  const key=screenKey(r);
  const saved=position.inspector?.key===key&&position.inspector.route===route?position.inspector:null;
  const [query,search]=useState(saved?.query??storyLabel(episode));
  const [candidate,pick]=useState(saved&&(!saved.candidate||Object.hasOwn(assets,saved.candidate))?saved.candidate:note.asset||"");
  const [file,setFile]=useState(null);
  useEffect(()=>()=>{if(file)URL.revokeObjectURL(file);},[file]);
  const path=rows.filter(x=>x.scene===r.scene&&x.route===branch);
  const index=path.findIndex(x=>x.screen===r.screen);
  const context=path.slice(Math.max(0,index-1),index+2);
  const [end,setEnd]=useState(saved?.branch===branch?saved.end:"");
  const lastBranch=useRef(branch);
  useLayoutEffect(()=>{
    if(lastBranch.current!==branch)setEnd("");
    lastBranch.current=branch;
  },[branch]);
  useLayoutEffect(()=>{
    position.inspector={key,route,query,candidate,branch,end};
  },[position,key,route,query,candidate,branch,end]);
  const range=[];
  for(const x of path.slice(index)){
    if(x.asset!==r.asset||rows.some(y=>y.scene===x.scene&&y.screen===x.screen&&y.asset!==x.asset))break;
    range.push(x);
  }
  const matches=Object.keys(assets).filter(id=>matchesStoryImage(id,assets[id].frame,query));
  const hasCandidate=Boolean(candidate&&candidate!==r.asset);
  const patch=value=>save([[key,value]]);
  const kind=reviewKind(note);
  return <div className="episode-inspector">
    <small>판정과 교체안은 이 브라우저에 저장됩니다.</small>
    {panel==="review"?<>
    <div className="story-toolbar">
      <select aria-label="판정" value={kind} onChange={e=>patch({kind:e.target.value})}>
        <option value="" disabled>판정 선택</option>{kinds.map(x=><option key={x}>{x}</option>)}
      </select>
      <select aria-label="처리 상태" value={note.status||states[0]} onChange={e=>patch({status:e.target.value})}>{states.map(x=><option key={x}>{x}</option>)}</select>
    </div>
    <label>검수 의견 · 제작 시 유지하거나 변경할 요소
      <textarea value={note.memo||""} onChange={e=>save([[key,{memo:e.target.value}]],false)}/>
    </label>
    <button onClick={()=>download(episode+"-"+r.scene+"-"+r.screen,productionRequest(episode,r,note,context,candidate))}>제작 요청서 내려받기</button>
    {!!note.log?.length&&<button onClick={()=>{undoNote(key);pick(note.log.at(-1).asset||"");}}>직전 판정 변경 취소</button>}
    {!!note.log?.length&&<details><summary>변경 이력 {note.log?.length||0}건</summary>
      {note.log?.map((x,i)=><p key={i}>{x.at} 변경 전 · {x.kind} {x.status} {storyLabel(x.asset||r.asset)} {x.memo}</p>)}
    </details>}
    </>:<>
    <label>제작 결과 비교 · 등록 전 미리보기
      <input type="file" accept="image/png,image/jpeg,image/webp" onChange={e=>{
        const image=e.target.files[0];
        setFile(image?URL.createObjectURL(image):null);
      }}/>
    </label>
    <label>등록 삽화 검색 · 다른 화는 검색어를 변경하세요
      <input type="search" value={query} onChange={e=>search(e.target.value)}/>
    </label>
    <select aria-label="교체 후보" value={candidate} onChange={e=>pick(e.target.value)}>
      <option value="">후보 {matches.length}점</option>
      {[...new Set([candidate,...matches])].filter(Boolean).map(id=><option key={id} value={id}>{storyLabel(id)} {assets[id]?.frame}</option>)}
    </select>
    {(file||hasCandidate)&&<div className="episode-strip">
      <div>{r.asset||needsIllustration(episode,r)?<StoryImage asset={r.asset} alt="원본"/>:"원본 삽화 없음"}{r.asset&&`원본 · ${storyLabel(r.asset)}`}</div>
      {file&&<div><img src={file} alt="제작 결과"/>제작 결과 · 미등록</div>}
      {hasCandidate&&<div><StoryImage asset={candidate} alt="후보"/>후보 · {storyLabel(candidate)}</div>}
    </div>}
    <div className="story-toolbar">
      {r.variant?<p>경로에 따라 그림이 다릅니다. 경로별 연결은 대본에서 직접 편집하세요.</p>:<>
        {range.length>1&&<select aria-label="교체할 연속 구간" value={end} onChange={e=>setEnd(e.target.value)}>
          <option value="">이 화면만</option>
          {range.slice(1).map(x=><option key={x.screen} value={x.screen}>{x.screen}까지</option>)}
        </select>}
        {candidate===r.asset&&<small>현재 그림과 다른 교체 후보를 선택하세요.</small>}
        <button disabled={!hasCandidate} onClick={()=>{
          const count=Math.max(1,range.findIndex(x=>x.screen===end)+1);
          save(range.slice(0,count).map(x=>[screenKey(x),{asset:candidate,kind:"연결 수정",status:"작업 대기"}]));
        }}>교체안 저장</button>
      </>}
      {note.asset&&<button onClick={()=>{patch({asset:"",status:"미검토"});pick("");}}>교체안 취소</button>}
    </div>
    </>}
  </div>;
}
