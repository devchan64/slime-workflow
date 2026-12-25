import {managementRequestPaths} from './managementPaths.mjs';
import React, {useEffect,useId,useState} from "react";

export default function HistoryTagEditor({service,id,value,onSaved}) {
  const [text,setText]=useState(value ?? ""),[busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const inputId=useId();
  useEffect(()=>{setText(value ?? "");setNotice("");},[id,value]);
  async function save(event){
    event.preventDefault();if(busy)return;setBusy(true);setNotice("");
    try{
      const response=await fetch(managementRequestPaths.historyTag,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({service,id,tag:text})});
      const data=await response.json();
      if(!response.ok || data.id!==id || typeof data.tag!=='string')throw new Error(data.error || '태그 저장에 실패했습니다.');
      onSaved(id,data.tag);setNotice('생성 이력 태그를 저장했습니다.');
    }catch(error){setNotice(error.message || '태그를 저장하지 못했습니다. 다시 시도하세요.');}
    finally{setBusy(false);}
  }
  return <form className="ui-control-panel history-action-detail" onSubmit={save}>
    <label htmlFor={inputId}>생성 이력 태그 · 선택<input id={inputId} value={text} maxLength={80} onChange={e=>setText(e.target.value)} placeholder="예: 가람 걷기" disabled={busy}/></label>
    <div className="ui-action-row"><button type="submit" disabled={busy}>태그 저장</button></div>
    <p role="status">{notice || '최대 80자 · 비워서 태그를 지울 수 있습니다.'}</p>
  </form>;
}
