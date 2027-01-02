import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import React,{useEffect,useMemo,useRef,useState} from 'react';
import GeneratorSectionCard from './GeneratorSectionCard.jsx';
import {managementCommand} from './managementCommand.js';
import {DecimalStepField} from "./RatioField.jsx";
import {spriteAction} from './spriteSheetIds.mjs';
import {alignment,comparisonSide,motionArea,facing,motionScope,endAt,catalog,loadMotionClips,segment,preset,timeline,stage,pair,compare,candidates,exportComparison} from './motionLab.mjs';

const sequences={
  [motionArea.field]: [['야외필드', spriteAction.idle, spriteAction.walk, spriteAction.idle]],
  [motionArea.battle]: [
    ['공격', spriteAction.ready, spriteAction.attack, spriteAction.ready],
    ['피격', spriteAction.ready, spriteAction.hurt, spriteAction.ready],
  ]
};
function initial(clips){
  const seq=sequences[motionScope(clips[0])].find(([, ...actions])=>actions.every(a=>clips.some(c=>c.action===a)));
  return seq?preset(clips,seq.slice(1)):clips.slice(0,3).map(segment);
}
function NumberField({label,value,onChange,min=-512,max=512,step=.5}){
  const [draft,setDraft]=useState(null);
  const valid=draft===null||(draft!==''&&Number.isFinite(+draft)&&+draft>=min&&+draft<=max&&(step!==1||Number.isInteger(+draft)));
  return <div onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))setDraft(null);}}>
    <DecimalStepField label={label} min={min} max={max} increment={step} inputStep={step===1?'1':'any'}
      value={draft??value} invalid={!valid} onChange={text=>{
        setDraft(text);
        if(text!==''&&+text>=min&&+text<=max&&(step!==1||Number.isInteger(+text)))onChange(+text);
      }}/>
  </div>;
}
function Preview({title,frame,guides,previous}){
  const ref=useRef(null);
  useEffect(()=>{
    const ctx=ref.current.getContext('2d'),{width,height,ground}=stage;
    ctx.putImageData(new ImageData(frame.data,width,height),0,0);
    if(guides.ghost&&previous){
      const layer=document.createElement('canvas');layer.width=width;layer.height=height;
      layer.getContext('2d').putImageData(new ImageData(previous.data,width,height),0,0);
      ctx.globalAlpha=.28;ctx.drawImage(layer,0,0);ctx.globalAlpha=1;
    }
    const theme=getComputedStyle(ref.current);ctx.fillStyle=theme.getPropertyValue('--accent-light').trim();
    if(guides.ground)ctx.fillRect(0,ground,width,1);
    if(guides.height)ctx.fillRect(0,ground-180,width,1);
    if(guides.anchor){
      ctx.fillStyle=theme.getPropertyValue('--state-warning').trim();ctx.fillRect(width/2-7,ground,15,2);ctx.fillRect(width/2,ground-7,2,15);
    }
  },[frame,guides,previous]);
  return <div><strong>{title}</strong><canvas ref={ref} width={stage.width} height={stage.height}
    aria-label={title} style={{display:'block',background:'var(--canvas)',width:'100%',maxWidth:384}}/></div>;
}

