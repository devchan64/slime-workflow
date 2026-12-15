import React,{useEffect,useRef,useState} from "react";
import CardGallery from "./CardGallery.jsx";
import GalleryIconButton from "./GalleryIconButton.jsx";
import GeneratorPageIdentity from "./GeneratorPageIdentity.jsx";
import {focusGeneratorRegion} from "./GeneratorSectionNavigation.jsx";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import GeneratorUsage from "./GeneratorUsage.jsx";
import ModelReadiness from "./ModelReadiness.jsx";
import ReferenceImageInput from "./ReferenceImageInput.jsx";
import SeedInput from "./SeedInput.jsx";
import ActionButton from "./ActionButton.jsx";
import ReviewPrompt from "./ReviewPrompt.jsx";
import PromptWordCount from "./PromptWordCount.jsx";
import GenerationReviewActions from "./GenerationReviewActions.jsx";
import GpuQueueSummary from "./GpuQueueSummary.jsx";
import JobIdentifier from "./JobIdentifier.jsx";
import JobStatus from "./JobStatus.jsx";
import GenerationProgress from "./GenerationProgress.jsx";
import GeneratorJobControls from "./GeneratorJobControls.jsx";
import StandaloneGeneratorHistory from "./StandaloneGeneratorHistory.jsx";
import {validGenerationJobId} from "./generationJobId.mjs";
import {managementCommand} from "./managementCommand.js";
import {toolHistoryLink} from "./toolHistoryLink.mjs";

const service="qwen-image-layered";
const layeredToolId="qwen-image-layered-generator";
const page=`/management/frame/${layeredToolId}/`;

function layeredInputHref(currentSessionId,restoreJobId){
  const inputQuery=new URLSearchParams();
  if(currentSessionId)inputQuery.set("session",currentSessionId);
  if(restoreJobId)inputQuery.set("restore",restoreJobId);
  return page+(inputQuery.size ? "?"+inputQuery : "");
}

function downloadLayerPng(layerPngUrl,layerPngName){
  // 썸네일이 아니라 같은 출처의 원본 PNG를 현재 화면 이동 없이 저장한다.
  const downloadLink=document.createElement("a");
  downloadLink.href=layerPngUrl;
  downloadLink.download=layerPngName+".png";
  downloadLink.click();
}
const engineLabels={diffusers:"Diffusers",lightx2v:"LightX2V"};
async function readJob(id,{signal,historyPreview=false}={}){
  if(!validGenerationJobId(id))throw new Error("작업 ID를 확인하세요.");
  const response=await fetch("/management/assistant/layered-input/"+id+(historyPreview ? "?view=history" : ""),{signal,cache:"no-store"});
  if(!response.ok)throw new Error(historyPreview ? "저장 입력을 읽지 못했습니다. 입력 보기를 눌러 다시 시도하세요." : "저장 입력과 참조 이미지를 확인할 수 없습니다. 현재 입력은 유지됩니다.");
  const storedInput=await response.json();
  if(storedInput?.id!==id || !storedInput.request || (historyPreview && typeof storedInput.restore_error!=="string"))throw new Error("저장 입력 응답을 확인할 수 없습니다. 다시 조회하세요.");
  return storedInput;
}

function readLayeredHistoryInput(jobId,readOptions){
  return readJob(jobId,{...readOptions,historyPreview:true});
}

function LayerGallery({label,items}){
  if(!items.length)return null;
  return <CardGallery label={label} items={items.map(({url,name,description})=>({id:url || name,url,label:name,description}))} imageUrl={item=>item.url}
    showSearch={false} external={{emptyMessage:"결과가 없습니다."}}
    renderAction={item=>item.url && <div className="choice-buttons">
      <GalleryIconButton icon="open" label={item.label+" 새 탭에서 열기"} onClick={()=>window.open(item.url,"_blank","noopener,noreferrer")}/>
      <GalleryIconButton icon="download" label={item.label+" PNG 저장"} onClick={()=>downloadLayerPng(item.url,item.label)}/>
    </div>}/>;
}

