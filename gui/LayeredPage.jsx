import React,{useEffect,useRef,useState} from "react";
import HistoryTagInput from "./HistoryTagInput.jsx";
import RecoverableImage from "./RecoverableImage.jsx";
import CardGallery from "./CardGallery.jsx";
import GalleryIconButton from "./GalleryIconButton.jsx";
import GeneratorPageIdentity from "./GeneratorPageIdentity.jsx";
import {focusGeneratorRegion} from "./GeneratorSectionNavigation.jsx";
import GeneratorSectionCard from "./GeneratorSectionCard.jsx";
import GeneratorUsage from "./GeneratorUsage.jsx";
import ModelReadiness from "./ModelReadiness.jsx";
import ReferenceImageInput from "./ReferenceImageInput.jsx";
import SeedInput from "./SeedInput.jsx";
import {randomSeed} from "./randomSeed.mjs";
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
  if(!response.ok)throw new Error(historyPreview ? (response.status===404 ? "이 작업의 저장 입력을 찾을 수 없습니다. 이력 목록을 새로고침하세요." : "저장 입력을 읽지 못했습니다. 입력 보기를 눌러 다시 시도하세요.") : "저장 입력과 참조 이미지를 확인할 수 없습니다. 현재 입력은 유지됩니다.");
  const storedInput=await response.json();
  if(storedInput?.id!==id || !storedInput.request || typeof storedInput.request!=="object" || Array.isArray(storedInput.request))throw new Error("저장 입력 응답을 확인할 수 없습니다. 다시 조회하세요.");
  if(historyPreview && !Object.hasOwn(storedInput,"restore_error")){
    // 이전 서버는 참조 사본을 검증하지만 저장값을 현재 기본값으로 정규화할 수 있다.
    // 조회는 허용하되 정규화된 값을 원래 입력으로 복원하지 않는다.
    const request=storedInput.request;
    if(!Array.isArray(request.images) || request.images.length!==1 || typeof request.images[0]!=="string" || !request.images[0].startsWith("iVBORw0KGgo"))throw new Error("저장 입력 응답을 확인할 수 없습니다. 다시 조회하세요.");
    return {...storedInput,request:{...request,reference_status:"verified"},restore_error:"이전 서버에서 조회한 설정에는 기본값이 포함될 수 있어 입력폼에 적용할 수 없습니다. 서버 갱신 후 다시 조회하세요."};
  }
  if(historyPreview && typeof storedInput.restore_error!=="string")throw new Error("저장 입력 응답을 확인할 수 없습니다. 다시 조회하세요.");
  return storedInput;
}

function readLayeredHistoryInput(jobId,readOptions){
  return readJob(jobId,{...readOptions,historyPreview:true});
}

function LayerGallery({label,items}){
  if(!items.length)return null;
  return <CardGallery label={label} items={items.map(({url,name,description})=>({id:url || name,url,label:name,description}))} imageUrl={item=>item.url}
    showSearch={false} external={{emptyMessage:"결과가 없습니다."}}
    renderAction={item=>item.url && <LayerActions url={item.url} label={item.label}/>}/>;
}

function LayerActions({url,label}){
  return <div className="choice-buttons">
    <GalleryIconButton icon="open" label={label+" 새 탭에서 열기"} onClick={()=>window.open(url,"_blank","noopener,noreferrer")}/>
    <GalleryIconButton icon="download" label={label+" PNG 저장"} onClick={()=>downloadLayerPng(url,label)}/>
  </div>;
}

function RepresentativePreview({item}){
  const label=`대표 결과 · ${item.label}`;
  return <figure className="layered-representative">
    <RecoverableImage src={item.url} name={label} kind="미리보기" maxHeight={240}/>
    <figcaption className="ui-action-row">
      <strong>{label}</strong>
      <LayerActions url={item.url} label={label}/>
    </figcaption>
  </figure>;
}

