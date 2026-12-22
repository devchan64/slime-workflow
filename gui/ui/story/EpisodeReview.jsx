import StoryImage,{ImageRevision} from "./StoryImage.jsx";
import React,{useEffect,useLayoutEffect,useMemo,useRef,useState} from "react";
import {currentReviewAssets,readNotes,groups,routeKey,screenKey,screens,reviewStep,changePictures} from "./episode.mjs";

const kinds=["유지 확인","연결 수정","재생성","신규 제작","보완 선택"];
const states=["미검토","작업 대기","수정 완료","검수 완료","보류"];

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
        const value=await response.json();
        if(controller.signal.aborted)return;
        if(!response.ok){
          if(!data&&response.status===422&&episode!=="MS-S01-EP01"){
            setEpisode("MS-S01-EP01");
            return;
          }
          throw Error(value.error||"검수 내용을 불러오지 못했습니다.");
        }
        const revision=Date.now();
        setData(previous=>({...value,episode,revision:retry?.imageOnly&&previous?.episode===episode
          ?previous.revision:retry?revision:0}));
      }).catch(e=>{if(!controller.signal.aborted)setError(e.message);})
      .finally(()=>{if(!controller.signal.aborted)setLoading(false);});
    return ()=>controller.abort();
  },[episode,retry]);
  return {episode,setEpisode,loading,episodes:data?.episodes??{[episode]:"","MS-S01-EP01":""},data:data?.episode===episode?data:null,error,retry:(imageOnly=false)=>reload({imageOnly:imageOnly===true})};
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
  const all=useMemo(()=>screens(rows),[rows]);
  const [recorded,setNotes]=useState(()=>{
    try{return readNotes(localStorage.getItem(storage)??"{}",all,assets);}catch{return null;}
  });
  const [message,setMessage]=useState(""),[undo,setUndo]=useState(null);
  const [error,setError]=useState("");
  const [filter,setFilter]=useState(position.filter??""),[selected,select]=useState(position.selected??""),[zoom,setZoom]=useState("");
  const dialog=useRef(null);
  const routes=useMemo(()=>[...new Set(rows.map(routeKey))],[rows]);
  const criteria=JSON.stringify([scene,route,filter,search]);
  useLayoutEffect(()=>{
    Object.assign(position,{filter,selected});
  },[filter,selected,position]);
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
  const kind=r=>notes[screenKey(r)]?.kind||r.prior?.kind;
  const ordered=route?rows.filter(r=>r.scene===scene&&r.route===route)
    .map(r=>all.find(x=>x.scene===scene&&x.screen===r.screen&&x.asset===r.asset)):all;
  const visible=ordered.filter(r=>(!search.trim()||matches.includes(r.scene))&&(!scene||r.scene===scene)&&(!route||r.routes.includes(route))
    &&(!filter||(filter==="판정만"?kind(r):filter===kind(r)||filter===status(r))));
  const blocks=groups(visible,notes);
  const marked=visible.filter(kind);
  function jump(delta){
    const index=marked.findIndex(r=>screenKey(r)===selected);
    const row=marked[index<0?(delta>0?0:marked.length-1):(index+delta+marked.length)%marked.length];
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
        <span>{all.length}화면 · 삽화 {new Set(all.map(r=>r.asset)).size}점 · {routes.length}경로 · 과거 권고 {all.filter(r=>r.prior).length}건 · 검수 완료 {all.filter(r=>status(r)==="검수 완료").length}건</span>
        <button disabled={!recorded} onClick={()=>download(episode,{episode,notes})}>검수 기록 내보내기</button>
      </div>
    <div className="episode-controls">
      <div className="story-toolbar">
        <select aria-label="판정 필터" value={filter} onChange={e=>setFilter(e.target.value)}>
          <option value="">전체 보기</option>{["판정만",...kinds,...states].map(x=><option key={x}>{x}</option>)}
        </select>
        <button disabled={!marked.length} onClick={()=>jump(-1)}>이전 판정</button>
        <button disabled={!marked.length} onClick={()=>jump(1)}>다음 판정</button>
        <span>{visible.length}화면</span>
        {undo&&undo.after===result&&<button disabled={busy} onClick={async()=>{
          if(await restore(undo.source)){setUndo(null);setMessage("직전 적용을 되돌렸습니다. 교체안은 남아 있습니다.");}
        }}>대본 적용 되돌리기</button>}
        {!!changes.length&&<button disabled={busy||undo?.after===result&&undo.notes===notes} onClick={commit}>{result.header.sceneId} 변경 {changes.length}건 대본에 적용</button>}
      </div>
      {!marked.length&&<small>이 목록에는 판정이 없습니다. 장면이나 필터를 바꾸세요.</small>}
      {busy&&<small>검사나 재생이 끝나면 대본을 변경할 수 있습니다.</small>}
      {refreshError&&<p role="alert">새로고침 실패 · {refreshError} 기존 내용을 표시합니다.</p>}
      {refreshing&&<small role="status">검수 내용을 다시 불러오는 중입니다…</small>}
      {message&&<p role="status">{message}</p>}
      {!recorded&&<p role="alert">저장된 검수 기록을 확인할 수 없어 읽기 전용으로 표시합니다. 기존 기록은 보존됩니다.</p>}
      {error&&<p role="alert">{error}</p>}
    </div>
    <p>경로표 기준 · 과거 권고는 작성 당시 기록입니다. 판정과 교체안은 이 브라우저에 저장됩니다. 대본에 적용하려면 해당 장면을 먼저 여세요.</p>
    {!visible.length&&<p>선택한 조건에 맞는 화면이 없습니다.</p>}
    {blocks.map(({scene,asset,items},i)=><React.Fragment key={screenKey(items[0])}>
      {blocks[i-1]?.scene!==scene&&<h3 className="episode-heading">{scenes[scene]}
        <RefreshButton title="에피소드 검수 내용 새로고침" label={scenes[scene]+" 검수 내용 새로고침"}
          disabled={refreshing} onClick={refresh}/>
      </h3>}
      <div className="episode-block">
        <div>
          <StoryImage loading="lazy" asset={asset} alt={assets[asset]?.frame}
            onZoom={()=>{setZoom(asset);dialog.current.showModal();}}/>
          <div className="episode-heading"><span>{asset}</span>
            <RefreshButton title="삽화 새로고침" label={asset+" 삽화 새로고침"}
              disabled={refreshing} onClick={()=>refreshImage(asset)}/>
          </div>
          <details><summary>전체 사용처 {assets[asset]?.uses.length}곳</summary>{assets[asset]?.uses.join(" · ")}</details>
        </div>
        <div>{items.map(r=>{
          const key=screenKey(r),note=notes[key]||{};
          return <div className="episode-line" key={key} id={key}>
            <small>{r.screen} · {r.routes.join(", ")} {r.victory&&" · 선행 승리 "+r.victory}</small>
            <p><b>{r.actor}</b>　{r.text}</p>
            {r.prior&&<p>과거 권고 · {r.prior.kind} {r.prior.target} — {r.prior.reason}
              {r.prior.original!==r.asset&&<strong> (당시 {r.prior.original}에서 변경됨)</strong>}</p>}
            <button aria-label={[key,kind(r),status(r),note.asset&&"교체안 있음",selected===key?"닫기":"비교·편집"].filter(Boolean).join(" · ")} aria-expanded={selected===key} onClick={()=>select(selected===key?"":key)}>{kind(r)?kind(r)+" · ":""}{status(r)} {note.asset?"· 교체안 있음":""} / {selected===key?"닫기":"비교·편집"}</button>
            {selected===key&&<fieldset className="episode-edit" aria-label={key+" 판정 편집"} disabled={!recorded}><Inspector position={position} key={route} {...{r,note,rows,assets,episode,save,undoNote,busy,openScene,route}}/></fieldset>}
          </div>;
        })}</div>
      </div>
    </React.Fragment>)}
    <dialog ref={dialog} onClose={()=>setZoom("")}><button onClick={()=>dialog.current.close()}>닫기</button>
      {zoom&&<StoryImage asset={zoom} alt={zoom}/>}</dialog>
  </div></ImageRevision.Provider>;
}

