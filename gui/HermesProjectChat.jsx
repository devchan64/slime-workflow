import {
  chatPanel, chatQuery, PROJECT_ID, COMMAND_DRAFT_STORAGE_KEY,
  normalizeProjectQuery, requestedChatPanel, replaceChatPanel,
} from './projectChatNavigation.mjs';
import {ALL_TOOL_FIELDS} from './toolFields.mjs';
import { chatLayoutKeys, readChatPanelWidth, isSessionListFolded, saveLayoutPreference } from './chatLayoutPreferences.mjs';
import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import React, {useEffect, useRef, useState} from "react";
import {managementCommand} from "./managementCommand.js";
import {SidePanel, ToolDrawer, usePanelDividerDrag} from "./HermesPanels.jsx";
import GpuPanel,{useGpuTelemetry} from "./GpuPanel.jsx";
import ProjectJobs from "./ProjectJobs.jsx";
import ChatMedia from "./ChatMedia.jsx";
import {mediaParts} from "./linkHermesImages.mjs";
import ChatMarkdown from "./ChatMarkdown.jsx";
import CopyTextButton from "./CopyTextButton.jsx";
import {panelSizes,submitOnEnter} from "./projectChatControls.mjs";
import "./hermesProjectChat.css";

const localModel="qwen3.8-27b-local", openaiModel="gpt-6.2-sol";
const externalNotice="현재 입력과 대화 이력, 시스템 문맥, 도구 정보가 OpenAI에 전송될 수 있으며 API 비용이 발생합니다.";
const panelTitles = {
  [chatPanel.gpu]: "GPU 현황",
  [chatPanel.tools]: "도구 탐색",
  [chatPanel.jobs]: "GPU 대기열·예약",
};
const messageRole = Object.freeze({user:"user", assistant:"assistant"});
const draftPrefix = "ws_slime-draft-";
const params = () => new URLSearchParams(location.search);
const initialPanel = () => requestedChatPanel(params());

const request = (action, payload={}, signal) =>
  managementCommand(managementServiceIds.hermesAgent, managementCommandIds.hermesProjectChat, {action,...payload}, {signal});
const selected = () => new URLSearchParams(location.search).get(chatQuery.chat) || "";

const draftKey=id=>draftPrefix+id;
function readDraft(id){
  try{return sessionStorage.getItem(draftKey(id)) || "";}catch{return "";}
}
function saveDraft(id,value){
  try{
    if(value)sessionStorage.setItem(draftKey(id),value);
    else sessionStorage.removeItem(draftKey(id));
  }catch{/* 저장소를 쓸 수 없어도 현재 탭에서 계속 작성한다. */}
}

