import React, {useEffect, useRef, useState} from "react";
import {managementCommand} from "./managementCommand.js";
import "./hermesProjectChat.css";

const request = (action, payload={}, signal) =>
  managementCommand("hermes-agent", "hermes-project-chat", {action,...payload}, {signal});
const selected = () => new URLSearchParams(location.search).get("chat") || "";

export default function HermesProjectChat() {
  const [sessions,setSessions]=useState([]);
  const [sid,setSid]=useState(selected);
  const [view,setView]=useState(null);
  const [revision,refresh]=useState(0);
  const [drafts,setDrafts]=useState(()=>({"":sessionStorage.getItem("ws_slime-command-draft") || ""}));
  useEffect(()=>{
    sessionStorage.removeItem("ws_slime-command-draft");
    const url=new URL(location.href);
    if(url.searchParams.has("session") || url.searchParams.get("project")==="slime"){
      url.searchParams.delete("session");
      url.searchParams.set("project","ws_slime");
      history.replaceState(null,"",url);
    }
  },[]);
  const [sending,setSending]=useState(false);
  const [error,setError]=useState("");
  const [sendError,setSendError]=useState("");
  const end=useRef(null);
  const draft=drafts[sid] || "";
  const current=view?.id===sid ? view : null;
  const title=sessions.find(item=>item.id===sid)?.title;
  const blocked=sending || Boolean(sid && (!current?.local || current.busy || error));
  const reload=()=>refresh(value=>value+1);

  useEffect(()=>{
    const onBack=()=>{setSid(selected());setView(null);setSendError("");};
    window.addEventListener("popstate",onBack);
    window.addEventListener("focus",reload);
    return ()=>{window.removeEventListener("popstate",onBack);window.removeEventListener("focus",reload);};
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
  useEffect(()=>{end.current?.scrollIntoView({block:"nearest"});},[sid,current?.messages.length]);

  function select(id){
    const url=new URL(location.href);
    url.searchParams.set("project","ws_slime");
    if(id)url.searchParams.set("chat",id);else url.searchParams.delete("chat");
    history.pushState(null,"",url);
    setSid(id);setView(null);setError("");setSendError("");reload();
  }
  async function send(event){
    event.preventDefault();
    if(blocked || !draft.trim())return;
    setSending(true);setSendError("");
    try {
      const result=await request("send",{session_id:sid,text:draft,request_id:crypto.randomUUID().replaceAll("-","")});
      setDrafts(old=>({...old,[sid]:""}));
      if(selected()===sid){
        if(result.id!==sid)select(result.id);
        else {setView(null);reload();}
      }
    }catch(problem){
      setSendError(problem.message+" 다시 보내기 전에 목록을 새로고침해 주세요.");
    }finally{setSending(false);}
  }
  return <main className="project-chat">
    <aside aria-label="공식 프로젝트 대화">
      <div className="project-switch"><strong>ws_slime</strong><span>Desktop 공유 대화</span></div>
      <button className="project-new" disabled={sending} onClick={()=>select("")}>+ 새 대화</button>
      {sessions.map(item=><div className="session" key={item.id}>
        <button disabled={sending} aria-current={item.id===sid?"page":undefined} onClick={()=>select(item.id)}>{item.title}</button>
      </div>)}
    </aside>
    <article>
      <header><h1>{title || (sid?"공유 대화":"새 대화")}</h1>
        <button disabled={sending} onClick={reload}>새로고침</button></header>
      <div className="viewport">
        {!sid && <div className="conversation-empty-title">Hermes Desktop과 공유하는 ws_slime 대화</div>}
        {current?.messages.map((message,index)=><div key={index} className={"message "+message.role}>
          <b>{message.role==="user"?"나":"Hermes"}</b>{message.text}</div>)}
        {sid && !current && !error && <p role="status">대화를 불러오는 중입니다.</p>}
        {current?.busy && <p role="status">공식 Hermes가 처리 중입니다. GPU 대기 시간이 포함될 수 있습니다.</p>}
        {current && !current.local && <p>이 모델은 조회만 가능합니다. Desktop에서 로컬 Qwen을 선택하세요.</p>}
        {error && <p role="alert">{error}</p>}
        {sendError && <p role="alert">{sendError}</p>}
        <div ref={end}/>
      </div>
      <form onSubmit={send}>
        <label>공식 Hermes · {current?.model || "qwen3.8-27b-local"}
          <textarea value={draft} maxLength={8000} rows={3} disabled={sending}
            placeholder="메시지 입력 · Ctrl+Enter로 전송" aria-label="ws_slime 메시지"
            onKeyDown={e=>{if(e.key==="Enter" && (e.ctrlKey||e.metaKey) && !e.nativeEvent.isComposing)send(e);}}
            onChange={e=>setDrafts({...drafts,[sid]:e.target.value})}/>
        </label>
        <button disabled={blocked || !draft.trim()}>전송</button>
      </form>
    </article>
  </main>;
}