function Inspector({position,r,note,rows,assets,episode,save,undoNote,busy,openScene,route}){
  const key=screenKey(r);
  const saved=position.inspector?.key===key&&position.inspector.route===route?position.inspector:null;
  const [query,search]=useState(saved?.query??episode.toLowerCase());
  const [candidate,pick]=useState(saved&&(!saved.candidate||Object.hasOwn(assets,saved.candidate))?saved.candidate:note.asset||"");
  const [file,setFile]=useState(null);
  useEffect(()=>()=>{if(file)URL.revokeObjectURL(file);},[file]);
  const [branch,setBranch]=useState(r.routes.includes(saved?.branch)?saved.branch:r.routes[0]);
  const path=rows.filter(x=>x.scene===r.scene&&x.route===(route||branch));
  const index=path.findIndex(x=>x.screen===r.screen);
  const context=path.slice(Math.max(0,index-1),index+2);
  const [end,setEnd]=useState(saved?.end??"");
  useLayoutEffect(()=>{
    position.inspector={key,route,query,candidate,branch,end};
  },[position,key,route,query,candidate,branch,end]);
  const range=[];
  for(const x of path.slice(index)){
    if(x.asset!==r.asset||rows.some(y=>y.scene===x.scene&&y.screen===x.screen&&y.asset!==x.asset))break;
    range.push(x);
  }
  const matches=Object.keys(assets).filter(id=>(id+" "+assets[id].frame).includes(query.trim().toLowerCase()));
  const patch=value=>save([[key,value]]);
  const kind=note.kind||r.prior?.kind||"";
  return <div className="episode-inspector">
    <div className="story-toolbar">
      <button disabled={busy} onClick={e=>openScene(r.scene,reviewStep(r),false,e.currentTarget)}>대본 편집</button>
      <button disabled={busy} onClick={e=>openScene(r.scene,reviewStep(r),true,e.currentTarget,route||branch)}>{reviewStep(r)===null?"장면 처음부터":"단계부터 재생"}</button>
      {!route&&r.routes.length>1&&<select aria-label="비교 경로" value={branch} onChange={e=>{setBranch(e.target.value);setEnd("");}}>{r.routes.map(x=><option key={x}>{x}</option>)}</select>}
    </div>
    <small>단계 재생은 {route||branch} 경로의 입력 기록을 확인합니다.</small>
    <div className="episode-strip">{context.map(x=><div key={screenKey(x)}>
      <StoryImage asset={x.asset} alt={x.asset}/><b>{x.screen===r.screen?"현재 ":""}{x.screen}</b> {x.text}
    </div>)}</div>
    <div className="story-toolbar">
      <select aria-label="판정" value={kind} onChange={e=>patch({kind:e.target.value})}>
        <option value="" disabled>판정 선택</option>{kinds.map(x=><option key={x}>{x}</option>)}
      </select>
      <select aria-label="처리 상태" value={note.status||states[0]} onChange={e=>patch({status:e.target.value})}>{states.map(x=><option key={x}>{x}</option>)}</select>
    </div>
    <label>검수 의견 · 제작 시 유지하거나 변경할 요소
      <textarea value={note.memo||""} onChange={e=>save([[key,{memo:e.target.value}]],false)}/>
    </label>
    <button onClick={()=>download(episode+"-"+r.scene+"-"+r.screen,{episode,kind,context,reference:r.asset,instructions:note.memo||r.prior?.reason,proposal:candidate})}>제작 요청서 내려받기</button>
    <label>제작 결과 비교 · 등록 전 미리보기
      <input type="file" accept="image/png,image/jpeg,image/webp" onChange={e=>{
        const image=e.target.files[0];
        setFile(image?URL.createObjectURL(image):null);
      }}/>
    </label>
    {file&&<div className="episode-strip"><div><StoryImage asset={r.asset} alt="원본"/>원본</div>
      <div><img src={file} alt="제작 결과"/>제작 결과 · 미등록</div></div>}
    <label>등록 삽화 검색 · 다른 화는 검색어를 변경하세요
      <input type="search" value={query} onChange={e=>search(e.target.value)}/>
    </label>
    <select aria-label="교체 후보" value={candidate} onChange={e=>pick(e.target.value)}>
      <option value="">후보 {matches.length}점</option>
      {[...new Set([candidate,...matches])].filter(Boolean).map(id=><option key={id} value={id}>{id} {assets[id]?.frame}</option>)}
    </select>
    {candidate&&<div className="episode-strip">{[r.asset,candidate].map((id,i)=><div key={i}>
      <StoryImage asset={id} alt={id}/>{i?"후보":"원본"} · {id}
    </div>)}</div>}
    <div className="story-toolbar">
      {r.variant?<p>경로에 따라 그림이 다릅니다. 경로별 연결은 대본에서 직접 편집하세요.</p>:<>
        <select aria-label="교체할 연속 구간" value={end} onChange={e=>setEnd(e.target.value)}>
          <option value="">이 화면만</option>
          {range.slice(1).map(x=><option key={x.screen} value={x.screen}>{x.screen}까지</option>)}
        </select>
        {(!candidate||candidate===r.asset)&&<small>현재 그림과 다른 교체 후보를 선택하세요.</small>}
        <button disabled={!candidate||candidate===r.asset} onClick={()=>{
          const count=Math.max(1,range.findIndex(x=>x.screen===end)+1);
          save(range.slice(0,count).map(x=>[screenKey(x),{asset:candidate,kind:"연결 수정",status:"작업 대기"}]));
        }}>교체안 저장</button>
      </>}
      {note.asset&&<button onClick={()=>{patch({asset:"",status:"미검토"});pick("");}}>교체안 취소</button>}
    </div>
    {!!note.log?.length&&<button onClick={()=>{undoNote(key);pick(note.log.at(-1).asset||"");}}>직전 판정 변경 취소</button>}
    <details><summary>변경 이력 {note.log?.length||0}건</summary>
      {note.log?.map((x,i)=><p key={i}>{x.at} 변경 전 · {x.kind} {x.status} {x.asset||r.asset} {x.memo}</p>)}
    </details>
  </div>;
}
