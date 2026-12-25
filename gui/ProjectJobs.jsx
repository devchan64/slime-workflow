import {managementRequestPaths} from './managementPaths.mjs';
import React,{useEffect,useState} from "react";
import {validGpuTables, GPU_QUEUE_TITLE} from './operationsValidation.mjs';
import OperationsJobs from "./OperationsJobs.jsx";
import {QueueJobControls} from "./SelectedHistoryDeletion.jsx";
import GpuQueueSummary from "./GpuQueueSummary.jsx";
import JobIdentifier from "./JobIdentifier.jsx";
import {validGenerationJobId} from "./generationJobId.mjs";
import {generationResumeCommand} from "./generationResumeCommand.mjs";
import {toolHistoryLink} from "./toolHistoryLink.mjs";
import {requestErrorMessage} from "./requestError.mjs";

function JobRow({row,queued}){
  const [open,setOpen]=useState(false);
  const [position,queue,id]=row;
  const service=row[queued?3:5];
  const history=generationResumeCommand(service) && validGenerationJobId(id)
    && (toolHistoryLink(service+"-generator") || toolHistoryLink(service));
  const url=history && new URL(history,location.origin);
  if(url)url.searchParams.set("job",id);
  return <li>
    <strong>{queued?position+"번째":position} · {service && service!=="미확인"?service:queue}</strong>
    <JobIdentifier id={id} compact/>
    {!queued && <p>예약 메모리 {row[3]} MiB · {row[4]}</p>}
    {url ? <>
      <button type="button" aria-expanded={open} onClick={()=>setOpen(!open)}>{open?"작업 관리 접기":"작업 관리"}</button>
      <a href={url.href} target="_blank" rel="noopener noreferrer">생성 이력 열기 ↗</a>
      {open && <QueueJobControls service={service} id={id} queued={queued}/>}
    </> : <small>조회 전용</small>}
  </li>;
}

export default function ProjectJobs({linkedJob}){
  const [revision,refresh]=useState(0);
  const [tables,setTables]=useState(null);
  const [error,setError]=useState("");
  useEffect(()=>{
    const controller=new AbortController();
    const timer=setTimeout(()=>controller.abort(),30000);
    let active=true;
    async function load(){
      try{
        const response=await fetch(managementRequestPaths.operationsGpu,{cache:"no-store",signal:controller.signal});
        if(!response.ok)throw Error("GPU 대기열·예약 조회에 실패했습니다.");
        const data=await response.json();
        if(!validGpuTables(data))throw Error("GPU 작업 목록 형식을 확인할 수 없습니다.");
        if(active)setTables(data);
      }catch(problem){
        if(active)setError(controller.signal.aborted?"조회 시간이 초과됐습니다.":requestErrorMessage(problem));
      }finally{clearTimeout(timer);}
    }
    load();
    return ()=>{active=false;controller.abort();clearTimeout(timer);};
  },[revision]);
  return <>
    {validGenerationJobId(linkedJob) && <OperationsJobs detailOnly linkedJob={linkedJob}/>}
    <button type="button" disabled={!tables && !error} onClick={()=>{setError("");setTables(null);refresh(n=>n+1);}}>
      {tables || error?"대기열·예약 새로고침":"GPU 작업 조회 중…"}
    </button>
    {error && <><p role="alert">{error}</p><GpuQueueSummary showJobs/></>}
    {tables?.map(table=><section key={table.title}>
      <h3>{table.title}{table.available && " · "+table.rows.length+"건"}</h3>
      <p>{table.summary}</p>
      {table.available && <ul className="project-jobs">{table.rows.map(row=>
        <JobRow key={JSON.stringify(row)} row={row} queued={table.title===GPU_QUEUE_TITLE}/>)}</ul>}
    </section>)}
  </>;
}