function Diagnostics({list,part,left,choose,seek}){
  const result=useMemo(()=>{
    const at=list.findIndex(e=>e.part===part),before=at?at-1:list.length-1;
    const from=pair(list[before],left),to=pair(list[at],left),row=list[at].row;
    const changes=from.map((f,i)=>compare(f,to[i]));
    const loop=row.clip.loop?compare(pair(list[at+row.count-1],left)[1],to[1]):null;
    return {at,changes,loop,options:candidates(from[1],row,left)};
  },[list,part,left]);
  const describe=m=>m?'상단 ΔY '+m.top+'px · 높이 '+m.height+'px · 접지 '+m.foot+'px · 몸통 X '+m.center.toFixed(1)+'px · 실루엣 차이 '+m.shape.toFixed(1)+'%':'측정 불가';
  const [report,setReport]=useState(null);
  const [checking,setChecking]=useState(false);
  async function verify(){
    const before=result.at?result.at-1:list.length-1;
    setChecking(true);
    try{
      const values=await managementCommand(managementServiceIds.characterAnimation,managementCommandIds.motionCompare,{
        previous:comparisonSide(list[before]),following:comparisonSide(list[result.at]),
      });
      setReport({result,values});
    }catch(e){setReport({result,error:e.message});}
    finally{setChecking(false);}
  }
  return <section className="ui-control-panel">
    <div className="ui-action-row"><strong>{list[result.at?result.at-1:list.length-1].part+1} → {part+1}구간 전환</strong>
      <button type="button" onClick={()=>seek(result.at)}>전환 첫 셀 보기</button></div>
    <p>등록본 · {describe(result.changes[0])}</p>
    <p>실험본 · {describe(result.changes[1])}</p>
    <button type="button" disabled={checking} onClick={verify}>선택 셀 양방향 검증</button>
    {report?.result===result&&(report.error?<p role="alert">{report.error}</p>:
      Object.entries(report.values.directions).map(([direction,value])=>
        <p key={direction}>{direction===facing.left?'왼쪽':'오른쪽'} · {describe(value.experiment)}</p>))}
    {result.loop&&<p>실험본 마지막 → 첫 셀 · {describe(result.loop)}</p>}
    {result.options.length>0&&<div className="ui-action-row">시작 후보
      {result.options.map(o=><button type="button" key={o.start} onClick={()=>choose(o.start)}>{o.start}번 · 차이 {o.shape.toFixed(1)}%</button>)}</div>}
    <small>180px 표시 기준 추정치입니다. 무기·망토도 실루엣에 포함됩니다. 후보 순위는 접지와 중심, 높이도 반영합니다.</small>
  </section>;
}

export function MotionExperiment({clips,active,actor}){
  const [selected,setSelected]=useState(motionArea.field);
  const groups=useMemo(()=>{
    const result={[motionArea.field]:[], [motionArea.battle]:[]};
    for(const clip of clips)result[motionScope(clip)].push(clip);
    return result;
  },[clips]);
  const scope=groups[selected].length?selected:motionScope(clips[0]);
  return <>
    <label>사용 위치<select value={scope} onChange={e=>setSelected(e.target.value)}>
      <option value={motionArea.field} disabled={!groups[motionArea.field].length}>야외필드</option>
      <option value={motionArea.battle} disabled={!groups[motionArea.battle].length}>전투액션</option>
    </select></label>
    <p>같은 위치에서 사용하는 모션끼리 비교합니다. 위치를 바꾸면 실험 순서와 보정값이 초기화됩니다.</p>
    <MotionSequence key={actor.key+scope} clips={groups[scope]} active={active} actor={actor}/>
  </>;
}