function RepresentativeLayer({id,result,onChange}){
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState("");
  const {quality,layers,attempt}=result;
  if(!quality)return <p>전경 판정 자료를 확인할 수 없습니다.</p>;
  const options=layers.map((url,index)=>({url,index,label:`레이어 ${index+1}`}));
  for(const {layer,url} of result.edge_merges ?? []){
    options.push({url,index:layers.length+layer-1,label:`레이어 ${layer} 경계 병합본`});
  }
  if(result.line_composite)options.push({url:result.line_composite.url,index:result.line_composite.index,label:`선화 결합 후보 · 레이어 ${result.line_composite.base} + ${result.line_composite.line}`});
  if(result.manual_composite)options.push({url:result.manual_composite.url,index:result.manual_composite.index,label:'선택 레이어 결합 후보'});
  for(const item of result.ordered_composites ?? [])if(item.available)options.push({url:item.url,index:item.index,label:`${item.layers.join(' + ')} 병합`});
  const chosen=options.find(option=>option.index===quality.index);
  async function select(value){
    setSaving(true);setError("");
    try{
      const response=await fetch(`/management/assistant/layered-choice/${id}/${attempt}`,{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({index:value==="auto" ? null : Number(value)})
      });
      if(!response.ok)throw new Error();
      const next=await response.json();
      onChange(next);
      window.dispatchEvent(new CustomEvent("layered-choice",{detail:{id,attempt,quality:next}}));
    }catch{
      setError("대표 결과를 저장하지 못했습니다. 결과를 새로고침하고 다시 선택하세요.");
    }finally{setSaving(false);}
  }
  return <section aria-label="전경 검수">
    <p role="status">자동 판정 · {quality.state} · 전경 일치율 {quality.score}%</p>
    {quality.alpha && <p>외부 배경 제거 {quality.alpha.removed}픽셀 · 잔존 {quality.alpha.remaining}픽셀 · 최대 알파 {quality.alpha.max_alpha} · 내부 투명 검수 후보 {quality.alpha.interior_candidates}픽셀</p>}
    <label>대표 결과<select disabled={saving} value={quality.manual ? quality.index : "auto"} onChange={e=>select(e.target.value)}>
      <option value="auto">자동 선택</option>
      {options.map(option=><option key={option.index} value={option.index}>{option.label}</option>)}
    </select></label>
    {error && <p role="alert">{error}</p>}
    {chosen ? <LayerGallery label="대표 결과" items={[{url:chosen.url,name:`대표 결과 · ${chosen.label}`}]}/>
      : <p>전신 후보를 찾지 못해 이력 카드에 입력 이미지를 표시합니다. 아래 결과를 검수하고 직접 선택할 수 있습니다.</p>}
  </section>;
}

