import {managementRequestPaths} from './managementPaths.mjs';
import {useEffect,useState} from "react";
import {untilAborted} from "./managementCommand.js";

export function useHistorySummaries(service,page){
  const [summaries,setSummaries]=useState({});
  const [summaryVersion,setSummaryVersion]=useState(0);
  const [summaryNotice,setSummaryNotice]=useState("");
  useEffect(()=>{
    setSummaries({});setSummaryNotice("");
    if(!page?.records.length)return;
    const controller=new AbortController();
    let timedOut=false,active=true;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    const ids=page.records.map(record=>record.id).filter(id=>/^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(id));
    if(!ids.length){clearTimeout(timeout);return ()=>controller.abort();}
    untilAborted(fetch(managementRequestPaths.historySummaries,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({service,ids}),signal:controller.signal})
      .then(response=>{if(!response.ok)throw new Error();return response.json();}),controller.signal)
      .then(result=>{
        if(!result?.summaries || typeof result.summaries!=="object" || Array.isArray(result.summaries))throw new Error();
        if(controller.signal.aborted)return;
        const valid=ids.filter(id=>{
          const record=result.summaries[id];
          return Object.hasOwn(result.summaries,id) && record && typeof record==="object" &&
            !Array.isArray(record) && (!Object.hasOwn(record,"marked") || typeof record.marked==="boolean");
        });
        // 조회 시작 때 비운 뒤 저장이 확인된 마커·태그가 늦은 조회 응답보다 최신이다.
        setSummaries(saved=>{
          const next={};
          for(const id of valid)next[id]={marked:false,...result.summaries[id]};
          for(const id of ids)if(saved[id])next[id]={...next[id],...saved[id]};
          return next;
        });
        setSummaryVersion(value=>value+1);
        if(valid.length!==ids.length)setSummaryNotice("일부 저장 입력 요약 또는 마커를 확인하지 못했습니다. 이력을 새로고침하세요.");
      })
      .catch(()=>{if(active && (timedOut || !controller.signal.aborted))setSummaryNotice("저장 입력 요약과 마커를 불러오지 못했습니다. 이력을 새로고침하거나 작업을 선택해 입력을 확인하세요.");})
      .finally(()=>clearTimeout(timeout));
    return ()=>{active=false;clearTimeout(timeout);controller.abort();};
  },[page,service]);
  function updateHistoryTag(id,tag){setSummaries(previous=>({...previous,[id]:{...previous[id],history_tag:tag}}));}
  function updateHistoryMarker(id,marked){setSummaries(previous=>({...previous,[id]:{...previous[id],marked}}));}
  return {summaries,summaryVersion,summaryNotice,updateHistoryTag,updateHistoryMarker};
}
