import React, {useState} from 'react';
import {managementCommand} from './managementCommand.js';

export default function AgentHubPanel() {
  const [agent,setAgent]=useState('codex');
  const [body,setBody]=useState('');
  const [messages,setMessages]=useState([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  async function read(selected=agent) {
    const data=await managementCommand('agent-hub','agent-hub-read-messages',{agent:selected,only_unread:false,include_sent:true,limit:50});
    setMessages(data.messages);
  }
  async function refresh() {setBusy(true);setError('');try{await read();}catch(e){setError(e.message);}finally{setBusy(false);}}
  async function send(e) {
    e.preventDefault(); if(!body.trim()||busy)return;
    setBusy(true);setError('');setNotice('');
    try {await managementCommand('agent-hub','agent-hub-post-message',{agent,body:body.trim(),kind:'question'});setBody('');setNotice('보드에 전달했습니다. 상대가 메시지함을 확인해야 합니다.');await read();}
    catch(err){setError(err.message);}finally{setBusy(false);}
  }
  return <main className="single-generator-shell"><article className="single-generator-page generator-page-common"><h1>Agent Hub 협업 메시지</h1><a href="/management/frame/hermes-agent/">헤르메스 대화로 돌아가기</a><section aria-label="Agent Hub 협업 메시지">
    <p>메시지는 공유 보드에 기록됩니다. 열린 앱 채팅에 자동으로 표시되지는 않습니다.</p>
    <label>내 에이전트 <select value={agent} onChange={e=>{setAgent(e.target.value);setMessages([]);setNotice('');}}><option value="codex">Codex</option><option value="antigravity">Antigravity</option></select></label>
    <button type="button" disabled={busy} onClick={refresh}>메시지 조회</button>
    {error&&<p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
    <ol>{messages.map(m=><li key={m.id}><strong>{m.from_agent} → {m.to_agent}</strong><p>{m.body}</p></li>)}</ol>
    <form onSubmit={send}><label>메시지<textarea value={body} onChange={e=>setBody(e.target.value)} /></label><button disabled={busy||!body.trim()} type="submit">상대에게 보내기</button></form>
  </section></article></main>;
}