export default function HermesProjectChat() {
  const [sessions,setSessions]=useState([]);
  const [sid,setSid]=useState(selected);
  const [view,setView]=useState(null);
  const [revision,refresh]=useState(0);
  const [drafts,setDrafts]=useState(()=>({
    "":[readDraft(""),sessionStorage.getItem(COMMAND_DRAFT_STORAGE_KEY)].filter(Boolean).join("\n")
  }));
  useEffect(()=>{
    saveDraft("",drafts[""]);
    sessionStorage.removeItem(COMMAND_DRAFT_STORAGE_KEY);
    const url=new URL(location.href);
    if (normalizeProjectQuery(url.searchParams)) {
      history.replaceState(null,"",url);
    }
  },[]);
  const [sending,setSending]=useState(false);
  const [changing,setChanging]=useState(false);
  const [newModel,setNewModel]=useState(localModel);
  const [error,setError]=useState("");
  const [sendError,setSendError]=useState("");
  const end=useRef(null), input=useRef(null), toggle=useRef(null), toolSearch=useRef(null), opener=useRef(null);
  const menu=useRef(null), follow=useRef(true);
  const [scrolledUp,setScrolledUp]=useState(false);
  const [sessionSearch,setSessionSearch]=useState("");
  const [panel,setPanel]=useState(initialPanel);
  const [search,setSearch]=useState(()=>params().get(chatQuery.search) || "");
  const [category,setCategory]=useState(()=>params().get(chatQuery.category) || ALL_TOOL_FIELDS);
  const [viewport,setViewport]=useState(()=>window.innerWidth);
  const mobile=viewport<=700;
  const [folded,setFolded]=useState(()=>mobile || isSessionListFolded());
  const [left,setLeft]=useState(()=>readChatPanelWidth(chatLayoutKeys.sessionWidth, 288));
  const [right,setRight]=useState(()=>readChatPanelWidth(chatLayoutKeys.panelWidth, 480));
  const sizes=panelSizes(viewport,folded,Boolean(panel),left,right);
  const resizeLeft=value=>setLeft(Math.max(200,Math.min(sizes.sidebarMax,Math.round(value))));
  const drag=usePanelDividerDrag(sizes.sidebar,1,resizeLeft);
  const telemetry=useGpuTelemetry();
  const percent=telemetry.error ? null : telemetry.status?.gpu_activity_percent;
  const visible=sessions.filter(item=>(item.title+" "+item.id).toLowerCase().includes(sessionSearch.trim().toLowerCase()));
  useEffect(()=>{
    const resize=()=>setViewport(window.innerWidth);
    window.addEventListener("resize",resize);
    return ()=>window.removeEventListener("resize",resize);
  },[]);
  useEffect(()=>{setFolded(mobile || isSessionListFolded());},[mobile]);
  useEffect(()=>{saveLayoutPreference(chatLayoutKeys.sessionWidth, left);},[left]);
  useEffect(()=>{saveLayoutPreference(chatLayoutKeys.panelWidth, right);},[right]);
  useEffect(()=>{if(panel===chatPanel.tools)toolSearch.current?.focus();},[panel]);
  function fold(value){
    setFolded(value);
    if(!mobile)saveLayoutPreference(chatLayoutKeys.sessionFolded, value);
    if(mobile && !value && panel)changePanel("");
    if(value)toggle.current?.focus();
  }
  function changePanel(name,button){
    if(menu.current)menu.current.open=false;
    if(button)opener.current=button;
    if(mobile && name)setFolded(true);
    setPanel(name);
    if(!name)opener.current?.focus();
    const url=new URL(location.href);
    replaceChatPanel(url.searchParams, name);
    history.replaceState(null,"",url);
  }
  function reviewLink(path){
    const url=new URL(path,location.origin);
    return url.pathname+url.search;
  }
  function edit(value){
    saveDraft(sid,value);
    setDrafts(old=>({...old,[sid]:value}));
  }
  function chooseTool(label,id){
    if(sending)return;
    const value=[draft,"사용할 도구: "+label+" ("+id+")\n"].filter(Boolean).join("\n");
    if(value.length>8000){setSendError("도구를 추가하면 8,000자를 넘습니다. 내용을 줄여 주세요.");changePanel("");return;}
    edit(value);
    changePanel("");
    input.current?.focus();
  }
  const draft=Object.hasOwn(drafts,sid) ? drafts[sid] : readDraft(sid);
  const current=view?.id===sid ? view : null;
  const title=sessions.find(item=>item.id===sid)?.title;
  const model=!sid?newModel:current?.local?localModel:current?.openai?openaiModel:"";
  const blocked=sending || changing || !model || draft.length>8000 || Boolean(sid && (current?.busy || error));
  const reload=()=>refresh(value=>value+1);

  useEffect(()=>{
    const closeMenu=e=>{
      if(menu.current?.open && !menu.current.contains(e.target))menu.current.open=false;
    };
    document.addEventListener("pointerdown",closeMenu);
    const onBack=()=>{setNewModel(localModel);setSid(selected());setPanel(initialPanel());setView(null);setSendError("");};
    window.addEventListener("popstate",onBack);
    window.addEventListener("focus",reload);
    return ()=>{document.removeEventListener("pointerdown",closeMenu);window.removeEventListener("popstate",onBack);window.removeEventListener("focus",reload);};
  },[]);
  useEffect(()=>{
    const controller=new AbortController();
    const {signal}=controller;
    let timer, missing=0;
    async function load(list=true){
      try {
        if(list){
          const page=await request("list",{},signal);
          if(signal.aborted)return;
          setSessions(page.sessions);
          // 공식 목록 반영이 접수보다 늦을 수 있다. 전송은 재시도하지 않는다.
          if(sid && !page.sessions.some(item=>item.id===sid) && missing++ < 4){
            timer=setTimeout(()=>load(),1000);
            return;
          }
        }
        const next=sid ? await request("view",{session_id:sid},signal) : null;
        if(signal.aborted)return;
        setView(next);setError("");missing=0;
        timer=setTimeout(()=>load(!next?.busy),next?.busy ? 5000 : 30000);
      } catch(problem){
        if(!signal.aborted)setError(problem.message);
      }
    }
    load();
    return ()=>{controller.abort();clearTimeout(timer);};
  },[sid,revision]);
  function goLatest(){
    follow.current=true;
    setScrolledUp(false);
    end.current?.scrollIntoView({block:"nearest"});
  }
  useEffect(()=>{goLatest();},[sid]);
  function followLatest(){if(follow.current)goLatest();}
  useEffect(followLatest,[current?.messages.length]);

  function select(id){
    setNewModel(localModel);
    if(mobile)fold(true);
    const url=new URL(location.href);
    url.searchParams.set(chatQuery.project,PROJECT_ID);
    if(id)url.searchParams.set(chatQuery.chat,id);else url.searchParams.delete(chatQuery.chat);
    history.pushState(null,"",url);
    setSid(id);setView(null);setError("");setSendError("");reload();
  }
  async function changeModel(target){
    if(target===model || changing || sending)return;
    if(!sid){setNewModel(target);return;}
    if(!current || current.busy || error)return;
    const external=target===openaiModel;
    if(external && !window.confirm("이 공유 대화를 OpenAI로 변경할까요? "+externalNotice+" 기존 이력을 제외하려면 새 대화를 사용하세요."))return;
    setChanging(true);setSendError("");
    const change=confirm=>request("model",{session_id:sid,model:target,allow_openai:external,
      revision:current.revision,generation:current.generation,request_id:crypto.randomUUID().replaceAll("-",""),confirm});
    try{
      let result=await change();
      if(result.confirm){
        if(selected()!==sid || !window.confirm(result.message))return;
        result=await change(result.confirm);
        if(result.confirm)throw Error("모델 선택 조건이 바뀌었습니다. 다시 확인하세요.");
      }
      if(selected()===sid)setView(result);
    }catch(problem){
      if(selected()===sid)setSendError(problem.message);
    }finally{setChanging(false);reload();}
  }
  async function send(event){
    event.preventDefault();
    if(blocked || !draft.trim())return;
    const external=model===openaiModel;
    if(external && !window.confirm(externalNotice+" 이 요청을 전송할까요?"))return;
    setSending(true);setSendError("");
    try {
      const result=await request("send",{session_id:sid,text:draft,model,allow_openai:external,request_id:crypto.randomUUID().replaceAll("-","")});
      saveDraft(sid,"");
      setDrafts(old=>({...old,[sid]:""}));
      if(selected()===sid){
        goLatest();
        if(result.id!==sid)select(result.id);
        else {setView(null);reload();}
      }
    }catch(problem){
      setSendError(problem.message+" 다시 보내기 전에 목록을 새로고침해 주세요.");
    }finally{setSending(false);}
  }
  return <main className={"project-chat hermes-chat"+(folded?" sessions-folded":"")+(panel?" generator-panel-open":"")}
    style={{"--sessions-width":sizes.sidebar+"px","--panel-width":sizes.width+"px"}}
    onKeyDown={e=>{
      if(e.key!=="Escape" || e.nativeEvent.isComposing)return;
      if(menu.current?.open){menu.current.open=false;menu.current.querySelector("summary").focus();}
      else if(panel)changePanel("");
      else if(mobile && !folded)fold(true);
    }}>
    <aside id="hermes-session-list" hidden={folded} aria-label="공식 프로젝트 대화">
      <div className="project-switch"><strong>ws_slime</strong><span>Desktop 공유 대화</span>
        <button className="session-sidebar-close" onClick={()=>fold(true)}>닫기</button></div>
      <button className="project-new" disabled={sending || changing} onClick={()=>select("")}>+ 새 대화</button>
      <input type="search" aria-label="대화 검색" placeholder="제목 또는 ID 검색" value={sessionSearch} onChange={e=>setSessionSearch(e.target.value)}/>
      {visible.map(item=><div className="session" key={item.id}>
        <button disabled={sending} title={item.title} aria-current={item.id===sid?"page":undefined} onClick={()=>select(item.id)}>{item.title || item.id}</button>
      </div>)}
      {sessionSearch && !visible.length && <p role="status">검색 결과가 없습니다.</p>}
    </aside>
    {!folded && <div className="session-divider" role="separator" tabIndex={0} aria-controls="hermes-session-list"
      aria-label="대화 목록 너비" aria-orientation="vertical" aria-valuemin={200} aria-valuemax={sizes.sidebarMax}
      aria-valuenow={sizes.sidebar} title="드래그 또는 좌우 화살표로 너비 조절" {...drag}
      onKeyDown={e=>{
        const keys={ArrowLeft:sizes.sidebar-16,ArrowRight:sizes.sidebar+16,Home:200,End:sizes.sidebarMax};
        if(Object.hasOwn(keys,e.key)){e.preventDefault();resizeLeft(keys[e.key]);}
      }}/>}
    <article>
      <header>
        <button ref={toggle} aria-controls="hermes-session-list" aria-expanded={!folded} onClick={()=>fold(!folded)}>
          {folded?"목록 열기":"목록 접기"}</button>
        <h1 title={title}>{title || (sid?"공유 대화":"새 대화")}</h1>
        <button disabled={sending} onClick={reload}>새로고침</button>
      </header>
      <div className="thread">
      <div className="viewport" tabIndex={0} aria-label="대화 내용" onLoadCapture={followLatest} onLoadedMetadataCapture={followLatest} onScroll={e=>{
        const box=e.currentTarget;
        follow.current=box.scrollHeight-box.clientHeight-box.scrollTop<64;
        setScrolledUp(!follow.current);
      }}>
        {!sid && <div className="conversation-empty-title">Hermes Desktop과 공유하는 ws_slime 대화</div>}
        {current?.messages.map((message,index)=><div key={sid+":"+index} className={"message "+message.role}>
          <b>{message.role===messageRole.user?"나":"Hermes"}</b>
          {message.role===messageRole.assistant?<ChatMarkdown text={message.text}/>:
            mediaParts(message.text).map((part,i)=>i%2?<ChatMedia key={i} path={part}/>:part)}
          <CopyTextButton value={message.text} label="메시지 복사" buttonLabel="복사"/>
        </div>)}
        {sid && !current && !error && <p role="status">대화를 불러오는 중입니다.</p>}
        {current?.busy && <p role="status">공식 Hermes가 처리 중입니다. GPU 대기 시간이 포함될 수 있습니다.</p>}
        {current && !model && <p>현재 모델은 조회 전용입니다. 메뉴에서 대화 모델을 선택하세요.</p>}
        {error && <p role="alert">{error}</p>}
        {sendError && <p role="alert">{sendError}</p>}
        <div ref={end}/>
      </div>
      {scrolledUp && <button type="button" className="conversation-latest" onClick={goLatest}>최신 메시지로 ↓</button>}
      </div>
      <form onSubmit={send}>
        <textarea ref={input} value={draft} maxLength={8000} rows={3} disabled={sending}
          placeholder="메시지 입력 · Enter 전송 · Shift+Enter 줄바꿈" aria-label="ws_slime 메시지"
          onKeyDown={e=>{if(submitOnEnter(e)){e.preventDefault();if(!e.repeat)e.currentTarget.form.requestSubmit();}}}
          onChange={e=>edit(e.target.value)}/>
        <details className="composer-menu" ref={menu} onBlur={e=>{
          if(e.relatedTarget && !e.currentTarget.contains(e.relatedTarget))e.currentTarget.open=false;
        }}>
          <summary>메뉴</summary>
          <div className="composer-menu-panel">
            <label className="composer-model">대화 모델
              <select value={model} disabled={changing || sending || Boolean(sid && (!current || current.busy || error))}
                onChange={e=>changeModel(e.target.value)}>
                {!model && <option disabled value="">{current?.model || "조회 중"}</option>}
                <option value={localModel}>로컬 Qwen 3.8 27B</option>
                <option value={openaiModel}>OpenAI GPT-6.2 Sol</option>
              </select>
            </label>
            <button type="button" aria-expanded={panel===chatPanel.tools} onClick={()=>changePanel(panel===chatPanel.tools?"":chatPanel.tools,menu.current.querySelector("summary"))}>도구 탐색</button>
            <a href="https://platform.openai.com/settings/organization/billing/credit-grants" target="_blank" rel="noopener noreferrer"
              title="OpenAI 조직의 지급 내역과 잔액을 새 탭에서 확인합니다">OpenAI API 그랜트 크레딧 조회 ↗</a>
            {sid && <CopyTextButton value={sid} label="공유 대화 ID 복사" buttonLabel="대화 ID 복사"/>}
          </div>
        </details>
        {[chatPanel.gpu,chatPanel.jobs].map(name=><button key={name} type="button"
          className={name===chatPanel.gpu?"composer-gpu":undefined} title={panelTitles[name]}
          aria-expanded={panel===name} aria-controls={panel===name?"hermes-side-panel":undefined}
          onClick={e=>changePanel(panel===name?"":name,e.currentTarget)}>
          {name===chatPanel.gpu?<><span ref={telemetry.live.ref} className="gpu-util-icon" aria-hidden="true"
            style={{"--gpu-fill":(percent ?? 0)+"%"}}/> GPU {percent==null?"—":percent+"%"}</>:"작업 일정"}
        </button>)}
        {changing && <small role="status">모델 변경 중…</small>}
        {model===openaiModel && <small>OpenAI 외부 전송 · API 과금</small>}
        {draft.length>=7000 && <small role="status">{draft.length.toLocaleString()} / 8,000자</small>}
        <button type="submit" disabled={blocked || !draft.trim()}>{sending?"전송 중":"보내기"}</button>
      </form>
    </article>
    {panel && <SidePanel title={panelTitles[panel]} width={sizes.width} minWidth={sizes.min} maxWidth={sizes.max}
      onResize={value=>setRight(Math.max(sizes.min,Math.min(sizes.max,Math.round(value))))}
      onClose={()=>changePanel("")}>
      {panel===chatPanel.gpu && <GpuPanel embedded telemetry={telemetry}/>}
      {panel===chatPanel.jobs && <ProjectJobs linkedJob={params().get(chatQuery.job)}/>}
      {panel===chatPanel.tools && <ToolDrawer {...{toolSearch,category,search,setSearch,chooseTool}}
        changeCategory={setCategory} reviewLink={reviewLink}/>}
    </SidePanel>}
  </main>;
}