function MotionSequence({clips,active,actor}){
  const [rows,setRows]=useState(()=>initial(clips)),[cursor,setCursor]=useState(0);
  const [playing,play]=useState(false),[speed,setSpeed]=useState(1);
  const [left,setLeft]=useState(()=>Boolean(rows[0].clip.direction?.endsWith(facing.left)));
  const [guides,setGuides]=useState({ground:true,height:true,anchor:true,ghost:false});
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const job=useRef(null);
  const {list,time}=useMemo(()=>timeline(rows),[rows]);
  const entry=list[cursor],{part,index,row}=entry;
  const frames=useMemo(()=>pair(entry,left),[entry,left]);
  const previous=useMemo(()=>guides.ghost?pair(list[(cursor+list.length-1)%list.length],left):null,[guides.ghost,list,cursor,left]);
  useEffect(()=>()=>job.current?.abort(),[]);
  useEffect(()=>{if(!active){play(false);job.current?.abort();}},[active]);
  useEffect(()=>{
    if(!playing||!active)return;
    let id;
    const start=performance.now()-list[cursor].time/speed;
    function tick(now){
      const ms=Math.max(0,(now-start)*speed)%time;
      setCursor(list.findIndex(e=>e.time+e.duration>ms));
      id=requestAnimationFrame(tick);
    }
    id=requestAnimationFrame(tick);
    return ()=>cancelAnimationFrame(id);
  },[playing,active,speed,list,time]);
  function seek(i){play(false);setCursor((i+list.length)%list.length);}
  function reset(next){play(false);setRows(next);setCursor(0);setError('');}
  function change(i,patch,keep=false){
    play(false);
    setRows(rows.map((r,j)=>i===j?{...r,...patch}:r));
    if(!keep)setCursor(list.findIndex(e=>e.part===i));
  }
  function startAt(i,start){
    const r=rows[i];
    change(i,{start,count:r.clip.loop?r.count:Math.min(r.count,r.clip.cells.length-start+1)});
  }
  function move(i,delta){
    const next=rows.slice();next.splice(i+delta,0,...next.splice(i,1));reset(next);
  }
  async function download(){
    play(false);setBusy(true);setError('');
    const controller=new AbortController();job.current=controller;
    try{
      const bytes=await exportComparison(list,left,controller.signal);
      controller.signal.throwIfAborted();
      const url=URL.createObjectURL(new Blob([bytes],{type:'image/gif'}));
      const link=document.createElement('a');link.href=url;link.download=actor.key.split('/')[1]+'-motion.gif';
      link.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
    }catch(e){if(!controller.signal.aborted)setError(e.message);}
    finally{setBusy(false);}
  }
  const offset=row.offsets[index]||{};
  const cut=endAt(rows,entry,entry.position);
  return <>
    <fieldset disabled={busy} style={{minWidth:0,border:0,padding:0}}>
      <p>등록본은 각 구간의 첫 셀부터, 실험본은 지정한 시작 셀부터 같은 셀 수와 반복 횟수로 재생합니다.</p>
      <div className="ui-action-row">{sequences[motionScope(clips[0])].map(([name,...actions])=>
        <button type="button" key={name} disabled={actions.some(a=>!clips.some(c=>c.action===a))}
          onClick={()=>reset(preset(clips,actions))}>{name}</button>)}</div>
      <div style={{display:'grid',gridTemplateColumns:'repeat(2,minmax(0,1fr))',gap:8,marginBlock:12}}>
        {frames.map((frame,i)=><Preview key={i} frame={frame} previous={previous?.[i]} guides={guides}
          title={(i?'실험본':'등록본')+' · '+((i?index:entry.original)+1)+'번'}/>)}
      </div>
      <div className="ui-action-row">
        <button type="button" onClick={()=>play(!playing)}>{playing?'일시정지':'재생'}</button>
        <button type="button" onClick={()=>seek(cursor-1)}>이전 셀</button>
        <button type="button" onClick={()=>seek(cursor+1)}>다음 셀</button>
        <button type="button" onClick={()=>{play(false);setRows(cut);}} disabled={cut.length>12}>현재 셀에서 구간 종료</button>
        <label>속도<select value={speed} onChange={e=>setSpeed(+e.target.value)}>{[.25,.5,1,2].map(v=><option key={v} value={v}>{v}배</option>)}</select></label>
        <label>방향<select value={left?facing.left:facing.right} onChange={e=>setLeft(e.target.value===facing.left)}><option value={facing.right}>오른쪽</option><option value={facing.left}>왼쪽</option></select></label>
      </div>
      <label>{part+1}구간 · {row.clip.name} · {cursor+1}/{list.length}셀 · {(entry.time/1000).toFixed(2)} / {(time/1000).toFixed(2)}초
        <input style={{width:'100%'}} type="range" min="0" max={list.length-1} value={cursor} onChange={e=>seek(+e.target.value)}/></label>
      <div className="ui-action-row">{Object.entries({ground:'접지선',height:'기준 높이',anchor:'앵커',ghost:'이전 셀 잔상'}).map(([k,v])=>
        <label key={k}><input type="checkbox" checked={guides[k]} onChange={()=>setGuides({...guides,[k]:!guides[k]})}/>{v}</label>)}</div>
      {frames.some(f=>!f.area||f.clipped)&&<p role="status">화면을 벗어난 부분이 있습니다. 앵커를 줄이거나 기준 신체 높이를 높여 주세요.</p>}
      <Diagnostics list={list} part={part} left={left} choose={start=>startAt(part,start)} seek={seek}/>
      <h3>모션 순서</h3>
      <p>발 앵커 Y에서 정수리 Y를 뺀 값이 기준 신체 높이입니다. 앵커 보정은 배율을 유지합니다. 전환 상단은 무기를 포함한 실루엣 기준입니다.</p>
      <p>등록되지 않은 동작의 조합은 선택할 수 없습니다. 최대 12구간이며 반복 도중 종료하면 마지막 반복을 별도 구간으로 분리합니다.</p>
      {rows.map((r,i)=>{
        const n=r.clip.cells.length;
        const ref=alignment(r);
        return <section key={i} className="ui-control-panel" style={{marginBlock:8}}>
          <div className="ui-action-row">
            <button type="button" aria-pressed={i===part} onClick={()=>seek(list.findIndex(e=>e.part===i))}>{i+1}구간 보기</button>
            <label style={{minWidth:0,maxWidth:'100%'}}>모션<select style={{maxWidth:'100%'}} value={clips.indexOf(r.clip)}
              onChange={e=>change(i,segment(clips[+e.target.value]))}>
              {clips.map((c,j)=><option key={j} value={j}>{c.name} · {c.path.split('/').slice(-2).join('/')}</option>)}
            </select></label>
            <button type="button" disabled={!i} onClick={()=>move(i,-1)}>위로</button>
            <button type="button" disabled={i===rows.length-1} onClick={()=>move(i,1)}>아래로</button>
            <button type="button" disabled={rows.length===1} onClick={()=>reset(rows.filter((_,j)=>j!==i))}>삭제</button>
          </div>
          <div className="ui-option-grid" style={{"--block-width":"15rem"}}>
            <NumberField label="시작 셀" min={1} max={n} step={1} value={r.start} onChange={v=>startAt(i,v)}/>
            <NumberField label="재생 셀 수" min={1} max={r.clip.loop?n:n-r.start+1} step={1} value={r.count} onChange={count=>change(i,{count})}/>
            {r.clip.loop&&<NumberField label="반복" min={1} max={8} step={1} value={r.repeat} onChange={repeat=>change(i,{repeat})}/>}
            {ref&&ref.anchorY>=1&&<NumberField label="기준 정수리 Y" min={Math.max(0,ref.anchorY-8192)}
              max={Math.min(r.clip.cells[ref.cell-1].rect.height,ref.anchorY-1)} value={ref.headY}
              onChange={headY=>change(i,{height:ref.anchorY-headY})}/>}
            <NumberField label="기준 신체 높이" min={1} max={8192} value={r.height} onChange={height=>change(i,{height})}/>
            {['x','y'].map(k=><NumberField key={k} label={'앵커 Δ'+k.toUpperCase()} value={r[k]} onChange={v=>change(i,{[k]:v})}/>)}
          </div>
          {ref?<p>기준 {ref.cell}번 셀 · 발 앵커 ({ref.anchorX}, {ref.anchorY}) · 정수리 Y {ref.headY}
            {ref.inferred?' (추정)':''} · 신체 높이 {ref.height}px</p>:<p>이 클립에 기준 셀이 없습니다.</p>}
          <small>종료 {(r.start+r.count-2)%n+1}번 · {r.clip.loop?'반복 가능':'단발'}{r.clip.estimated?' · 높이 정보 없음, 셀 높이 사용':''}</small>
        </section>;
      })}
      <div className="ui-action-row">
        <button type="button" disabled={rows.length>=12} onClick={()=>reset([...rows,segment(clips[0])])}>모션 추가</button>
        <button type="button" onClick={()=>reset(initial(clips))}>순서와 보정 초기화</button>
      </div>
      <h3>{part+1}구간 · {index+1}번 셀 추가 보정</h3>
      <div className="ui-option-grid" style={{"--block-width":"15rem"}}>{['x','y'].map(k=><NumberField key={part+"-"+index+k} label={'셀 앵커 Δ'+k.toUpperCase()} value={offset[k]||0}
        onChange={v=>change(part,{offsets:{...row.offsets,[index]:{...offset,[k]:v}}},true)}/>)}</div>
      <button type="button" onClick={download} disabled={list.length>360}>비교 GIF 내보내기</button>
      <p>GIF는 최대 360셀, 원래 속도, 안내선 없이 저장합니다. 실험은 원본에 반영되지 않습니다.</p>
    </fieldset>
    {busy&&<button type="button" onClick={()=>job.current?.abort()}>GIF 생성 취소</button>}
    {error&&<p role="alert">{error}</p>}
  </>;
}