function ManualLayerComposite({id,result,onCreated}){
  const [base,setBase]=useState(2),[supplements,setSupplements]=useState([]),[removeShadow,setRemoveShadow]=useState(false),[busy,setBusy]=useState(false),[message,setMessage]=useState('');
  async function create(){
    setBusy(true);setMessage('');
    try{
      const response=await fetch(`/management/assistant/layered-composite/${id}/${result.attempt}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({base,supplements,remove_shadow:removeShadow})});
      if(!response.ok)throw new Error('선택한 레이어로 후보를 만들지 못했습니다.');
      await response.json();setMessage('결합 후보를 만들었습니다. 원본과 비교한 후 대표 결과를 선택하세요.');onCreated();
    }catch(error){setMessage(error.message || '후보 생성에 실패했습니다.');}finally{setBusy(false);}
  }
  return <details><summary>레이어 선택 결합 검수</summary><div className="ui-control-panel">
    <p>기준 전신은 유지하고 보완 레이어의 가까운 누락 부분만 추가합니다. 바닥 그림자와 얼굴을 직접 확인하세요.</p>
    <label>기준 레이어 <select value={base} disabled={busy} onChange={e=>{const value=Number(e.target.value);setBase(value);setSupplements(old=>old.filter(i=>i!==value));}}>{result.layers.slice(1).map((_,i)=><option key={i+2} value={i+2}>레이어 {i+2}</option>)}</select></label>
    {result.layers.slice(1).map((_,i)=>{const n=i+2;return <label key={n}><input type="checkbox" checked={supplements.includes(n)} disabled={busy || n===base} onChange={e=>setSupplements(old=>e.target.checked?[...old,n]:old.filter(i=>i!==n))}/> 레이어 {n} 누락 부분 보완</label>;})}
    <label><input type="checkbox" checked={removeShadow} disabled={busy} onChange={e=>setRemoveShadow(e.target.checked)}/> 하단의 떨어진 반투명 그림자 정리</label>
    <div className="ui-action-row"><button type="button" disabled={busy} onClick={create}>결합 후보 만들기</button></div><p role="status">{message}</p>
  </div></details>;
}

function OrderedLayerComposites({id,result,revision,onCreated}){
  const [busy,setBusy]=useState(false),[message,setMessage]=useState('');
  async function create(){setBusy(true);setMessage('');try{
    const response=await fetch(`/management/assistant/layered-ordered/${id}/${result.attempt}`,{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
    if(!response.ok)throw new Error('순차 병합 후보를 만들지 못했습니다.');
    await response.json();setMessage('순차 병합 후보를 만들었습니다.');onCreated();
  }catch(error){setMessage(error.message || '순차 병합 후보를 만들지 못했습니다.');}finally{setBusy(false);}}
  const entries=[[4],[4,3],[4,3,2]].map((layers,index)=>result.ordered_composites?.find(item=>item.index===10+index) || {layers,available:false,notCreated:true});
  return <section aria-label="순차 레이어 병합 결과"><div className="ui-action-row"><button type="button" disabled={busy} onClick={create}>{result.ordered_composites ? '순차 병합 다시 만들기' : '순차 병합 후보 만들기'}</button></div><p role="status">{message}</p>
    <LayerGallery label="순차 레이어 병합 결과" items={entries.map(item=>({name:`${item.layers.join(' + ')} 병합`,url:item.available ? item.url+`?v=${revision}` : null,description:item.available ? (item.excluded_background?.length ? `배경 판정 제외: ${item.excluded_background.join(', ')}` : '') : (item.notCreated ? '아직 생성되지 않았습니다.' : '전경 경계를 확인하지 못해 병합본을 만들지 않았습니다.')}))}/>
  </section>;
}

function LayerResult({id}){
  const [result,setResult]=useState(null),[error,setError]=useState(""),[revision,refresh]=useState(0);
  useEffect(()=>{
    const controller=new AbortController();
    let timer;
    async function poll(){
      try{
        const next=await managementCommand(service,"status",{id},{signal:controller.signal});
        if(controller.signal.aborted)return;
        setResult(next);setError("");
        if(!["running","queued"].includes(next.status))return;
      }catch(problem){if(controller.signal.aborted)return;setError(problem.message);return;}
      timer=setTimeout(poll,5000);
    }
    poll();
    return ()=>{controller.abort();clearTimeout(timer);};
  },[id,revision]);
  return <section className="media-result-card"><h3>분리 결과</h3>
    <JobIdentifier id={id} action={<button onClick={()=>refresh(n=>n+1)}>결과 새로고침</button>}/>
    {error && <p role="alert">{error}</p>}
    {!result && !error && <p role="status">분리 결과를 불러오는 중입니다.</p>}
    {result && <><JobStatus state={result.status} quality={result.quality}/><GenerationProgress job={result} jobId={id} service={service}/>
      <GeneratorJobControls service={service} id={id} state={result.status} showActions={false} refresh={()=>refresh(n=>n+1)}/>
      {result.layers && <RepresentativeLayer id={id} result={result} onChange={quality=>setResult(current=>({...current,quality}))}/>}
      {result.layers?.length > 0 && <h4>분리 레이어</h4>}
      <LayerGallery label="분리 레이어" items={(result.layers ?? []).map((url,i)=>({url,name:`레이어 ${i+1}`}))}/>
      {result.layers?.length > 1 && <ManualLayerComposite key={result.attempt} id={id} result={result} onCreated={()=>refresh(n=>n+1)}/>}
      <h4>레이어 병합 결과 · 검수 필요</h4>
      {result.layers?.length===4 && <OrderedLayerComposites key={result.attempt} id={id} result={result} revision={revision} onCreated={()=>refresh(n=>n+1)}/>}
      <details><summary>기존 개별·선화 병합 결과</summary>
      {result.edge_merges?.length > 0 && <LayerGallery label="기존 개별 병합본" items={result.edge_merges.map(({layer,url})=>({url,name:`레이어 ${layer} 경계 병합본`}))}/>}
      {result.line_composite && <LayerGallery label="기존 선화 결합 후보" items={[{url:result.line_composite.url,name:`레이어 ${result.line_composite.base} + ${result.line_composite.line} 결합본`}]}/>}
      </details>
      {result.manual_composite && <><h4>선택 레이어 결합 후보 · 검수 필요</h4><LayerGallery label="선택 레이어 결합 후보" items={[{url:result.manual_composite.url+`?v=${revision}`,name:'선택 레이어 결합 후보'}]}/></>}
    </>}
  </section>;
}

export default function LayeredPage({embedded=false}){
  const query=new URLSearchParams(location.search);
  const currentSessionId=query.get("session");
  const historyView=!embedded && query.get("view")==="history";
  const inputBox=useRef(null);
  function focusInput(){
    const region=inputBox.current;
    if(!region)return;
    region.closest("details").open=true;
    focusGeneratorRegion(region);
  }
  return <article className="vace-page generator-page-common">
    <GeneratorPageIdentity service={service} embedded={embedded} returnHref="/management/" returnLabel="관리 화면" changelogCard/>
    <GeneratorUsage generator={service} title="사용설명서"/>
    <nav className="generator-section-navigation" aria-label="생성기 페이지 이동">
      {historyView ? <><a href={layeredInputHref(currentSessionId)}>생성기 입력폼</a><span aria-current="page">생성 이력</span></> :
        <>{embedded ? <button type="button" onClick={focusInput}>생성 입력</button> : <span aria-current="page">생성기 입력폼</span>}<a href={toolHistoryLink(layeredToolId,currentSessionId)} target="_blank" rel="noopener">생성 이력 (새 탭)</a></>}
    </nav>
    {historyView ? <StandaloneGeneratorHistory service={service} readJob={readLayeredHistoryInput}
      restore={(_,record)=>location.assign(layeredInputHref(currentSessionId,record.id))}
      renderResult={id=><LayerResult key={id} id={id}/>}/> : <LayerInput inputBox={inputBox}/>}
  </article>;
}

function LayerInput({inputBox}){
  const [file,setFile]=useState(null),[prompt,setPrompt]=useState(""),[layers,setLayers]=useState(4),[seed,setSeed]=useState("42");
  const [engine,setEngine]=useState("diffusers"),[model,setModel]=useState(null);
  const [pending,setPending]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
  const [checking,setChecking]=useState(false),[imageError,setImageError]=useState(false),[previewError,setPreviewError]=useState(false);
  const [job,setJob]=useState(()=>new URLSearchParams(location.search).get("job"));
  const [restoring,setRestoring]=useState(()=>new URLSearchParams(location.search).has("restore"));
  const submitLock=useRef(false),reviewButton=useRef(null),reviewBox=useRef(null);
  const [mergeEdges,setMergeEdges]=useState(true);
  const [cleanBackground,setCleanBackground]=useState(true);
  const effectiveSteps=engine==="lightx2v" ? 50 : 10;
  const count=engine==="lightx2v" ? 4 : layers;
  const seedValid=seed.trim()!=="" && Number.isInteger(Number(seed)) && Number(seed)>=0 && Number(seed)<=2147483647;
  const engineIssue=engine==="lightx2v" && model?.lightx2v_issue;
  const reasons=[!model?.generation_ready && "모델 준비 상태를 확인하세요.",engineIssue,checking && "이미지를 확인하고 있습니다.",
    (imageError || previewError) && "이미지를 다시 확인하세요.",!file && "원본 PNG 한 장을 선택하세요.",!prompt.trim() && "이미지 설명을 입력하세요.",!seedValid && "시드 범위를 확인하세요."];
  useEffect(()=>{
    const id=new URLSearchParams(location.search).get("restore");
    if(!id)return;
    const controller=new AbortController();
    readJob(id,{signal:controller.signal}).then(({request:r})=>{
      const bytes=Uint8Array.from(atob(r.images[0]),c=>c.charCodeAt(0));
      setFile(new File([bytes],"reference-1.png",{type:"image/png"}));setEngine(r.engine ?? "diffusers");setLayers(r.layers);setMergeEdges(r.merge_edges ?? true);setCleanBackground(r.clean_background ?? false);setPrompt(r.prompt);setSeed(String(r.seed));
      setNotice(r.engine!=="lightx2v" && r.steps!==10 ? "입력을 복원했습니다. 새 작업은 Diffusers 10스텝으로 생성합니다." : "작업 "+id+"의 입력을 복원했습니다.");inputBox.current?.focus();
    }).catch(e=>{if(!controller.signal.aborted)setError(e.message);}).finally(()=>{
      if(!controller.signal.aborted){setRestoring(false);const url=new URL(location.href);url.searchParams.delete("restore");history.replaceState(history.state,"",url);}
    });
    return ()=>controller.abort();
  },[]);
  useEffect(()=>{if(pending)reviewBox.current?.focus();},[pending]);
  async function review(){
    if(reasons.some(Boolean) || submitLock.current)return;
    submitLock.current=true;setBusy(true);setError("");
    try{
      const bitmap=await createImageBitmap(file);
      const size=bitmap.width+"×"+bitmap.height;bitmap.close();
      const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(",")[1]);reader.onerror=()=>reject(new Error("PNG를 다시 선택하세요."));reader.readAsDataURL(file);});
      setPending({name:file.name,size,payload:{action:"generate",images:[data],prompt,engine,steps:effectiveSteps,layers:count,merge_edges:mergeEdges,clean_background:cleanBackground,seed:Number(seed)}});
    }catch(e){setError(e.message);}finally{submitLock.current=false;setBusy(false);}
  }
  async function submit(){
    if(!pending || submitLock.current || reasons.some(Boolean))return;
    submitLock.current=true;setBusy(true);setError("");
    try{
      const next=await managementCommand(service,"generate",pending.payload);
      if(!validGenerationJobId(next.id))throw new Error("접수 여부를 생성 이력에서 확인하세요.");
      setJob(next.id);setPending(null);setNotice("GPU 대기열에 접수했습니다.");
      const url=new URL(location.href);url.searchParams.set("job",next.id);history.replaceState(history.state,"",url);
    }catch(e){setError(e.message);}finally{submitLock.current=false;setBusy(false);}
  }
  const locked=busy || Boolean(pending) || restoring;
  return <>
    <GeneratorSectionCard title="모델 준비"><ModelReadiness service={service} onStatus={setModel}/></GeneratorSectionCard>
    <GeneratorSectionCard title="생성 입력" summary="원본 PNG와 레이어 분리 설정" defaultOpen>
      <div role="group" aria-label="레이어 분리 입력" tabIndex={-1} ref={inputBox}><fieldset className="dwpose-workflow" disabled={locked}><legend className="generator-visually-hidden">레이어 분리 입력</legend>
        <ReferenceImageInput label="원본 PNG 한 장 (필수) · 불투명 RGB/RGBA" accept="image/png" maxBytes={3000000} source={file} disabled={locked} onChange={setFile} onCheckingChange={setChecking} onErrorChange={setImageError} onPreviewErrorChange={setPreviewError}/>
        <label>이미지 설명<span className="auto-grow-textarea" data-value={prompt}><textarea required value={prompt} onChange={e=>setPrompt(e.target.value)}/></span></label>
        <PromptWordCount text={prompt} final/>
        <div className="generator-settings-grid layered-settings">
          <label>실행 엔진<select value={engine} onChange={e=>setEngine(e.target.value)}><option value="diffusers">Diffusers</option><option value="lightx2v">LightX2V · 실험</option></select></label>
          {engine==="lightx2v" ? <p>공식 설정 · 레이어 4개 · ROCm 추론 미검증</p> : <label>레이어 수<select value={layers} onChange={e=>setLayers(Number(e.target.value))}>{[2,3,4].map(n=><option key={n}>{n}</option>)}</select></label>}
        </div>
        <p>640×640 추론 · {effectiveSteps}스텝 · 결과는 원본 크기로 저장</p>
        <label><input type="checkbox" checked={mergeEdges} onChange={e=>setMergeEdges(e.target.checked)}/> 전신 경계 병합본 추가</label>
        <label><input type="checkbox" checked={cleanBackground} onChange={e=>setCleanBackground(e.target.checked)}/> 가장자리와 연결된 밝은 배경 무늬 정리</label>
        <p>밝은 단색 배경에서만 적용하며 원본과 캐릭터 경계는 보존합니다. 결과 품질은 별도 검수하세요.</p>
        <SeedInput value={seed} onChange={setSeed} max={2147483647} error={seedValid ? "" : "0부터 2,147,483,647까지의 정수로 입력하세요."}/>
        <ActionButton variant={pending ? undefined : "primary"} buttonRef={reviewButton} reasons={reasons} onClick={review}>생성 요청 검토</ActionButton>
      </fieldset></div>
    </GeneratorSectionCard>
    {pending && <section className="fun-request-review" ref={reviewBox} tabIndex={-1} aria-label="생성 요청 확인"><h2>생성 요청 확인</h2>
      <p>원본 1장 · {pending.name} · {engineLabels[engine]} · 레이어 {count}개 · 시드 {seed}</p><p>640×640 추론 · {effectiveSteps}스텝 · 최종 {pending.size}</p>
      <p>전신 경계 병합 · {pending.payload.merge_edges ? "사용" : "미사용"}</p>
      <p>밝은 연결 배경 정리 · {pending.payload.clean_background ? "사용" : "미사용"}</p>
      <ReviewPrompt text={pending.payload.prompt} label="최종 프롬프트"/><GpuQueueSummary/>
      <GenerationReviewActions busy={busy} disabledReason={reasons.filter(Boolean).join(" ")} onConfirm={submit} onCancel={()=>{setPending(null);requestAnimationFrame(()=>reviewButton.current?.focus());}}/>
    </section>}
    {notice && <p role="status">{notice}</p>}{error && <p role="alert">{error}</p>}
    {validGenerationJobId(job) && <LayerResult key={job} id={job}/>}
  </>;
}
