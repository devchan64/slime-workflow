import React, {useEffect, useRef, useState} from "react";
import JobIdentifier from "./JobIdentifier.jsx";
import {LiveRefreshControl, useLiveRefresh} from "./LiveRefresh.jsx";
import {requestErrorMessage} from "./requestError.mjs";

function memory(value, suffix=" MiB") {
  return Number.isInteger(value) && value >= 0 ? value.toLocaleString("ko-KR") + suffix : "미측정";
}
function gib(value) {
  if (!Number.isInteger(value) || value < 0) return "미측정";
  if (value > 0 && value < 1024) return memory(value);
  return (value / 1024).toLocaleString("ko-KR", {maximumFractionDigits:1}) + " GiB";
}
function memoryPercent(used,total) {
  return Number.isFinite(used) && Number.isFinite(total) && used >= 0 && total > 0 && used <= total ? (used / total * 100).toFixed(1) + "%" : null;
}

function UsageMeter({label, value, max=100, text}) {
  const measured=Number.isFinite(value) && Number.isFinite(max) && max>0 && value>=0 && value<=max;
  const reading=measured ? text ?? value+"%" : "미측정";
  return <div className="usage-meter">
    <span className="gpu-reading">{label}<strong>{reading}</strong></span>
    {measured && <meter className="ui-level-bar" aria-label={label} aria-valuetext={reading} min={0} max={max} value={value}/>}
  </div>;
}

function processJobLink(process) {
  const pages={"Wan2.2 VACE":"wan22-vace-generator","Wan2.2 Fun Control":"wan22-fun-control-generator","Kimodo 모션·SOMA 렌더":"kimodo-generator","헤르메스 작업":"hermes-agent"};
  const page=pages[process.command];
  if(!page || !/^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(process.id || ""))return null;
  const parameters=new URLSearchParams({job:process.id});
  if(page==="hermes-agent")parameters.set("panel","jobs");
  const session=new URLSearchParams(location.search).get("session");
  if(session && /^[a-f0-9]{32}$/.test(session))parameters.set("session",session);
  return `/management/frame/${page}/?${parameters}`;
}

export function useGpuTelemetry() {
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const [checkedAt,setCheckedAt]=useState(null),[revision,setRevision]=useState(0),[loading,setLoading]=useState(true);
  const pending=useRef(true);
  function requestRefresh(){
    if(pending.current)return;
    pending.current=true;setLoading(true);setRevision(value=>value+1);
  }
  const live=useLiveRefresh(requestRefresh,true,3000);
  useEffect(() => {
    const controller = new AbortController();
    let active=true,deadline;
    async function refresh() {
      setLoading(true);
      try {
        const next = await Promise.race([(async()=>{const response=await fetch("/management/gpu-status", {cache:"no-store",signal:controller.signal});if(!response.ok)throw new Error("GPU 상태 조회 실패");return response.json();})(),new Promise((_,reject)=>{deadline=setTimeout(()=>{reject(new Error("GPU 상태 조회 시간이 초과됐습니다. 다시 조회하세요."));controller.abort();},25000);})]);
        if(!next || typeof next!=="object" || Array.isArray(next) || !["busy","idle","unavailable"].includes(next.status))throw new Error("GPU 상태 응답을 확인할 수 없습니다. 다시 조회하세요.");
        if(next.status==="unavailable")throw new Error("GPU 상태를 수집할 수 없습니다. 다시 조회하세요.");
        if(next.processes!=null && (!Array.isArray(next.processes) || next.processes.some(process=>!process || typeof process!=="object" || Array.isArray(process) || [process.command,process.id].some(value=>value!=null && typeof value!=="string") || [process.pid,process.gpu_parent_pid].some(value=>value!=null && typeof value!=="number" && typeof value!=="string")) || (next.status==="idle" && next.processes.length>0) || (next.status==="busy" && next.processes.length===0)))throw new Error("GPU 상태와 프로세스 목록을 확인할 수 없습니다. 다시 조회하세요.");
        if (active) {setStatus(next);setCheckedAt(new Date());setError("");}
      } catch (problem) {
        if (active) setError(problem instanceof TypeError ? "GPU 상태에 연결하지 못했습니다. 다시 조회하세요." : requestErrorMessage(problem));
      } finally {
        clearTimeout(deadline);if (active) {pending.current=false;setLoading(false);}
      }
    }
    refresh();
    return () => {active=false;clearTimeout(deadline);controller.abort();};
  }, [revision]);
  return {status,error,checkedAt,loading,live,requestRefresh};
}

