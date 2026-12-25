import {managementRequestPaths} from './managementPaths.mjs';
import React, {useEffect,useRef,useState} from "react";
import {untilAborted} from "./managementCommand.js";
import {formatGpuQueueSummary} from "./gpuQueueSummary.mjs";

export function GpuQueueSummaryMessage({loading,error,gpu,checkedAt}) {
  return <p role={error && !loading ? "alert" : "status"}>{loading ? "GPU 대기열 조회 중…" : error || gpu}{(loading || error) && gpu && <> · 마지막 조회 결과: {gpu}</>}{checkedAt && <> · 조회 <time dateTime={checkedAt.toISOString()}>{checkedAt.toLocaleTimeString("ko-KR",{timeZone:"Asia/Seoul",hour12:false})}</time></>}</p>;
}

export default function GpuQueueSummary({showJobs=false}={}) {
  const [jobs,setJobs]=useState([]);
  const [gpu,setGpu]=useState("");
  const [failed,setFailed]=useState(false),[revision,setRevision]=useState(0);
  const [checkedAt,setCheckedAt]=useState(null),[loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const pending=useRef(true);
  function refreshQueue(){
    if(pending.current)return;
    pending.current=true;setLoading(true);setRevision(value=>value+1);
  }
  useEffect(()=>{
    const controller=new AbortController();
    let timedOut=false,active=true;
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    setLoading(true);setError("");
    untilAborted((async()=>{
      const response=await fetch(managementRequestPaths.gpuQueue,{signal:controller.signal,cache:"no-store"});
      if(!response.ok)throw new Error();
      const data=await response.json();
      return {...formatGpuQueueSummary(data),jobs:data.jobs};
    })(),controller.signal).then(summary=>{
      if(active){setJobs(summary.jobs);setGpu(summary.text);setCheckedAt(new Date());setFailed(summary.unavailable);}
    }).catch(()=>{if(active){setError(timedOut ? "GPU 대기열 조회 시간이 초과됐습니다." : "GPU 상태를 조회하지 못했습니다.");setFailed(true);}}).finally(()=>{clearTimeout(timeout);if(active){pending.current=false;setLoading(false);}});
    return ()=>{active=false;clearTimeout(timeout);controller.abort();};
  },[revision]);
  return <div className="gpu-queue-summary"><GpuQueueSummaryMessage loading={loading} error={error} gpu={gpu} checkedAt={checkedAt}/><button type="button" aria-disabled={loading} onClick={refreshQueue}>{loading ? "GPU 상태 조회 중…" : failed ? "GPU 상태 다시 조회" : "GPU 상태 갱신"}</button>
    {showJobs && jobs.length>0 && <ol className="project-jobs">{jobs.map(job=>
      <li key={job.service+":"+job.id}><strong>{job.service}</strong><br/><code>{job.id}</code></li>)}</ol>}
  </div>;
}
