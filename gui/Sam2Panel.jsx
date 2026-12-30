import React,{useEffect,useRef,useState} from 'react';
import {managementCommand} from './managementCommand.js';
import {managementServiceIds as services,managementCommandIds as commands} from './managementIds.mjs';
import HistoryCleanup from './HistoryCleanup.jsx';
import {videoData} from './videoInputs.js';
import {layers,protection} from './videoMasks.mjs';
import {samSource,samPoint,importSamLayer,downloadSam,samState} from './sam2.mjs';

const row={display:'flex',flexWrap:'wrap',alignItems:'center',gap:'.6rem'};
const call=(command,payload)=>managementCommand(services.sam2,command,payload);
const labels={[samState.active]:'추적 중',[samState.failed]:'실패',[samState.done]:'완료',[samState.canceled]:'취소됨'};
const maxObjects=4,maxPoints=64;

function PointEditor({file,meta,objects,setObjects}){
  const [target,select]=useState(0),[label,setLabel]=useState(1),[ready,setReady]=useState(false);
  const [error,setError]=useState(''),[zoom,setZoom]=useState(1);
  const video=useRef(),canvas=useRef();
  const index=Math.min(target,objects.length-1);
  const points=objects[index];
  useEffect(()=>{
    const url=URL.createObjectURL(file);
    video.current.src=url;
    return ()=>URL.revokeObjectURL(url);
  },[file]);
  useEffect(()=>{
    if(!ready)return;
    const ctx=canvas.current.getContext('2d');
    ctx.drawImage(video.current,0,0,meta.width,meta.height);
    objects.forEach((group,i)=>{
      ctx.globalAlpha=i===index ? 1 : .38;
      for(const [x,y,include] of group){
        ctx.beginPath();ctx.arc(x,y,8,0,2*Math.PI);
        ctx.fillStyle=include ? '#16e5df' : '#ff735c';ctx.fill();
        ctx.strokeStyle='#181818';ctx.lineWidth=2;ctx.stroke();
        ctx.beginPath();ctx.moveTo(x-5,y);ctx.lineTo(x+5,y);
        if(include){ctx.moveTo(x,y-5);ctx.lineTo(x,y+5);}
        ctx.stroke();
      }
    });
    ctx.globalAlpha=1;
  },[objects,ready,index,meta]);
  function replace(next){setObjects(objects.map((group,i)=>i===index ? next : group));}
  function add(point){if(ready && points.length<maxPoints)replace([...points,point]);}
  const [x,setX]=useState(''),[y,setY]=useState('');
  const valid=(n,limit)=>n!=='' && Number.isInteger(Number(n)) && n>=0 && n<limit;
  return <>
    <div style={row}>
      {objects.map((group,i)=><button type="button" key={i} aria-pressed={i===index} onClick={()=>select(i)}>대상 {i+1} · {group.length}점</button>)}
      {objects.length<maxObjects && <button type="button" onClick={()=>{select(objects.length);setObjects([...objects,[]]);}}>대상 추가</button>}
      {objects.length>1 && <button type="button" onClick={()=>{setObjects(objects.filter((_,i)=>i!==index));select(0);}}>선택 대상 삭제</button>}
    </div>
    <p>첫 프레임에서 남길 대상 안쪽을 찍으세요. 검은 별도 대상으로 만들고 손과 몸에 제외점을 찍어 보세요.</p>
    <div style={row}>
      <button type="button" aria-pressed={label===1} onClick={()=>setLabel(1)}>＋ 포함</button>
      <button type="button" aria-pressed={label===0} onClick={()=>setLabel(0)}>− 제외</button>
      {points.length>0 && <button type="button" onClick={()=>replace(points.slice(0,-1))}>마지막 점 취소</button>}
      <label>확대 <select value={zoom} onChange={e=>setZoom(Number(e.target.value))}>{[1,2,4].map(n=><option key={n} value={n}>{n}×</option>)}</select></label>
    </div>
    <video ref={video} hidden muted preload="auto" onLoadedData={()=>setReady(true)} onError={()=>setError('첫 프레임을 읽지 못했습니다.')}/>
    {error && <p role="alert">{error}</p>}
    <div style={{maxHeight:'50vh',overflow:'auto',maxWidth:meta.width}}>
      <canvas ref={canvas} width={meta.width} height={meta.height} aria-label="첫 프레임 대상 점 지정" style={{width:zoom*100+'%',maxWidth:'none',cursor:'crosshair'}} onClick={e=>add(samPoint(e,meta,label))}/>
    </div>
    <div style={row}>
      <label>X <input type="text" inputMode="numeric" value={x} onChange={e=>setX(e.target.value)}/></label>
      <label>Y <input type="text" inputMode="numeric" value={y} onChange={e=>setY(e.target.value)}/></label>
      <button type="button" disabled={!ready || !valid(x,meta.width) || !valid(y,meta.height) || points.length>=maxPoints} onClick={()=>add([Number(x),Number(y),label])}>좌표 추가</button>
      <span>왼쪽 위 기준 0~{meta.width-1}, 0~{meta.height-1} · 대상별 최대 64점</span>
    </div>
  </>;
}

