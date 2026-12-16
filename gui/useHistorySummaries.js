import {useEffect,useState} from "react";
import {untilAborted} from "./managementCommand.js";

export function useHistorySummaries(service,page){
  const [summaries,setSummaries]=useState({});
  const [summaryVersion,setSummaryVersion]=useState(0);
  const [summaryNotice,setSummaryNotice]=useState("");
  useEffect(()=>{
    if(service!=="qwen-image-layered")return;
    function updateChoice({detail:{id,attempt,quality}}){
      setSummaries(previous=>previous[id]?.image_attempt===attempt
        ? {...previous,[id]:{...previous[id],quality}} : previous);
    }
    window.addEventListener("layered-choice",updateChoice);
    return ()=>window.removeEventListener("layered-choice",updateChoice);
  },[service]);
  useEffect(()=>{
    setSummaries({});setSummaryNotice("");
    if(!page?.records.length)return;
    const controller=new AbortController();
    let timedOut=false,active=true;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    const ids=page.records.map(record=>record.id).filter(id=>/^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(id));
    if(!ids.length){clearTimeout(timeout);return ()=>controller.abort();}
    untilAborted(fetch("/management/history-summaries",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({service,ids}),signal:controller.signal})
      .then(response=>{if(!response.ok)throw new Error();return response.json();}),controller.signal)
      .then(result=>{if(!result?.summaries || typeof result.summaries!=="object" || Array.isArray(result.summaries))throw new Error();if(!controller.signal.aborted){const valid=ids.filter(id=>Object.hasOwn(result.summaries,id) && result.summaries[id] && typeof result.summaries[id]==="object" && !Array.isArray(result.summaries[id]));setSummaries(Object.fromEntries(valid.map(id=>[id,result.summaries[id]])));setSummaryVersion(value=>value+1);if(valid.length!==ids.length)setSummaryNotice("일부 저장 입력 요약을 확인할 수 없습니다. 작업을 선택해 입력을 확인하세요.");}})
      .catch(()=>{if(active && (timedOut || !controller.signal.aborted))setSummaryNotice("저장 입력 요약을 불러오지 못했습니다. 이력을 새로고침하거나 작업을 선택해 입력을 확인하세요.");})
      .finally(()=>clearTimeout(timeout));
    return ()=>{active=false;clearTimeout(timeout);controller.abort();};
  },[page,service]);
  function updateHistoryTag(id,tag){setSummaries(previous=>({...previous,[id]:{...previous[id],history_tag:tag}}));}
  function updateHistoryMarker(id,marked){setSummaries(previous=>({...previous,[id]:{...previous[id],marked}}));}
  return {summaries,summaryVersion,summaryNotice,updateHistoryTag,updateHistoryMarker};
}