function RepresentativeLayer({id,result,onChange}){
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState("");
  const {quality,layers,attempt}=result;
  if(!quality)return <p>전경 판정 자료를 확인할 수 없습니다.</p>;
  const options=layers.map((url,index)=>({url,index,label:`레이어 ${index+1}`}));
  // 이미 사용자가 선택한 이전 결과는 보존하되 새 선택지로 제공하지 않는다.
  if(quality.manual){
    for(const {layer,url} of result.edge_merges ?? [])if(layers.length+layer-1===quality.index)options.push({url,index:quality.index,label:`이전 선택 · 레이어 ${layer} 경계 병합본`});
    if(result.line_composite?.index===quality.index)options.push({url:result.line_composite.url,index:quality.index,label:'이전 선택 · 선화 결합본'});
  }
  if(result.manual_composite)options.push({url:result.manual_composite.url,index:result.manual_composite.index,label:'이전 수동 결합 결과'});
  for(const item of result.ordered_composites ?? [])if(item.available)options.push({url:item.url,index:item.index,label:`${item.layers.join(' + ')} 병합`});
  if(result.selected_composite?.available)options.push({url:result.selected_composite.url,index:result.selected_composite.index,label:`${result.selected_composite.layers.join(' + ')} 선택 병합`});
  const chosen=options.find(option=>option.index===quality.index);
  const inspection=!chosen && options.find(option=>option.index===quality.inspection_index);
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
    <p role="status">{quality.manual ? '선택 결과 판정' : '자동 판정'} · {quality.state} · 전경 일치율 {quality.score}%</p>
    {quality.alpha && <p>외부 배경 제거 {quality.alpha.removed}픽셀 · 잔존 {quality.alpha.remaining}픽셀 · 최대 알파 {quality.alpha.max_alpha} · 내부 투명 검수 후보 {quality.alpha.interior_candidates}픽셀</p>}
    <label>대표 결과<select disabled={saving} value={quality.manual ? quality.index : "auto"} onChange={e=>select(e.target.value)}>
      <option value="auto">자동 선택{[4,5,6,7,8].includes(layers.length) && (result.merge_edges ?? Boolean(result.edge_merges?.length)) ? ` · ${layers.length} + ${layers.length-1} 병합` : ''}</option>
      {options.map(option=><option key={option.index} value={option.index}>{option.label}</option>)}
    </select></label>
    {error && <p role="alert">{error}</p>}
    {chosen ? <RepresentativePreview item={chosen}/>
      : inspection ? <><p>자동 판정이 실패해 대표 결과로 적용하지 않았습니다. 아래 후보를 검수하고 필요하면 직접 선택하세요.</p><LayerGallery label="실패 후보 검수" items={[{url:inspection.url,name:`검수용 실패 후보 · ${inspection.label}`}]}/></>
      : <p>표시할 기본 병합 후보가 없습니다. 아래 분리 레이어를 검수하고 병합할 수 있습니다.</p>}
  </section>;
}