function ResultPreview({job}){
  const [frame,seek]=useState(1),[image,setImage]=useState(null),[error,setError]=useState('');
  const [light,setLight]=useState(false);
  useEffect(()=>{
    const controller=new AbortController();
    const timer=setTimeout(async()=>{
      try{
        const result=await managementCommand(services.sam2,commands.samPreview,{id:job.id,frame},{signal:controller.signal});
        if(!controller.signal.aborted){setError('');setImage(result);}
      }catch(e){if(!controller.signal.aborted)setError(e.message);}
    },120);
    return ()=>{clearTimeout(timer);controller.abort();};
  },[job.id,frame]);
  return <div>
    <div style={row}>
      <label>결과 프레임 {frame}/{job.frames} <input type="range" min="1" max={job.frames} value={frame} onChange={e=>seek(Number(e.target.value))}/></label>
      <button type="button" onClick={()=>setLight(!light)}>{light?'어두운 배경':'밝은 배경'}</button>
    </div>
    {error && <p role="alert">{error}</p>}
    {image?.frame===frame ? <img src={'data:image/png;base64,'+image.png} style={{maxWidth:'100%',maxHeight:'48vh',background:light?'#f3f4f6':'#232634'}} alt={frame+'번 분리 결과'}/> :
      !error && <p>프레임을 불러오는 중…</p>}
  </div>;
}

function JobStatus({job}){
  const running=job.status===samState.active;
  return <div>
    <p>{job.id} · {labels[job.status]} · {job.processed}/{job.frames}프레임 · 대상 {job.objects.length}개</p>
    {running && <><progress value={job.processed} max={job.frames}/>
      <p>{job.cancel_requested ? '취소 요청 처리 중' : job.processed===job.frames ? '파일 묶는 중' :
        job.estimate?.remaining==null ? '예상 시간 계산 중' :
        '예상 '+job.estimate.estimated_progress+'% · 총 '+job.estimate.total_seconds+'초 · '+job.estimate.remaining+'초 남음 · 완료 예상 '+new Date(job.estimate.completion).toLocaleTimeString()}</p>
      {job.estimate && <p>{job.estimate.scope} · {job.estimate.basis} · 표본 {job.estimate.sample_count}건</p>}</>}
    {job.error && <p role="alert">{job.error}</p>}
    {!!job.missing?.length && <p>대상이 사라진 프레임 · {job.missing.join(', ')}</p>}
  </div>;
}