export default function GpuPanel({embedded=false,telemetry}) {
  const {status,error,checkedAt,loading,live,requestRefresh}=telemetry;
  const processes = Array.isArray(status?.processes) ? status.processes : null;
  const rankedProcesses = processes?.slice().sort((a,b)=>(b.vram_memory_mib ?? -1) - (a.vram_memory_mib ?? -1));
  const domains = ["vram","gtt"].filter(domain=>["used","free","total"].some(field=>status?.[domain+"_"+field+"_mib"] != null));
  const vramPercent=memoryPercent(status?.vram_used_mib,status?.vram_total_mib);
  const vramMismatch=Number.isFinite(status?.vram_used_mib) && Number.isFinite(status?.vram_total_mib) && status.vram_total_mib>0 && status.vram_used_mib>status.vram_total_mib;
  return <section id="gpu-panel" className={embedded?"gpu-panel-content":"floating-panel"} aria-label="GPU 프로세스 정보">
    {!embedded && <h2>GPU 프로세스 정보</h2>}
    {status && <>
      <p>{status.status==="idle" && !processes ? "GPU 상태 확인 불가" : ({busy:"GPU 사용 중",idle:"실행 중인 GPU 작업 없음"}[status.status] || "GPU 상태 확인 불가")}</p>
      <div className="gpu-overview">
        <UsageMeter label="GPU 연산 사용률" value={status.gpu_activity_percent}/>
        <div className="gpu-reading">남은 VRAM<strong>{gib(status.vram_free_mib)}</strong><small>전체 {gib(status.vram_total_mib)}</small></div>
      </div>
    </>}
    {error && <p role="alert">{error}{status && " · 마지막으로 조회한 수치를 표시합니다."}</p>}
    {loading && (!status || !live.enabled) && <p role="status">{status ? "GPU 상태를 다시 조회하고 있습니다. 현재 수치는 마지막 조회 결과입니다." : "GPU 상태를 조회하고 있습니다."}</p>}
    {status && <>
      {vramMismatch && <p role="status">VRAM 사용량이 총량보다 커서 사용률을 계산할 수 없습니다. 다시 조회해 주세요.</p>}
      <section aria-labelledby="gpu-processes"><h3 id="gpu-processes">프로세스별 VRAM · {processes ? `${processes.length}개` : "확인 불가"}</h3>
        {!processes && <p>프로세스 목록을 제공받지 못했습니다. 다시 조회해 주세요.</p>}
        {processes?.length===0 && <p>조회된 프로세스 없음</p>}
        {rankedProcesses?.map((process,index)=>{
          const named=process.command && process.command!=="식별되지 않은 GPU 프로세스";
          const pid=process.pid!=null ? "PID "+process.pid : "PID 미확인";
          const jobLink=processJobLink(process);
          return <details className="gpu-detail-card" key={process.pid ?? process.id ?? index}>
            <summary><span>{named ? process.command : pid}</span>
              <strong className="gpu-process-memory">{gib(process.vram_memory_mib)}</strong>
              <small className="gpu-process-meta">{named ? pid : "이름 미확인"} · 연산 유닛 점유율 {process.cu_occupancy_percent == null ? "미측정" : process.cu_occupancy_percent+"%"}</small>
            </summary>
            <div className="gpu-detail-body">
              <dl className="gpu-process-facts">
                <dt>전용 메모리 (VRAM)</dt><dd>{memory(process.vram_memory_mib)}</dd>
                <dt>공유 메모리 (GTT)</dt><dd>{memory(process.gtt_memory_mib)}</dd>
                {process.gpu_parent_pid!=null && <><dt>부모 PID</dt><dd>{process.gpu_parent_pid}</dd></>}
              </dl>
              {process.id && <div className="gpu-process-job">
                <strong>작업 ID <small>(프로세스 명령에서 추정)</small></strong>
                <JobIdentifier id={process.id} compact/>
                {jobLink && <a href={jobLink}>생성기 작업 진행 상세 보기</a>}
              </div>}
            </div>
          </details>;
        })}
      </section>
      <details className="gpu-detail-card"><summary>메모리 상세</summary>
        <div className="gpu-detail-body gpu-memory-detail">
          <UsageMeter label="VRAM 사용률" value={status.vram_used_mib} max={status.vram_total_mib ?? null} text={vramPercent}/>
          {domains.length ? <table className="gpu-memory-table" aria-label="메모리 용량 비교 (MiB)">
            <thead><tr><th scope="col">용량 (MiB)</th>{domains.map(domain=><th key={domain} scope="col">{domain==="vram" ? "전용 (VRAM)" : "공유 (GTT)"}</th>)}</tr></thead>
            <tbody>{[["used","사용"],["free","여유"],["total","총량"]].map(([field,label])=><tr key={field}>
              <th scope="row">{label}</th>{domains.map(domain=><td key={domain}>{memory(status[domain+"_"+field+"_mib"],"")}</td>)}
            </tr>)}</tbody>
          </table> : <p>측정된 메모리 정보 없음</p>}
        </div>
      </details>
    </>}
    <div className="gpu-refresh"><LiveRefreshControl live={live} label="GPU 상태 자동 갱신"/>{!live.enabled && <button type="button" aria-disabled={loading} onClick={requestRefresh}>{loading?"조회 중…":"새로고침"}</button>}</div>
    {checkedAt && <p className="gpu-checked">최근 확인 · <time dateTime={checkedAt.toISOString()}>{checkedAt.toLocaleString("ko-KR",{timeZone:"Asia/Seoul",hour12:false})}</time></p>}
  </section>;
}
