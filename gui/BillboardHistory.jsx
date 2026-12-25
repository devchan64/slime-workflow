import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import {GalleryList, GalleryListItem} from "./GalleryCard.jsx";
import React,{useEffect,useState} from "react";
import {managementCommand} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";

export function receiptLabel(receipt){
  if(receipt.state==="completed")return receipt.saved ? "저장 완료" : "저장되지 않음";
  if(receipt.state==="not_found")return "접수 기록 미확인";
  return "저장 결과 미확인";
}

export default function BillboardHistory({texture,labels,refresh}){
  const [open,setOpen]=useState(false),[attempt,setAttempt]=useState(0);
  const [items,setItems]=useState([]),[status,setStatus]=useState("");
  useEffect(()=>{
    if(!open)return;
    const controller=new AbortController();
    let active=true;
    const timer=setTimeout(()=>controller.abort(),30000);
    setStatus("수정 이력을 불러오는 중입니다.");
    managementCommand(managementServiceIds.hermesAgent,managementCommandIds.hermesBillboardHistory,{texture},{signal:controller.signal})
      .then(data=>{
        if(!active)return;
        if(data.texture!==texture || !Array.isArray(data.items))throw new Error("수정 이력 응답을 확인할 수 없습니다.");
        setItems(data.items);
        setStatus(data.items.length ? "" : "이 빌보드의 속성 저장 접수가 없습니다.");
      }).catch(error=>{if(active)setStatus(controller.signal.aborted ? "조회 시간이 초과됐습니다." : requestErrorMessage(error));})
      .finally(()=>clearTimeout(timer));
    return ()=>{active=false;clearTimeout(timer);controller.abort();};
  },[texture,open,refresh,attempt]);
  return <GeneratorSectionCard onOpenChange={setOpen} title="속성 수정 이력">
    <button type="button" onClick={()=>setAttempt(n=>n+1)}>이력 다시 조회</button>
    {status && <p role="status">{status}</p>}
    <GalleryList>{items.map(item=><GalleryListItem key={item.request_id}>
      <strong>{receiptLabel(item)}</strong> · {item.time ? new Date(item.time).toLocaleString("ko-KR") : "시각 미기록"}
      <div>접수 <code>{item.request_id}</code></div>
      {item.change ? <ul>{Object.entries(item.change.after).filter(([key,value])=>value!==item.change.before[key]).map(([key,value])=><li key={key}>{labels[key] || key} · {String(item.change.before[key] ?? "미지정")} → {String(value)}</li>)}</ul> : <p>이 접수에는 변경 전후 값이 기록되지 않았습니다.</p>}
    </GalleryListItem>)}</GalleryList>
  </GeneratorSectionCard>;
}