function OrderedLayerComposites({id,result,revision,onCreated}){
  const [busy,setBusy]=useState(false),[message,setMessage]=useState('');
  const [selected,setSelected]=useState(()=>[result.layers.length,result.layers.length-1]);
  const attempted=useRef(false);
  useEffect(()=>{if(!attempted.current && (result.merge_edges ?? Boolean(result.edge_merges?.length)) && !result.ordered_composites){attempted.current=true;create();}},[result.attempt,result.merge_edges,result.ordered_composites]);
  async function create(layers){setBusy(true);setMessage('');try{
    const response=await fetch(`/management/assistant/layered-ordered/${id}/${result.attempt}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(layers ? {layers} : {})});
    if(!response.ok)throw new Error('레이어 병합 결과를 만들지 못했습니다.');
    await response.json();setMessage(layers ? '선택 병합 결과를 만들었습니다. 대표 결과에서 적용할 수 있습니다.' : '기본 병합 결과를 만들었습니다.');onCreated();
  }catch(error){setMessage(error.message || '레이어 병합 결과를 만들지 못했습니다.');}finally{setBusy(false);}}
  const count=result.layers.length;
  const entries=[result.ordered_composites?.find(item=>item.index===11) || {layers:[count,count-1],available:false,notCreated:true},...(result.selected_composite ? [result.selected_composite] : [])];
  return <section aria-label="레이어 병합 결과"><p>마지막 두 레이어를 기본 병합하여 자동 선택합니다. 다른 조합은 레이어를 선택하세요.</p>
    <fieldset><legend>추가 병합할 레이어</legend><div className="ui-action-row">{result.layers.map((_,i)=><label key={i}><input type="checkbox" checked={selected.includes(i+1)} onChange={e=>setSelected(current=>e.target.checked ? [...current,i+1] : current.filter(n=>n!==i+1))}/> 레이어 {i+1}</label>)}</div><button type="button" disabled={busy || !selected.length} onClick={()=>create(selected)}>선택 레이어 병합</button></fieldset><p role="status">{message}</p>
    <LayerGallery label="레이어 병합 결과" items={entries.map(item=>({name:`${item.layers.join(' + ')} 병합`,url:item.available ? item.url+`?v=${revision}` : null,description:item.available ? (item.excluded_background?.length ? `배경 판정 제외: ${item.excluded_background.join(', ')}` : '') : (item.notCreated ? '아직 생성되지 않았습니다.' : '전경 경계를 확인하지 못해 병합본을 만들지 않았습니다.')}))}/>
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
      <h4>레이어 병합 결과 · 검수 필요</h4>
      {[4,5,6,7,8].includes(result.layers?.length) && <OrderedLayerComposites key={result.attempt} id={id} result={result} revision={revision} onCreated={()=>refresh(n=>n+1)}/>}
      {result.manual_composite && <><h4>이전 수동 결합 결과 · 검수 필요</h4><LayerGallery label="이전 수동 결합 결과" items={[{url:result.manual_composite.url+`?v=${revision}`,name:'이전 수동 결합 결과'}]}/></>}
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
  return <article className="media-generator-page generator-page-common">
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
  const [file,setFile]=useState(null),[prompt,setPrompt]=useState(""),[layers,setLayers]=useState(8),[seed,setSeed]=useState(()=>{try{return String(randomSeed(2147483647));}catch{return "";}});
  const [engine,setEngine]=useState("diffusers"),[model,setModel]=useState(null);
  const [historyTag,setHistoryTag]=useState("");
  const [pending,setPending]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
  const [checking,setChecking]=useState(false),[imageError,setImageError]=useState(false),[previewError,setPreviewError]=useState(false);
  const [job,setJob]=useState(()=>new URLSearchParams(location.search).get("job"));
  const [restoring,setRestoring]=useState(()=>new URLSearchParams(location.search).has("restore"));
  const submitLock=useRef(false),reviewButton=useRef(null),reviewBox=useRef(null);
  const [mergeEdges,setMergeEdges]=useState(true);
  const [cleanBackground,setCleanBackground]=useState(true);
  const effectiveSteps=10;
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
      setFile(new File([bytes],"reference-1.png",{type:"image/png"}));setEngine(r.engine ?? "diffusers");setLayers(r.layers);setMergeEdges(r.merge_edges ?? true);setCleanBackground(r.clean_background ?? false);setPrompt(r.prompt);setSeed(String(r.seed));setHistoryTag(r.history_tag ?? "");
      setNotice(r.steps!==10 ? "입력을 복원했습니다. 새 작업은 Diffusers 10스텝으로 생성합니다." : "작업 "+id+"의 입력을 복원했습니다.");inputBox.current?.focus();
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
      setPending({name:file.name,size,payload:{action:"generate",images:[data],prompt,engine,steps:effectiveSteps,layers:count,merge_edges:mergeEdges,clean_background:cleanBackground,seed:Number(seed),history_tag:historyTag.trim()}});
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
          <p>실행 엔진 · Diffusers</p>
          {engine==="lightx2v" ? <p>공식 설정 · 레이어 4개 · ROCm 추론 미검증</p> : <label>레이어 수<select value={layers} onChange={e=>setLayers(Number(e.target.value))}>{[5,8].map(n=><option key={n}>{n}</option>)}</select></label>}
        </div>
        <p>640×640 추론 · {effectiveSteps}스텝 · 결과는 원본 크기로 저장</p>
        <label><input type="checkbox" checked={mergeEdges} onChange={e=>setMergeEdges(e.target.checked)}/> 전신 경계 병합본 추가</label>
        <label><input type="checkbox" checked={cleanBackground} onChange={e=>setCleanBackground(e.target.checked)}/> 가장자리와 연결된 밝은 배경 무늬 정리</label>
        <p>밝은 단색 배경에서만 적용하며 원본과 캐릭터 경계는 보존합니다. 결과 품질은 별도 검수하세요.</p>
        <HistoryTagInput value={historyTag} onChange={setHistoryTag}/>
        <SeedInput value={seed} onChange={setSeed} max={2147483647} error={seedValid ? "" : "0부터 2,147,483,647까지의 정수로 입력하세요."}/>
        <ActionButton variant={pending ? undefined : "primary"} buttonRef={reviewButton} reasons={reasons} onClick={review}>생성 요청 검토</ActionButton>
      </fieldset></div>
    </GeneratorSectionCard>
    {pending && <section className="generator-request-review" ref={reviewBox} tabIndex={-1} aria-label="생성 요청 확인"><h2>생성 요청 확인</h2>
      <p>원본 1장 · {pending.name} · {engineLabels[engine]} · 레이어 {count}개 · 시드 {seed}</p><p>640×640 추론 · {effectiveSteps}스텝 · 최종 {pending.size}</p>
      <p>전신 경계 병합 · {pending.payload.merge_edges ? "사용" : "미사용"}</p>
      <p>밝은 연결 배경 정리 · {pending.payload.clean_background ? "사용" : "미사용"}</p>
      <p>생성 이력 태그 · {pending.payload.history_tag || "없음"}</p>
      <ReviewPrompt text={pending.payload.prompt} label="최종 프롬프트"/><GpuQueueSummary/>
      <GenerationReviewActions busy={busy} disabledReason={reasons.filter(Boolean).join(" ")} onConfirm={submit} onCancel={()=>{setPending(null);requestAnimationFrame(()=>reviewButton.current?.focus());}}/>
    </section>}
    {notice && <p role="status">{notice}</p>}{error && <p role="alert">{error}</p>}
    {validGenerationJobId(job) && <LayerResult key={job} id={job}/>}
  </>;
}
