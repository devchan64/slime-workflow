import React,{useEffect,useRef,useState} from "react";
import GeneratorPageIdentity from "./GeneratorPageIdentity.jsx";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import GeneratorUsage from "./GeneratorUsage.jsx";
import ModelReadiness from "./ModelReadiness.jsx";
import {managementCommand} from "./managementCommand.js";

const service="qwen-image-layered";
function readImage(file) {
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve(reader.result.split(",")[1]);
    reader.onerror=()=>reject(new Error("PNG 파일을 읽을 수 없습니다."));
    reader.readAsDataURL(file);
  });
}

export default function LayeredPage(){
  const [file,setFile]=useState(null),[prompt,setPrompt]=useState(""),[layers,setLayers]=useState(4),[seed,setSeed]=useState(42);
  const [job,setJob]=useState(new URLSearchParams(location.search).get("job") || "");
  const [result,setResult]=useState(null),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  const [model,setModel]=useState(null),[review,setReview]=useState(false);
  const [engine,setEngine]=useState("diffusers");
  const layerCount=engine==="lightx2v" ? 4 : layers;
  const engineIssue=engine==="lightx2v" ? model?.lightx2v_issue : "";
  const submitting=useRef(false);
  useEffect(()=>{
    if(!job)return;
    const controller=new AbortController();
    let timer;
    async function poll(){
      try{
        const next=await managementCommand(service,"status",{id:job},{signal:controller.signal});
        setResult(next);setError("");
        if(["completed","cancelled","failed","missing"].includes(next.status))return;
      }catch(problem){if(controller.signal.aborted)return;setError(problem.message);}
      timer=setTimeout(poll,5000);
    }
    poll();
    return ()=>{controller.abort();clearTimeout(timer);};
  },[job]);
  async function submit(){
    if(submitting.current)return;
    submitting.current=true;setBusy(true);setError("");
    try{
      const next=await managementCommand(service,"generate",{action:"generate",images:[await readImage(file)],prompt,layers:layerCount,seed,engine});
      if(!next.id)throw new Error("접수된 작업 ID를 확인할 수 없습니다.");
      setResult(null);setJob(next.id);setReview(false);
      const url=new URL(location.href);url.searchParams.set("job",next.id);history.replaceState(history.state,"",url);
    }catch(problem){setError(problem.message);}
    finally{submitting.current=false;setBusy(false);}
  }
  return <article className="generator-page-common">
    <GeneratorPageIdentity service={service} returnHref="/management/" returnLabel="관리 화면" changelogCard/>
    <GeneratorUsage generator={service}/>
    <GeneratorSectionCard title="모델 준비"><ModelReadiness service={service} onStatus={setModel}/></GeneratorSectionCard>
    <GeneratorSectionCard title="레이어 분리 입력" defaultOpen>
      <form onSubmit={e=>{e.preventDefault();setReview(true);}}>
        <fieldset disabled={review || busy}>
          <label>실행 엔진<select value={engine} onChange={e=>setEngine(e.target.value)}>
            <option value="diffusers">Diffusers</option><option value="lightx2v">LightX2V · 실험</option>
          </select></label>
          {engine==="lightx2v" && <p>{engineIssue || "공식 4레이어 · 50스텝 설정. ROCm 추론 미검증."}</p>}
          <label>원본 PNG<input type="file" accept="image/png" required onChange={e=>setFile(e.target.files[0])}/></label>
          <label>이미지 설명<textarea required value={prompt} onChange={e=>setPrompt(e.target.value)}/></label>
          <label>레이어 수<select disabled={engine==="lightx2v"} value={layerCount} onChange={e=>setLayers(Number(e.target.value))}>{[2,3,4].map(n=><option key={n}>{n}</option>)}</select></label>
          <label>시드<input type="number" required min="0" max="2147483647" value={seed} onChange={e=>setSeed(e.target.valueAsNumber)}/></label>
          <button disabled={!model?.generation_ready || Boolean(engineIssue)}>요청 검토</button>
        </fieldset>
      </form>
      {review && <div><p>{file?.name} · {engine} · 레이어 {layerCount}개 · 50스텝 · 시드 {seed}</p><button disabled={busy} onClick={submit}>GPU 대기열에 추가</button> <button disabled={busy} onClick={()=>setReview(false)}>입력 수정</button></div>}
    </GeneratorSectionCard>
    {error && <p role="alert">{error}</p>}
    {job && <section><h2>분리 결과</h2><p>{job} · {result?.status || "조회 중"}</p>
      {result?.status==="failed" && <pre>{result.log}</pre>}
      {result?.layers?.map((url,i)=><figure key={url}><img src={url} alt={`레이어 ${i+1}`} style={{maxWidth:"100%",maxHeight:320}}/><figcaption><a href={url} download={`layer-${i+1}.png`}>레이어 {i+1} PNG 저장</a></figcaption></figure>)}
    </section>}
  </article>;
}