export default function Sam2Panel({file,edit,onImport}){
  const [meta,setMeta]=useState(null),[objects,setObjects]=useState([[]]),[tag,setTag]=useState('');
  const [jobs,setJobs]=useState([]),[selected,setSelected]=useState(''),[busy,setBusy]=useState(false);
  const [error,setError]=useState(''),[notice,setNotice]=useState(''),[inputError,setInputError]=useState('');
  const [review,setReview]=useState(false),[layer,setLayer]=useState(protection),[number,setNumber]=useState(1);
  const [confirmCancel,setConfirmCancel]=useState(false);
  const latest=useRef({}),pending=useRef(false);
  latest.current={file,edit};
  const job=jobs.find(item=>item.id===selected);
  const running=jobs.find(item=>item.status===samState.active);
  const reason=running ? '실행 중인 SAM 작업이 끝난 뒤 새로 추적할 수 있습니다.' :
    !tag.trim() ? '추적 이력 태그를 입력하세요.' :
    objects.some(group=>!group.some(point=>point[2])) ? '모든 대상에 포함점을 추가하세요.' : '';
  function choose(id){setSelected(id);setNumber(1);setConfirmCancel(false);}
  async function perform(task){
    if(pending.current)return;
    pending.current=true;setBusy(true);setError('');setNotice('');
    try{await task();}catch(e){setError(e.message);}finally{pending.current=false;setBusy(false);}
  }
  function refresh(){
    choose('');
    return perform(async()=>setJobs((await call(commands.history)).jobs));
  }
  useEffect(()=>{refresh();},[]);
  useEffect(()=>{
    let live=true;
    setMeta(null);setObjects([[]]);setReview(false);setInputError('');setNotice('');
    if(file)samSource(file).then(info=>{if(live)setMeta(info);}).catch(e=>{if(live)setInputError(e.message);});
    return ()=>{live=false;};
  },[file]);
  function update(state){setJobs(old=>old.map(item=>item.id===state.id ? state : item));}
  useEffect(()=>{
    if(!running || busy)return;
    let live=true;
    const timer=setTimeout(async()=>{
      try{
        const next=await call(commands.status,{id:running.id});
        if(live)update(next);
      }catch(e){if(live)setError(e.message+' · 이력을 새로고침하세요.');}
    },3000);
    return ()=>{live=false;clearTimeout(timer);};
  },[running,busy]);
  function submit(){
    perform(async()=>{
      const video=await videoData(file);
      if(file!==latest.current.file)throw Error('원본이 변경됐습니다.');
      const next=await call(commands.generate,{video,objects,history_tag:tag.trim()});
      setJobs(old=>[next,...old]);choose(next.id);setReview(false);
    });
  }
  function apply(){
    perform(async()=>{
      const result=await call(commands.samMasks,{id:job.id,object:number});
      if(file!==latest.current.file || edit!==latest.current.edit)throw Error('원본 또는 편집 영역이 바뀌었습니다. 다시 적용하세요.');
      onImport(importSamLayer(meta,edit,layer,result));
      setNotice('공용 마스크에 적용했습니다. 영역 편집에서 확인하고 사본을 저장하세요.');
    });
  }
  const compatible=meta && job?.source===meta.source;
  return <section className="generator-input-group" aria-label="SAM 2.1 영상 분리" onKeyDown={e=>{if(e.key==='Enter' && e.target.tagName==='INPUT')e.preventDefault();}}>
    <p>CPU · 24fps MP4 · 22~107프레임 · 최대 4개 대상 · 원본 크기 투명 PNG와 대상별 마스크</p>
    {!file && <p>위에서 원본 영상을 선택하세요. 기존 결과는 원본 없이도 다운로드할 수 있습니다.</p>}
    {inputError && <p role="alert">{inputError}</p>}
    {meta && <>
      <fieldset disabled={busy || review}>
        <legend>{meta.width}×{meta.height} · {meta.frames}프레임</legend>
        <PointEditor key={meta.source} {...{file,meta,objects,setObjects}}/>
        <label>추적 이력 태그 <input value={tag} maxLength={80} placeholder="가람·롱소드·흘리기·분리·r1" onChange={e=>setTag(e.target.value)}/></label>
      </fieldset>
      {review ? <div className="generator-request-review">
        <p>{tag} · 대상 {objects.length}개 · {meta.frames}프레임을 CPU로 추적합니다. 창을 닫아도 작업은 계속됩니다.</p>
        <button type="button" disabled={busy || !!reason} onClick={submit}>추적 시작</button>
        <button type="button" disabled={busy} onClick={()=>setReview(false)}>입력 수정</button>
      </div> : <button type="button" disabled={busy || !!reason} onClick={()=>setReview(true)}>추적 요청 검토</button>}
      {reason && <p>{reason}</p>}
    </>}
    {busy && <p role="status">요청 처리 중…</p>}
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <fieldset disabled={busy}>
      <legend>분리 이력 · {jobs.length}건</legend>
      <button type="button" onClick={refresh}>이력 새로고침</button>
      {jobs.map(item=><article key={item.id}>
        <button type="button" aria-expanded={item===job} onClick={()=>choose(item===job?'':item.id)}>
          {item.history_tag} · {item.id} · {labels[item.status]} {item.processed}/{item.frames}
        </button>
        {item===job && <>
          <JobStatus job={job}/>
          {job.status===samState.active && !job.cancel_requested && (confirmCancel ?
            <><button type="button" onClick={()=>perform(async()=>update(await call(commands.cancel,{id:job.id})))}>이 추적 취소 확정</button>
              <button type="button" onClick={()=>setConfirmCancel(false)}>계속 추적</button></> :
            <button type="button" onClick={()=>setConfirmCancel(true)}>추적 취소</button>)}
          {compatible && !review && <button type="button" onClick={()=>{setObjects(job.objects);setTag(job.history_tag);}}>대상 점과 태그 불러오기</button>}
          {job.status===samState.done && <>
            <ResultPreview key={job.id} job={job}/>
            <button type="button" onClick={()=>perform(()=>downloadSam(job,payload=>call(commands.samExport,payload)))}>투명 PNG와 마스크 ZIP 저장</button>
            {!compatible ? <p>레이어로 가져오려면 추적에 사용한 원본 MP4를 선택하세요.</p> :
              meta.frames<39 || (meta.frames-39)%17 ? <p>공용 편집은 39·56·73·90·107프레임에서 가능합니다.</p> :
              <div style={row}>
                <label>대상 <select value={number} onChange={e=>setNumber(Number(e.target.value))}>{job.objects.map((_,i)=><option key={i} value={i+1}>{i+1}</option>)}</select></label>
                <label>적용 레이어 <select value={layer} onChange={e=>setLayer(e.target.value)}>{Object.entries(layers).map(([key,[title]])=><option key={key} value={key}>{title}</option>)}</select></label>
                <button type="button" onClick={apply}>선택 레이어 전체 프레임 교체</button>
                <p>기존 해당 레이어는 덮어씁니다. 남길 대상에는 보호를 선택하세요.</p>
              </div>}
          </>}
        </>}
      </article>)}
      <HistoryCleanup key={selected} service={services.sam2} scopeLabel="SAM 2.1" job={job?.id} state={job?.status}
        blockedReason={running?'추적이 끝난 뒤 삭제하세요.':''}
        onDeleted={message=>{refresh();setNotice(message);}}/>
    </fieldset>
  </section>;
}