function MotionPicker({active}){
  const [actors,setActors]=useState([]),[key,select]=useState(''),[kind,setKind]=useState('동료');
  const [loaded,setLoaded]=useState(null),[error,setError]=useState('');
  const [completed,setCompleted]=useState(0);
  const actor=actors.find(a=>a.key===key);
  useEffect(()=>{
    const controller=new AbortController();
    managementCommand(managementServiceIds.characterAnimation,managementCommandIds.sheetSearch,{source:'assets',query:''},{signal:controller.signal})
      .then(({items})=>{
        if(controller.signal.aborted)return;
        const groups=catalog(items);
        if(!groups.length)throw Error('등록된 모션이 없습니다.');
        setActors(groups);
        if(!groups.some(a=>a.kind==='동료'))setKind(groups[0].kind);
      }).catch(e=>{if(!controller.signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  },[]);
  useEffect(()=>{
    if(!actor)return;
    const controller=new AbortController(),{signal}=controller;
    setCompleted(0);
    const readSheet=item=>managementCommand(managementServiceIds.characterAnimation,
      managementCommandIds.sheetImage,{source:'assets',path:item.path},
      {signal,shouldStart:()=>!signal.aborted});
    loadMotionClips(actor.items,readSheet,signal,setCompleted)
      .then(result=>{if(!signal.aborted)setLoaded({actor,...result});})
      .catch(e=>{if(!signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  },[actor]);
  if(error)return <p role="alert">{error}</p>;
  if(!actors.length)return <p role="status">등록 모션 목록을 불러오는 중…</p>;
  return <>
    <div className="ui-action-row">
      <label>대상 유형<select value={kind} onChange={e=>{setKind(e.target.value);select('');setLoaded(null);}}>
        {[...new Set(actors.map(a=>a.kind))].map(k=><option key={k}>{k}</option>)}</select></label>
      <label>캐릭터<select value={key} onChange={e=>{select(e.target.value);setLoaded(null);}}>
        <option value="">캐릭터 선택</option>
        {actors.filter(a=>a.kind===kind).map(a=><option value={a.key} key={a.key}>{a.name}</option>)}</select></label>
    </div>
    {actor&&loaded?.actor!==actor&&<p role="status">{actor.name} 모션 시트를 불러오는 중 · {completed}/{actor.items.length}</p>}
    {actor&&loaded?.actor===actor&&<>
      {loaded.warnings.map((w,i)=><p key={i} role="alert">{w}</p>)}
      {loaded.clips.length>0?<MotionExperiment clips={loaded.clips} actor={actor} active={active}/>:<p>재생 가능한 모션이 없습니다.</p>}
    </>}
  </>;
}

export default function MotionLab({publishedSheet}){
  const [open,setOpen]=useState(false),[generation,setGeneration]=useState(0);
  return <GeneratorSectionCard title="캐릭터 모션 연결 실험" summary="등록본 비교 · 전환 진단 · GIF" open={open}
    onOpenChange={value=>{setOpen(value);if(value&&!generation)setGeneration(1);}}>
    <p>캐릭터를 변경하거나 목록을 새로고침하면 실험 설정이 초기화됩니다. 편집 중인 원본에는 영향을 주지 않습니다.</p>
    <button type="button" onClick={()=>setGeneration(g=>g+1)}>목록 새로고침 및 실험 초기화</button>
    {generation>0&&<MotionPicker key={generation+':'+(publishedSheet?.id??"")} active={open}/>}
  </GeneratorSectionCard>;
}
